"""
Audio Export Controller for ReadGoblin.

Orchestrates:
- Non-modal MP3 audio export generation via ExportAudioWorker.
- Real-time progress updates on the LCD status bar.
- Mutual action locking with document translation and document loading.
- Graceful worker cancellation and thread retirement.
"""

from __future__ import annotations

import pathlib
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QFileDialog, QMessageBox

from readgoblin.ui.workers import ExportAudioWorker, SplitExportWorker

if TYPE_CHECKING:
    from readgoblin.ui.main_window import MainWindow


class ExportController(QObject):
    """
    Manages background audio export to MP3, worker lifecycle, and related UI feedback.
    """

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.worker: ExportAudioWorker | None = None

    def on_action_export_clicked(self) -> None:
        """
        Handle clicking the corner Export button.
        If an export is running, cancels it.
        Otherwise triggers export.
        """
        if self.worker is not None:
            self.cancel_export(notify=True)
            return
        self.export_audio()

    def cancel_export(self, notify: bool = False) -> None:
        """
        Cancel active audio export worker and restore buttons and LCD display.

        Args:
            notify: True when the user pressed Cancel: the LCD shows EXPORT CANCELLED for two seconds and a
                split export also explains that its partial files were removed. Cancels caused by opening
                another document or closing the app stay silent.
        """
        worker = self.worker
        was_split = isinstance(worker, SplitExportWorker)
        self.worker = None
        if worker is not None:
            try:
                worker.progress.disconnect()
            except Exception:
                pass
            try:
                worker.export_finished.disconnect()
            except Exception:
                pass
            try:
                worker.failed.disconnect()
            except Exception:
                pass
            try:
                worker.request_stop()
                if not worker.wait(500):
                    self.window.playback_ctl.worker_manager.retire_worker(worker)
                else:
                    worker.deleteLater()
            except Exception:
                pass
        self.window._stop_task_lcd()
        self.window._reset_action_buttons()
        if hasattr(self.window, "btn_cancel_task"):
            self.window.btn_cancel_task.hide()
        if hasattr(self.window, "action_export_menu") and self.window.action_export_menu is not None:
            self.window.action_export_menu.setText("💾 &Export Audio (.mp3)...")
        self.window._refresh()
        if notify and worker is not None:
            self._show_cancelled(was_split)

    def _show_cancelled(self, was_split: bool) -> None:
        """Tell the user the export stopped and, for a split export, that its partial files are gone."""
        label = self.window.lbl_status
        label.setText("EXPORT CANCELLED")

        def restore() -> None:
            if label.text() == "EXPORT CANCELLED" and self.window._active_task is None:
                label.setText(self.window._get_player_status_text())

        QTimer.singleShot(2000, restore)
        if was_split:
            QMessageBox.information(
                self.window, "Export MP3", "Export cancelled. The partial files and their folder were removed."
            )

    def export_audio(self) -> None:
        """
        Export document audio (original or translated) to an MP3 file non-modally.

        Purpose:
            Prompts user for output file path and spawns an ExportAudioWorker thread.
            Progress is shown in the top-right LCD badge alternating with player state,
            and the Export button dynamically becomes a red [ ✕ Cancel Export ] button.

        Usage:
            Connected to Export Audio button and Ctrl+E shortcut.
        """
        if self.worker is not None:
            self.cancel_export(notify=True)
            return

        if getattr(self.window, "load_worker", None) is not None:
            QMessageBox.information(
                self.window, "Export Audio", "Please wait until the document finishes loading before exporting audio."
            )
            return

        if getattr(self.window, "translate_worker", None) is not None:
            QMessageBox.information(
                self.window, "Export Audio", "Please wait until translation finishes before exporting audio."
            )
            return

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
                QMessageBox.warning(self.window, "Export Audio", "Please open a document or paste text first.")
                return

        doc_name = self.window.coord.extracted.document.name

        # Detect whether the active view is the translated tab or original
        is_translated_tab = (
            self.window.preview.currentWidget() == self.window.preview.translated_edit
            or (self.window.coord.translate_enabled and bool(self.window.coord.extracted.translated_text))
        )
        if is_translated_tab and self.window.coord.extracted.translated_text:
            text = self.window.coord.extracted.translated_text
            chunks = [c for c in text.split("\n\n") if c.strip()] or [text]
            lang = getattr(self.window.coord.extracted, "selected_language", None) or "translated"
            default_name = f"{pathlib.Path(doc_name).stem}_{lang}.mp3"
        else:
            chunks = self.window.coord.get_chunks()
            lang = self.window.lang_combo.currentText()
            default_name = f"{pathlib.Path(doc_name).stem}.mp3"

        if not chunks:
            QMessageBox.warning(self.window, "Export Audio", "Document has no text to export.")
            return

        stem = pathlib.Path(default_name).stem
        plan = self._choose_export_plan(chunks, stem)
        if plan is None:
            return
        split = len(plan) > 1
        created_folder = False
        if split:
            base_dir = QFileDialog.getExistingDirectory(self.window, "Choose where to create the export folder")
            if not base_dir:
                return
            try:
                folder, created_folder = _new_export_folder(pathlib.Path(base_dir), stem)
            except OSError as e:
                QMessageBox.critical(self.window, "Export MP3", f"Could not create the export folder:\n{e}")
                return
            out_path = str(folder)
        else:
            out_path, _ = QFileDialog.getSaveFileName(
                self.window, "Export Document to MP3", default_name, "MP3 Audio (*.mp3)"
            )
            if not out_path:
                return
            if not out_path.lower().endswith(".mp3"):
                out_path = f"{out_path}.mp3"

        voice = self.window._current_voice()
        if voice is None or not voice.available or getattr(voice, "language", None) != lang:
            voice = self.window._pick_available(lang)
        if voice is None:
            QMessageBox.critical(self.window, "Export MP3", f"No voice available for language [{lang}].")
            return

        try:
            factory = self.window._engine_factory_for(voice, for_export=True)
        except TypeError:
            factory = self.window._engine_factory_for(voice)

        # Set export cancel state on button and lock translate button + menu item
        self.window.btn_action_export.setText("✕ Cancel Export")
        self.window.btn_action_export.setObjectName("btn_action_cancel")
        self.window._repolish(self.window.btn_action_export)
        self.window.btn_action_translate.setEnabled(False)
        if hasattr(self.window, "action_translate_menu") and self.window.action_translate_menu is not None:
            self.window.action_translate_menu.setEnabled(False)
        if hasattr(self.window, "chk_translate") and self.window.chk_translate is not None:
            self.window.chk_translate.setEnabled(False)

        if hasattr(self.window, "btn_cancel_task"):
            self.window.btn_cancel_task.show()
        if hasattr(self.window, "action_export_menu") and self.window.action_export_menu is not None:
            self.window.action_export_menu.setText("✕ Cancel Audio Export")

        self.window._start_task_lcd("export", "EXPORT 0% [        ]")

        extracted = self.window.coord.extracted
        document_lang = getattr(extracted, "detected_language", None) if extracted is not None else None
        if split:
            from readgoblin.export.split_plan import part_file_names

            worker = SplitExportWorker(
                factory,
                voice,
                chunks,
                plan,
                out_path,
                part_file_names(plan),
                album=stem,
                speed=self.window.coord.speed,
                volume=self.window.volume,
                document_lang=document_lang,
                created_folder=created_folder,
            )
        else:
            worker = ExportAudioWorker(
                factory,
                voice,
                chunks,
                out_path,
                self.window.coord.speed,
                self.window.volume,
                document_lang=document_lang,
            )
        self.worker = worker

        def on_prog(current: int, total: int) -> None:
            if getattr(self, "worker", None) is not worker or self.window._active_task != "export":
                return
            pct = int(round((current / total) * 100)) if total > 0 else 0
            pct = max(0, min(100, pct))
            bars = int(round((pct / 100) * 8))
            bar_str = "█" * bars + " " * (8 - bars)
            self.window._update_task_lcd(f"EXPORT {pct}% [{bar_str}]")

        def on_fin(saved_path: str) -> None:
            if getattr(self, "worker", None) is not worker or self.window._active_task != "export":
                return
            self.worker = None
            if hasattr(self.window, "btn_cancel_task"):
                self.window.btn_cancel_task.hide()
            if hasattr(self.window, "action_export_menu") and self.window.action_export_menu is not None:
                self.window.action_export_menu.setText("💾 &Export Audio (.mp3)...")
            self.window._reset_action_buttons()
            self.window._refresh()
            try:
                if not worker.wait(500):
                    self.window.playback_ctl.worker_manager.retire_worker(worker)
                else:
                    worker.deleteLater()
            except Exception:
                pass
            self.window._update_task_lcd("EXPORT DONE", force=True)
            QTimer.singleShot(2000, lambda: self.window._stop_task_lcd() if self.window._active_task == "export" else None)
            done_text = (
                f"MP3 files successfully exported to the folder:\n{saved_path}"
                if split
                else f"MP3 audio successfully exported to:\n{saved_path}"
            )
            QMessageBox.information(self.window, "Export MP3", done_text)

        def on_err(err_msg: str) -> None:
            if getattr(self, "worker", None) is not worker or self.window._active_task != "export":
                return
            self.worker = None
            self.window._stop_task_lcd()
            self.window._reset_action_buttons()
            if hasattr(self.window, "btn_cancel_task"):
                self.window.btn_cancel_task.hide()
            if hasattr(self.window, "action_export_menu") and self.window.action_export_menu is not None:
                self.window.action_export_menu.setText("💾 &Export Audio (.mp3)...")
            self.window._refresh()
            try:
                if not worker.wait(500):
                    self.window.playback_ctl.worker_manager.retire_worker(worker)
                else:
                    worker.deleteLater()
            except Exception:
                pass
            if err_msg and err_msg != "cancelled":
                if err_msg.startswith("DISK_FULL:"):
                    clean_msg = err_msg[len("DISK_FULL:"):].strip()
                    QMessageBox.critical(
                        self.window, "Disk Full — Export Audio", clean_msg
                    )
                else:
                    QMessageBox.critical(
                        self.window, "Export MP3 Failed", f"Could not export MP3 audio:\n{err_msg}"
                    )

        self.worker.progress.connect(on_prog)
        self.worker.export_finished.connect(on_fin)
        self.worker.failed.connect(on_err)
        self.worker.start()

    def _choose_export_plan(self, chunks: list[str], title: str) -> list | None:
        """Ask how to export (one file, per chapter, by duration); None when the user cancels."""
        from PySide6.QtWidgets import QDialog

        from readgoblin.ui.export_dialog import ExportOptionsDialog

        coord = self.window.coord
        if chunks == coord.get_chunks():
            sections = coord.get_sections()
        else:
            from readgoblin.text.normalize import detect_headings

            sections = [(i, t) for i, t in detect_headings(chunks) if 0 <= i < len(chunks)]
        dlg = ExportOptionsDialog(chunks, sections, coord.speed, title, self.window)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None
        return dlg.plan()

    def on_export_audio(self) -> None:
        """Alias for export_audio."""
        self.export_audio()


def _new_export_folder(base: pathlib.Path, name: str) -> tuple[pathlib.Path, bool]:
    """A folder for a split export: ``base/name``, or ``name (2)``... when it exists and is not empty.

    Returns the folder and whether it was created now (so a cancelled export can remove it).
    """
    from readgoblin.export.split_plan import safe_file_name

    stem = safe_file_name(name)
    for n in range(1, 1000):
        folder = base / (stem if n == 1 else f"{stem} ({n})")
        if folder.exists():
            if folder.is_dir() and not any(folder.iterdir()):
                return folder, False
            continue
        folder.mkdir(parents=True)
        return folder, True
    raise OSError(f"No free folder name for {stem!r} in {base}")

