"""
Document Translation Controller for ReadGoblin.

Orchestrates:
- Offline neural machine translation (EN <-> ES) via Argos Translate and TranslateWorker.
- Real-time progress updates on the LCD status bar.
- Mutual action locking with document loading and audio export.
- Seamless playback handover and voice/language synchronization (BUG-036/BUG-037).
- Safe thread cancellation, model download dialog integration, and UI restoration.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QMessageBox

from readgoblin.app.language_prefs import get_secondary_language, set_secondary_language
from readgoblin.app.state import AppState
from readgoblin.text.languages import (
    default_translation_direction,
    get_translation_pair,
    normalize_code,
)
from readgoblin.translation import argos_translator

# Results of ``TranslationController.choose_direction``.
CHOICE_TRANSLATE, CHOICE_ORIGINAL, CHOICE_CANCELLED = "translate", "original", "cancelled"

if TYPE_CHECKING:
    from readgoblin.ui.main_window import MainWindow
    from readgoblin.ui.workers import DownloadTranslateModelWorker, TranslateWorker


class TranslationController(QObject):
    """
    Manages offline translation lifecycle, background worker threads, and tab synchronization.
    """

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.worker: TranslateWorker | None = None
        self.dl_worker: DownloadTranslateModelWorker | None = None
        self._was_playing_before_translate: bool = False
        # (source, target) pair of the finished translation, and of the one being produced.
        self.translated_direction: tuple[str, str] | None = None
        self._pending_direction: tuple[str, str] | None = None

    def get_translation_direction(self) -> tuple[str, str]:
        """
        Determine source and target language codes from the document language and the secondary language.

        Returns:
            Tuple of (source_lang, target_lang), e.g. ("en", "es"), ("es", "en") or ("fr", "en").
        """
        # The direction is always automatic: inspect the document's detected language.
        doc_lang = ""
        if self.window.coord.extracted is not None and self.window.coord.extracted.detected_language:
            doc_lang = self.window.coord.extracted.detected_language.strip().lower()

        secondary = get_secondary_language()
        # Without a secondary language, an English document goes into an installed model's language.
        installed = () if secondary else argos_translator.installed_english_targets()
        return default_translation_direction(doc_lang, secondary, installed)

    def discard_stale_translation(self) -> bool:
        """
        Drop a finished translation made for a different language pair than the current one.

        The target language can change after a document was translated (for example English to
        Italian, then English to French in the Translation Model Manager). The old translation is then
        discarded and the view returns to the original, so the next Translate click translates into the
        new language; the processing cache makes switching back to an earlier language fast.

        Returns:
            True when a translation was discarded.
        """
        extracted = self.window.coord.extracted
        if extracted is None or not extracted.translated_text or self.worker is not None:
            return False
        made_for = self.translated_direction
        if made_for is None or made_for == self.get_translation_direction():
            return False
        self.translated_direction = None
        self.window.coord.clear_translation()
        self.window.preview.clear_translated()
        self.window.preview.show_original()
        for toggle in (self.window.chk_translate, getattr(self.window, "action_translate_menu", None)):
            if toggle is not None:
                toggle.blockSignals(True)
                toggle.setChecked(False)
                toggle.blockSignals(False)
        orig_lang = extracted.detected_language or self.get_translation_direction()[0]
        self.window.lang_combo.setCurrentText(orig_lang)
        self.window._on_language_changed()
        self.window._refresh()
        return True

    def on_action_translate_clicked(self) -> None:
        """
        Handle clicking the corner Translate button.
        If a translation is running, cancels it.
        If not translated, starts background translation (asking for the language first when the
        document can go into several installed languages).
        If already translated and several languages are installed, the same window offers the original
        text, the current language and the others (another language is translated from the original);
        with a single language it toggles between the original and translated tabs.
        """
        if self.worker is not None:
            self.cancel_translate()
            return
        if not self._ensure_document():
            return
        self.discard_stale_translation()
        translated = bool(self.window.coord.extracted.translated_text)
        if translated and len(self.available_directions()) < 2:
            self._translate_or_toggle()  # nothing to choose: switch original / translation
            return
        choice = self.choose_direction(offer_original=translated)
        if choice == CHOICE_CANCELLED:
            return
        if choice == CHOICE_ORIGINAL:
            self.window.preview.show_original()
            return
        # A different language discards the old translation; the new one starts from the original text.
        self.discard_stale_translation()
        if self.window.coord.extracted.translated_text:
            self.window.preview.show_translated()  # same language: show the translation already there
            return
        self._translate_or_toggle()

    def available_directions(self) -> list[tuple[str, str]]:
        """Translation directions for the open document, always from its own (original) language.

        A document in another registered language can only go to English. An English (or unknown)
        document can go into every language with an installed English -> language model.
        """
        extracted = self.window.coord.extracted
        code = normalize_code(extracted.detected_language if extracted is not None else None)
        if code and code != "en" and get_translation_pair(code, "en") is not None:
            return [(code, "en")]
        return [("en", target) for target in argos_translator.installed_english_targets()]

    def choose_direction(self, offer_original: bool = False) -> str:
        """Ask for the target language when there is more than one; returns a ``CHOICE_*`` value.

        The chosen English target is saved as the secondary language, so it is preselected next time
        and used by ``get_translation_direction``. With a single direction nothing is asked. With
        ``offer_original`` (already translated) the window also offers the original text.
        """
        directions = self.available_directions()
        if len(directions) < 2:
            return CHOICE_TRANSLATE
        from readgoblin.ui.translate_dialog import MANAGE_MODELS, ORIGINAL, TranslateTargetDialog

        dialog = TranslateTargetDialog(
            directions, self.get_translation_direction(), self.window, offer_original=offer_original
        )
        result = dialog.exec()
        if result == MANAGE_MODELS:
            self.open_translation_manager()
            return CHOICE_CANCELLED
        if result != int(TranslateTargetDialog.DialogCode.Accepted):
            return CHOICE_CANCELLED
        chosen = dialog.direction()
        if chosen == ORIGINAL:
            return CHOICE_ORIGINAL
        if chosen is not None and chosen[0] == "en":
            set_secondary_language(chosen[1])
        return CHOICE_TRANSLATE

    def _ensure_document(self) -> bool:
        """Make sure a document (or pasted text) is loaded; warn and return False otherwise."""
        if (
            not getattr(self.window.paste_ctl, "is_file_document", False)
            and self.window.paste_ctl.debounce_timer.isActive()
        ):
            self.window.paste_ctl.debounce_timer.stop()
            self.window.paste_ctl.process_pasted_text()

        if self.window.coord.extracted is None:
            if not getattr(self.window.paste_ctl, "is_file_document", False) and self.window.preview.original_edit.toPlainText().strip():
                self.window.paste_ctl.process_pasted_text()
            if self.window.coord.extracted is None:
                QMessageBox.warning(self.window, "Translate", "Please open a document or paste text first.")
                return False
        return True

    def _translate_or_toggle(self) -> None:
        """Start translating when there is no translation yet; otherwise switch original / translation tab."""
        if not self.window.coord.extracted.translated_text:
            from readgoblin.translation.argos_translator import ArgosTranslator

            src_lang, tgt_lang = self.get_translation_direction()
            translator = ArgosTranslator(source_lang=src_lang, target_lang=tgt_lang)
            if not translator.is_available():
                self.prompt_download_translation_model()
                return
            if not self.window.chk_translate.isChecked():
                self.window.chk_translate.setChecked(True)
            else:
                self.on_translate_toggle(True)
        else:
            if self.window.preview.currentWidget() == self.window.preview.translated_edit:
                self.window.preview.show_original()
            else:
                self.window.preview.show_translated()

    def cancel_translate(self) -> None:
        """Cancel active translation worker and restore UI controls and LCD display."""
        self._was_playing_before_translate = False
        self.stop_translate_worker()
        self.stop_dl_worker()
        self.window._stop_task_lcd()
        if hasattr(self.window, "btn_cancel_task"):
            self.window.btn_cancel_task.hide()
        self.window._reset_action_buttons()
        self.window.chk_translate.setEnabled(True)
        self.window.chk_translate.blockSignals(True)
        self.window.chk_translate.setChecked(False)
        self.window.chk_translate.blockSignals(False)
        self.window.coord.set_translate(False)
        if hasattr(self.window, "action_translate_menu") and self.window.action_translate_menu is not None:
            self.window.action_translate_menu.setEnabled(True)
            self.window.action_translate_menu.blockSignals(True)
            self.window.action_translate_menu.setChecked(False)
            self.window.action_translate_menu.blockSignals(False)
        self.window._refresh()

    def open_translation_manager(self) -> None:
        """Open the Translation Model Manager dialog."""
        from readgoblin.ui.translation_manager_dialog import TranslationManagerDialog

        dlg = TranslationManagerDialog(self.window)
        dlg.models_updated.connect(self.on_translation_models_updated)
        dlg.exec()

    def on_translation_models_updated(self) -> None:
        """Update translation toggle availability and manage action labels after models update."""
        self.discard_stale_translation()
        self.window._reset_action_buttons()

    def prompt_download_translation_model(self) -> None:
        """Open the Translation Model Manager dialog."""
        self.open_translation_manager()

    def on_translate_toggle(self, checked: bool) -> None:
        """
        Handle toggling offline machine translation (English -> Spanish).

        Purpose:
            Launches a background TranslateWorker thread when enabled, or reverts
            the view to original text and source language when disabled.

        Usage:
            Connected to chk_translate.toggled signal.

        Args:
            checked: True if translation checkbox is checked, False otherwise.
        """
        if getattr(self.window, "load_worker", None) is not None:
            self.window.chk_translate.blockSignals(True)
            self.window.chk_translate.setChecked(False)
            self.window.chk_translate.blockSignals(False)
            return

        if getattr(self.window, "export_worker", None) is not None:
            self.window.chk_translate.blockSignals(True)
            self.window.chk_translate.setChecked(False)
            self.window.chk_translate.blockSignals(False)
            QMessageBox.information(
                self.window, "Translate", "Please wait until audio export finishes before translating."
            )
            return

        if self.window.coord.state.state == AppState.PLAYING:
            self._was_playing_before_translate = True
        else:
            self._was_playing_before_translate = False
            self.window.playback_ctl.stop_worker()

        self.stop_translate_worker()
        if not checked:
            self.window.coord.set_translate(False)

        if checked:
            if self.window.coord.extracted is None:
                return
            from readgoblin.translation.argos_translator import ArgosTranslator

            src_lang, tgt_lang = self.get_translation_direction()
            translator = ArgosTranslator(source_lang=src_lang, target_lang=tgt_lang)
            if not translator.is_available():
                self.window.chk_translate.blockSignals(True)
                self.window.chk_translate.setChecked(False)
                self.window.chk_translate.blockSignals(False)
                self.window.coord.set_translate(False)

                model_name = f"{src_lang.upper()} → {tgt_lang.upper()}"
                pair = get_translation_pair(src_lang, tgt_lang)
                size_note = f"Approx. {pair.size.lstrip('~')} — one-time" if pair and pair.size[:1] in "~0123456789" else "One-time"
                reply = QMessageBox.question(
                    self.window,
                    "Translation Model Required",
                    f"The offline {model_name} translation model is not installed on this system.\n\n"
                    "Would you like to open the Translation Model Manager to download and install it now?\n"
                    f"({size_note} download for 100% offline translation)",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if reply == QMessageBox.StandardButton.Yes:
                    self.open_translation_manager()
                return

            from readgoblin.ui.workers import TranslateWorker

            self.window.btn_action_translate.setText("✕ Cancel Translate")
            self.window.btn_action_translate.setObjectName("btn_action_cancel")
            self.window._repolish(self.window.btn_action_translate)
            self.window.btn_action_export.setEnabled(False)
            if hasattr(self.window, "action_export_menu") and self.window.action_export_menu is not None:
                self.window.action_export_menu.setEnabled(False)

            if hasattr(self.window, "btn_cancel_task"):
                self.window.btn_cancel_task.show()
            if hasattr(self.window, "action_translate_menu") and self.window.action_translate_menu is not None:
                self.window.action_translate_menu.setText("✕ Cancel Translate")
                self.window.action_translate_menu.setEnabled(True)

            self.window._start_task_lcd("translate", "TRANSLATING 0%")
            self.window.chk_translate.setEnabled(False)
            self._pending_direction = (src_lang, tgt_lang)
            self.worker = TranslateWorker(
                self.window.coord.extracted.cleaned_text,
                source_lang=src_lang,
                target_lang=tgt_lang,
            )
            if hasattr(self.worker, "progress"):
                self.worker.progress.connect(self.on_translate_progress)
            self.worker.finished_text.connect(self.on_translated)
            self.worker.failed.connect(self.on_translate_failed)
            self.worker.start()
            return

        self.window._stop_task_lcd()
        self.window._reset_action_buttons()
        if self.window.coord.extracted:
            self.window.preview.show_original()
            src_lang, _ = self.get_translation_direction()
            orig_lang = self.window.coord.extracted.detected_language or src_lang
            self.window.lang_combo.setCurrentText(orig_lang)
            self.window._on_language_changed()
        self.window._refresh()
        self.window.playback_ctl.refresh_seek()

    def on_translate_progress(self, current: int, total: int) -> None:
        """
        Handle progress updates from the translation worker thread.
        """
        if getattr(self, "worker", None) is None or self.window._active_task != "translate":
            return
        pct = int(round((current / total) * 100)) if total > 0 else 0
        self.window._update_task_lcd(f"TRANSLATING {pct}%")

    def stop_translate_worker(self) -> None:
        """
        Request cancellation and wait for any running translation worker thread.
        """
        tw = getattr(self, "worker", None)
        self.worker = None
        if tw is not None:
            try:
                tw.progress.disconnect()
            except Exception:
                pass
            try:
                tw.finished_text.disconnect()
            except Exception:
                pass
            try:
                tw.failed.disconnect()
            except Exception:
                pass
            try:
                tw.cancel()
                if not tw.wait(1000):
                    self.window.playback_ctl.worker_manager.retire_worker(tw)
                else:
                    tw.deleteLater()
            except Exception:
                pass

    def stop_dl_worker(self, timeout_ms: int = 1000) -> None:
        """Request cancellation and safely retire any running translation model download worker thread."""
        dlw = getattr(self, "dl_worker", None)
        self.dl_worker = None
        if dlw is not None:
            for sig in ("status", "progress", "finished_success", "failed"):
                try:
                    getattr(dlw, sig).disconnect()
                except Exception:
                    pass
            try:
                dlw.cancel()
                if not dlw.wait(timeout_ms):
                    if hasattr(self.window, "_retire_worker"):
                        self.window.playback_ctl.worker_manager.retire_worker(dlw)
                    elif hasattr(self.window, "_playback_ctl"):
                        self.window._playback_ctl.worker_manager.retire_worker(dlw)
                else:
                    dlw.deleteLater()
            except Exception:
                pass

    def on_translated(self, translated: str) -> None:
        """
        Handle successful completion of background translation.
        """
        if hasattr(self.window, "btn_cancel_task"):
            self.window.btn_cancel_task.hide()
        tw = getattr(self, "worker", None)
        self.worker = None
        if tw is not None:
            try:
                tw.progress.disconnect()
            except Exception:
                pass
            try:
                tw.finished_text.disconnect()
            except Exception:
                pass
            try:
                tw.failed.disconnect()
            except Exception:
                pass
            try:
                if not tw.wait(500):
                    self.window.playback_ctl.worker_manager.retire_worker(tw)
                else:
                    tw.deleteLater()
            except Exception:
                pass

        # Reset corner action buttons now that worker is cleared
        self.window._reset_action_buttons()

        direction = self._pending_direction or self.get_translation_direction()
        self._pending_direction = None
        self.translated_direction = direction
        tgt_lang = direction[1]
        self.window.coord.translate_enabled = True
        self.window.coord.set_translated(translated, target_lang=tgt_lang)

        self.window.tab_sync_ctl.is_syncing = True
        try:
            self.window.preview.set_translated_text(translated, target_lang=tgt_lang)
        finally:
            self.window.tab_sync_ctl.is_syncing = False

        self.window.chk_translate.setEnabled(True)
        self.window.chk_translate.blockSignals(True)
        self.window.chk_translate.setChecked(True)
        self.window.chk_translate.blockSignals(False)
        if hasattr(self.window, "action_translate_menu") and self.window.action_translate_menu is not None:
            self.window.action_translate_menu.setEnabled(True)
            self.window.action_translate_menu.blockSignals(True)
            self.window.action_translate_menu.setChecked(True)
            self.window.action_translate_menu.blockSignals(False)

        self.window.tab_sync_ctl.is_syncing = True
        try:
            self.window.lang_combo.blockSignals(True)
            self.window.lang_combo.setCurrentText(tgt_lang)
            self.window.lang_combo.blockSignals(False)
            self.window._on_language_changed()
        finally:
            self.window.tab_sync_ctl.is_syncing = False

        self.window._update_task_lcd("TRANSLATED", force=True)
        QTimer.singleShot(2000, lambda: self.window._stop_task_lcd() if self.window._active_task == "translate" else None)

        was_playing = getattr(self, "_was_playing_before_translate", False) or (self.window.coord.state.state == AppState.PLAYING)
        self._was_playing_before_translate = False
        if was_playing:
            self.window.playback_ctl.stop_worker()
            self.window.coord.position = 0
            self.window.playback_ctl.active_phrase_idx = 0
            voice = self.window._current_voice()
            if voice is None or not voice.available or getattr(voice, "language", None) != tgt_lang:
                voice = self.window._pick_available(tgt_lang)
            if voice is not None:
                try:
                    self.window.coord.start()
                except Exception:
                    pass
                self.window.tab_sync_ctl.playback_source = self.window.preview.translated_edit
                self.window.preview.playback_source = self.window.tab_sync_ctl.playback_source
                self.window._launch_worker(voice, start_phrase_idx=0, start_word_idx=0)

        self.window._refresh()
        self.window.playback_ctl.refresh_seek()

    def on_translate_failed(self, message: str) -> None:
        """
        Handle failure in the translation worker thread.
        """
        self._was_playing_before_translate = False
        self.window._stop_task_lcd()
        if hasattr(self.window, "btn_cancel_task"):
            self.window.btn_cancel_task.hide()
        tw = getattr(self, "worker", None)
        self.worker = None
        if tw is not None:
            try:
                tw.progress.disconnect()
            except Exception:
                pass
            try:
                tw.finished_text.disconnect()
            except Exception:
                pass
            try:
                tw.failed.disconnect()
            except Exception:
                pass
            try:
                if not tw.wait(500):
                    self.window.playback_ctl.worker_manager.retire_worker(tw)
                else:
                    tw.deleteLater()
            except Exception:
                pass
        self.window._reset_action_buttons()
        self.window.chk_translate.setEnabled(True)
        self.window.chk_translate.blockSignals(True)
        self.window.chk_translate.setChecked(False)
        self.window.chk_translate.blockSignals(False)
        self.window.coord.set_translate(False)
        if hasattr(self.window, "action_translate_menu") and self.window.action_translate_menu is not None:
            self.window.action_translate_menu.setEnabled(True)
            self.window.action_translate_menu.blockSignals(True)
            self.window.action_translate_menu.setChecked(False)
            self.window.action_translate_menu.blockSignals(False)
        self.window.coord.state.force_error(message)
        self.window._refresh()
