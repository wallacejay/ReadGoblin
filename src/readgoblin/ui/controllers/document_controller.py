"""
Document Loading and Management Controller for ReadGoblin UI.

Manages:
- Asynchronous document loading via ExtractWorker with progress tracking.
- Drag-and-drop file ingestion validation and alerts.
- Document clearance and resetting Original tab to editable mode.
- Cooperative cancellation of ongoing document extraction tasks.
- Active task conflict checks before opening new documents.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from readgoblin.app.state import AppState
from readgoblin.ui.missing_voice_alert import maybe_show_missing_voice_alert
from readgoblin.ui.workers import ExtractWorker

if TYPE_CHECKING:
    from readgoblin.ui.main_window import MainWindow


class DocumentController(QObject):
    """
    Coordinates document ingestion, file format validation, and extraction worker lifecycles.
    """

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.load_worker: ExtractWorker | None = None

    def confirm_cancel_active_task(self, action_description: str = "opening a new document") -> bool:
        """
        Check if a long-running background task (export or translation) is currently active.
        If active, prompt the user for confirmation before proceeding.

        Returns True if safe to proceed, False if user cancelled.
        """
        win = self.window
        export_ctl = getattr(win, "export_ctl", None)
        if (export_ctl is not None and getattr(export_ctl, "is_exporting", False)) or getattr(win, "export_worker", None) is not None:
            reply = QMessageBox.question(
                win,
                "Export in Progress",
                f"An audio export is currently in progress.\n"
                f"{action_description.capitalize()} will cancel the export and discard unfinished audio.\n\n"
                "Do you want to proceed?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False
            win.export_ctl.cancel_export()
            return True

        trans_ctl = getattr(win, "translation_ctl", None)
        if (trans_ctl is not None and getattr(trans_ctl, "is_translating", False)) or getattr(win, "translate_worker", None) is not None:
            reply = QMessageBox.question(
                win,
                "Translation in Progress",
                f"Document translation is currently in progress.\n"
                f"{action_description.capitalize()} will cancel the ongoing translation.\n\n"
                "Do you want to proceed?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False
            win.translation_ctl.cancel_translate()
            return True

        if self.load_worker is not None or getattr(win, "load_worker", None) is not None:
            reply = QMessageBox.question(
                win,
                "Document Loading",
                f"A document is currently loading.\n"
                f"{action_description.capitalize()} will cancel the loading process.\n\n"
                "Do you want to proceed?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False
            self.cancel_load()
            return True

        return True

    def on_open(self) -> None:
        """
        Open a file chooser dialog and load the selected document into ReadGoblin.
        """
        if not self.confirm_cancel_active_task("opening a new document"):
            return

        win = self.window
        win._stop_worker(timeout_ms=200)
        if win.coord.state.state in (AppState.PLAYING, AppState.PAUSED):
            try:
                win.coord.stop()
            except Exception:
                pass

        QApplication.processEvents()

        path, _ = QFileDialog.getOpenFileName(
            win,
            "Open Document",
            "",
            "Documents (*.pdf *.docx *.txt *.md *.epub *.odt *.html *.htm *.rtf);;All (*)",
        )
        if not path:
            return
        win.open_path(path)

    def on_files_dropped(self, paths: list[str]) -> None:
        """
        Handle drag-and-drop of documents onto the preview area.
        """
        if not paths:
            return

        if not self.confirm_cancel_active_task("opening a new document"):
            return

        win = self.window
        if len(paths) > 1:
            QMessageBox.warning(
                win,
                "Open Document",
                "Please drop only one document at a time.",
            )
            return

        file_path = Path(paths[0])
        if file_path.is_dir():
            QMessageBox.warning(
                win,
                "Open Document",
                "Folders cannot be opened directly. Please drop a document file.",
            )
            return

        ext = file_path.suffix.lower()
        if ext == ".doc":
            QMessageBox.warning(
                win,
                "Unsupported Document",
                "Legacy .doc format is not supported in this version.\n"
                "Please convert to .docx locally with Word or LibreOffice and open again.",
            )
            return

        allowed_extensions = {".pdf", ".docx", ".txt", ".md", ".epub", ".odt", ".html", ".htm", ".rtf"}
        if ext not in allowed_extensions:
            QMessageBox.warning(
                win,
                "Unsupported Document",
                f"The file format '{ext}' is not supported.\n"
                "Allowed formats: PDF, DOCX, TXT, MD, EPUB, ODT, HTML, RTF.",
            )
            return

        win.open_path(str(file_path))

    def open_path(self, path: str, sync: bool = False) -> None:
        """
        Open and parse a document file from the specified path.
        """
        worker: ExtractWorker | None = None
        win = self.window
        win.playback_ctl.stop_worker(timeout_ms=200)
        win.paste_ctl.debounce_timer.stop()
        win.paste_ctl.is_file_document = True

        state = win.coord.state.state
        if state in (AppState.PLAYING, AppState.PAUSED):
            try:
                win.coord.stop()
            except Exception:
                pass
        elif state != AppState.IDLE:
            win.coord.state.transition(AppState.IDLE)

        if self.load_worker is not None:
            self.cancel_load()
        if getattr(win, "export_worker", None) is not None:
            win.export_ctl.cancel_export()
        if getattr(win, "translate_worker", None) is not None:
            win.translation_ctl.cancel_translate()

        if hasattr(win, "btn_cancel_task"):
            win.btn_cancel_task.setToolTip("Cancel loading document")
            win.btn_cancel_task.show()

        win._start_task_lcd("doc_load", "LOADING 0% [        ]")
        win.btn_open.setEnabled(False)
        if hasattr(win, "btn_play_pause"):
            win.btn_play_pause.setEnabled(False)

        def on_progress(current: int, total: int) -> None:
            if getattr(self, "load_worker", None) is not worker or win._active_task != "doc_load":
                return
            pct = int(round((current / total) * 100)) if total > 0 else 0
            pct = max(0, min(100, pct))
            bars = int(round((pct / 100) * 8))
            bar_str = "█" * bars + " " * (8 - bars)
            win._update_task_lcd(f"LOADING {pct}% [{bar_str}]")

        def on_finished(extracted: Any) -> None:
            if worker is not None and getattr(self, "load_worker", None) is not worker:
                return
            w = self.load_worker
            self.load_worker = None
            self._cleanup_worker(w)
            if hasattr(win, "btn_cancel_task"):
                win.btn_cancel_task.hide()
            win.lbl_status.setToolTip("")

            # Check Latin character ratio over total alphabetical letters (avoids false negatives from punctuation/digits)
            has_unsupported_alphabet = False
            cleaned_text = getattr(extracted, "cleaned_text", "") or ""
            total_letters = sum(1 for c in cleaned_text if c.isalpha())
            if total_letters >= 30:
                latin_letters = sum(
                    1 for c in cleaned_text if ("a" <= c <= "z") or ("A" <= c <= "Z") or (0x00C0 <= ord(c) <= 0x024F)
                )
                ratio = latin_letters / total_letters
                if ratio < 0.20:
                    has_unsupported_alphabet = True
                    warning_msg = (
                        "WARNING: Document appears to use an unsupported alphabet. "
                        "No ReadGoblin neural voice covers this alphabet."
                    )
                    if hasattr(extracted, "warnings") and isinstance(extracted.warnings, list):
                        extracted.warnings.append(warning_msg)
                    win.lbl_status.setToolTip(warning_msg)
            win._unsupported_alphabet = has_unsupported_alphabet

            # Ensure coordinator state is transitioned to READY on GUI thread
            win.coord.apply_extracted(extracted)

            win.paste_ctl.is_internal_text_update = True
            try:
                win.menu_ctl.save_recent_file(path)
                win.lbl_name.setText(extracted.document.name)
                if hasattr(win, "btn_clear_doc"):
                    win.btn_clear_doc.show()
                win.preview.load_document_visual(path, extracted.document.format, extracted=extracted)
                win.preview.set_original_text(extracted.cleaned_text)
                win.preview.original_edit.setReadOnly(True)
                win.preview.clear_translated()
                win.chk_translate.blockSignals(True)
                win.chk_translate.setChecked(False)
                win.chk_translate.blockSignals(False)
                if hasattr(win, "action_translate_menu") and win.action_translate_menu is not None:
                    win.action_translate_menu.blockSignals(True)
                    win.action_translate_menu.setChecked(False)
                    win.action_translate_menu.blockSignals(False)
                win.lang_combo.blockSignals(True)
                win.lang_combo.setCurrentText(extracted.selected_language)
                win.lang_combo.blockSignals(False)
                win._on_language_changed()
            except Exception as e:
                win.lbl_status.setText(f"ERROR: {e}")
                win.preview.set_original_text(str(e))
            finally:
                win.paste_ctl.is_internal_text_update = False

            win.btn_open.setEnabled(True)
            if hasattr(win, "btn_play_pause"):
                win.btn_play_pause.setEnabled(True)
            win._refresh()
            win.playback_ctl.refresh_seek()
            # The new document's language sets the translation direction and whether a model covers it.
            win._reset_action_buttons()

            ext = Path(path).suffix.lstrip(".").upper()
            if has_unsupported_alphabet:
                load_badge = "BAD ALPHABET"
            else:
                load_badge = f"{ext} LOADED" if ext else "DOCUMENT LOADED"
            win._update_task_lcd(load_badge, force=True)
            QTimer.singleShot(1500, lambda: win._stop_task_lcd() if win._active_task == "doc_load" else None)

            # Tell the user (non-modally) when nothing can read this document's language aloud.
            maybe_show_missing_voice_alert(win, getattr(extracted, "detected_language", None))

        def on_failed(err_msg: str) -> None:
            if worker is not None and getattr(self, "load_worker", None) is not worker:
                return
            w = self.load_worker
            self.load_worker = None
            self._cleanup_worker(w)
            if hasattr(win, "btn_cancel_task"):
                win.btn_cancel_task.hide()
            win._stop_task_lcd()
            win.coord.state.force_error(err_msg)
            win.preview.set_original_text(err_msg)
            win.btn_open.setEnabled(True)
            if hasattr(win, "btn_play_pause"):
                win.btn_play_pause.setEnabled(True)
            win._refresh()
            win.playback_ctl.refresh_seek()
            win.lbl_status.setText("LOAD ERROR")

        def on_cancelled() -> None:
            if worker is not None and getattr(self, "load_worker", None) is not worker:
                return
            w = self.load_worker
            self.load_worker = None
            self._cleanup_worker(w)
            if hasattr(win, "btn_cancel_task"):
                win.btn_cancel_task.hide()
            win._stop_task_lcd()
            if win.coord.state.state != AppState.IDLE:
                win.coord.state.transition(AppState.IDLE)
            win.btn_open.setEnabled(True)
            if hasattr(win, "btn_play_pause"):
                win.btn_play_pause.setEnabled(True)
            win._refresh()
            win.playback_ctl.refresh_seek()

        try:
            # Execute synchronously if requested or configured on the window
            is_sync = sync or (getattr(win, "sync_load", False) and not getattr(win, "_force_async_load", False))
            if is_sync:
                worker = None
                try:
                    extracted = win.coord.open_document(path)
                    on_finished(extracted)
                    if getattr(win, "sync_load", False):
                        win._stop_task_lcd()
                except Exception as e:
                    on_failed(str(e))
                return

            # Decouple thread mutations: transition coordinator state on GUI thread
            if not win.coord.begin_load():
                on_failed("Document loader is busy or coordinator is not in a valid state to load.")
                return

            worker = ExtractWorker(path)
            self.load_worker = worker
            self.load_worker.progress.connect(on_progress)
            self.load_worker.finished_text.connect(on_finished)
            self.load_worker.failed.connect(on_failed)
            self.load_worker.cancelled.connect(on_cancelled)
            self.load_worker.start()
        except Exception as exc:
            worker = None
            self.load_worker = None
            on_failed(f"Failed to open document: {exc}")

    def clear_document(self) -> None:
        """
        Clear the active document or pasted text and reset the Original tab to editable.
        """
        if not self.confirm_cancel_active_task("clearing the document"):
            return

        win = self.window
        win.playback_ctl.stop_worker(timeout_ms=200)
        state = win.coord.state.state
        if state in (AppState.PLAYING, AppState.PAUSED):
            try:
                win.coord.stop()
            except Exception:
                pass
        elif state != AppState.IDLE:
            win.coord.state.transition(AppState.IDLE)

        if self.load_worker is not None:
            self.cancel_load()
        if getattr(win, "export_worker", None) is not None:
            win.export_ctl.cancel_export()
        if getattr(win, "translate_worker", None) is not None:
            win.translation_ctl.cancel_translate()

        win.paste_ctl.is_file_document = False
        win.paste_ctl.debounce_timer.stop()

        win._unsupported_alphabet = False
        win.coord._sections_cache = None
        win.coord.extracted = None
        win.coord.position = 0
        win.coord.translate_enabled = False

        win.paste_ctl.is_internal_text_update = True
        try:
            win.preview.clear_visual()
            win.preview.clear_translated()
            win.preview.set_original_text("")
        finally:
            win.paste_ctl.is_internal_text_update = False

        win.preview.original_edit.setReadOnly(False)
        win.lbl_name.setText("No document")
        if hasattr(win, "btn_clear_doc"):
            win.btn_clear_doc.hide()

        win.chk_translate.blockSignals(True)
        win.chk_translate.setChecked(False)
        win.chk_translate.blockSignals(False)
        if hasattr(win, "action_translate_menu") and win.action_translate_menu is not None:
            win.action_translate_menu.blockSignals(True)
            win.action_translate_menu.setChecked(False)
            win.action_translate_menu.blockSignals(False)

        win._refresh()
        win.playback_ctl.refresh_seek()
        win._reset_action_buttons()

    def _cleanup_worker(self, worker: ExtractWorker | None) -> None:
        """Safely disconnect signals, wait, and retire or delete extraction worker."""
        if worker is None:
            return
        for sig_name in ("progress", "finished_text", "failed", "cancelled"):
            sig = getattr(worker, sig_name, None)
            if sig is not None:
                try:
                    sig.disconnect()
                except Exception:
                    pass
        try:
            if not worker.wait(300):
                self.window.playback_ctl.worker_manager.retire_worker(worker)
            else:
                worker.deleteLater()
        except Exception:
            pass

    def cancel_load(self) -> None:
        """Cancel active document extraction worker and restore buttons and LCD display."""
        worker = self.load_worker
        self.load_worker = None
        win = self.window
        if worker is not None:
            worker.cancel()
            self._cleanup_worker(worker)
        win._stop_task_lcd()
        if hasattr(win, "btn_cancel_task"):
            win.btn_cancel_task.hide()
        win.paste_ctl.is_internal_text_update = False
        if win.coord.state.state != AppState.IDLE:
            win.coord.state.transition(AppState.IDLE)
        win.btn_open.setEnabled(True)
        if hasattr(win, "btn_play_pause"):
            win.btn_play_pause.setEnabled(True)
        win._reset_action_buttons()
        win._refresh()
        win.playback_ctl.refresh_seek()
