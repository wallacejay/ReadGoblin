"""Split export: planning the cuts, file names, ID3 tags, the export folder and the split worker."""
import io
import itertools
import wave

import pytest

from readgoblin.export.id3 import id3_tag, prepend_tag
from readgoblin.export.split_plan import (
    WORDS_PER_MINUTE,
    by_chapters,
    by_duration,
    estimate_seconds,
    format_duration,
    part_file_names,
    safe_file_name,
    single_file,
)


def minutes_of_text(minutes: float) -> str:
    """A paragraph that takes about ``minutes`` to read at speed 1.0."""
    return " ".join(["word"] * int(WORDS_PER_MINUTE * minutes))


def test_estimate_and_format():
    chunks = [minutes_of_text(60), minutes_of_text(70)]
    assert format_duration(estimate_seconds(chunks)) == "≈ 2 h 10 min"
    assert format_duration(estimate_seconds(chunks, speed=2.0)) == "≈ 1 h 5 min"
    assert format_duration(1) == "≈ 1 min"


def test_single_file_keeps_every_chunk():
    assert [(p.start, p.end) for p in single_file(["a", "b"], "Book")] == [(0, 2)]


def test_by_duration_cuts_between_paragraphs_and_joins_a_tiny_last_file():
    chunks = [minutes_of_text(1)] * 61  # 61 one-minute paragraphs
    parts = by_duration(chunks, 30)
    assert [(p.start, p.end) for p in parts] == [(0, 30), (30, 61)]  # the 1-minute tail joins the last file
    assert [p.title for p in parts] == ["Part 1", "Part 2"]
    longer = by_duration([minutes_of_text(1)] * 45, 30)
    assert [(p.start, p.end) for p in longer] == [(0, 30), (30, 45)]  # a 15-minute tail is a file of its own


def test_by_chapters_joins_short_and_splits_long_chapters():
    one_minute = minutes_of_text(1)
    chunks = [one_minute] * (1 + 20 + 22 + 130)  # preface 1 min, chapters of 20, 22 and 130 min
    sections = [(0, "Preface"), (1, "One"), (21, "Two"), (43, "Long")]
    parts = by_chapters(chunks, sections)
    titles = [p.title for p in parts]
    assert titles[:2] == ["Preface - One", "Two"]  # the 1-minute preface is joined with chapter One
    assert (parts[0].start, parts[0].end) == (0, 21)
    assert titles[2:] == ["Long (1/3)", "Long (2/3)", "Long (3/3)"]
    assert parts[-1].end == len(chunks)
    assert all(a.end == b.start for a, b in itertools.pairwise(parts))


def test_a_long_chapter_made_of_one_paragraph_stays_whole():
    parts = by_chapters([minutes_of_text(10), minutes_of_text(90)], [(0, "A"), (1, "B")])
    assert [p.title for p in parts] == ["A", "B"]


def test_by_chapters_without_chapters_splits_by_duration():
    chunks = [minutes_of_text(1)] * 80
    assert [(p.start, p.end) for p in by_chapters(chunks, [])] == [
        (0, 15), (15, 30), (30, 45), (45, 60), (60, 75), (75, 80)
    ]  # every 15 minutes


def test_file_names_are_numbered_and_safe():
    from readgoblin.export.split_plan import Part

    names = part_file_names([Part(0, 1, "Intro: «Why»?"), Part(1, 2, "Capítulo 2 / Métodos")])
    assert names == ["01 - Intro Why.mp3", "02 - Capítulo 2 Métodos.mp3"]
    assert safe_file_name("???") == "Part"


def test_id3_tag_is_prepended(tmp_path):
    mp3 = tmp_path / "a.mp3"
    mp3.write_bytes(b"\xff\xfbAUDIO")
    prepend_tag(mp3, id3_tag("Introducción", "Libro", 1, 12))
    data = mp3.read_bytes()
    assert data.startswith(b"ID3\x03\x00")
    assert data.endswith(b"\xff\xfbAUDIO")
    assert "Introducción".encode("utf-16-le") in data and "1/12".encode("utf-16-le") in data


def test_new_export_folder_never_reuses_a_non_empty_folder(tmp_path):
    from readgoblin.ui.controllers.export_controller import _new_export_folder

    first, created = _new_export_folder(tmp_path, "My Book")
    assert created and first.name == "My Book"
    (first / "x.mp3").write_bytes(b"x")
    second, created = _new_export_folder(tmp_path, "My Book")
    assert created and second.name == "My Book (2)"


def _wav() -> bytes:
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"\x00\x10" * 2205)
    return bio.getvalue()


class FakeEngine:
    def set_speed(self, speed):
        pass

    def set_volume(self, volume):
        pass

    def synthesize_wav(self, text, voice, speed):
        return _wav()


def test_split_worker_writes_tagged_parts(tmp_path):
    pytest.importorskip("lameenc")
    from readgoblin.export.split_plan import Part, part_file_names
    from readgoblin.speech.base import Voice
    from readgoblin.ui.workers import SplitExportWorker

    chunks = ["First chapter text.", "More of it.", "Second chapter text."]
    parts = [Part(0, 2, "One"), Part(2, 3, "Two")]
    folder = tmp_path / "Book"
    folder.mkdir()
    done, progress = [], []
    w = SplitExportWorker(
        FakeEngine, Voice("v", "V", "en", "dummy", True), chunks, parts, folder, part_file_names(parts), "Book"
    )
    w.export_finished.connect(done.append)
    w.progress.connect(lambda cur, tot: progress.append((cur, tot)))
    w.run()
    assert done == [str(folder)]
    files = sorted(p.name for p in folder.iterdir())
    assert files == ["01 - One.mp3", "02 - Two.mp3"]
    assert all((folder / f).read_bytes().startswith(b"ID3") for f in files)
    assert progress[-1] == (3, 3)


def test_a_failed_split_export_removes_every_file_and_its_folder(tmp_path):
    pytest.importorskip("lameenc")
    from readgoblin.export.split_plan import Part, part_file_names
    from readgoblin.speech.base import Voice
    from readgoblin.ui.workers import SplitExportWorker

    class FailingSecondPart(FakeEngine):
        def synthesize_wav(self, text, voice, speed):
            if "Second" in text:
                raise RuntimeError("boom")
            return _wav()

    folder = tmp_path / "Book"
    folder.mkdir()
    parts = [Part(0, 1, "One"), Part(1, 2, "Two")]
    errors = []
    w = SplitExportWorker(
        FailingSecondPart, Voice("v", "V", "en", "dummy", True), ["First.", "Second."], parts, folder,
        part_file_names(parts), "Book", created_folder=True,
    )
    w.failed.connect(errors.append)
    w.run()
    assert errors and not folder.exists()


def test_export_options_dialog_defaults_to_a_single_file_and_counts_files(qapp):
    from readgoblin.ui.export_dialog import CHAPTERS, DURATION, SINGLE, ExportOptionsDialog

    chunks = [minutes_of_text(1)] * 90
    dlg = ExportOptionsDialog(chunks, [(0, "A"), (45, "B")], 1.0, "Book")
    assert dlg.mode() == SINGLE and len(dlg.plan()) == 1
    assert "1 h 30 min" in dlg.findChild(type(dlg.lbl_files), "export_estimate").text()
    dlg.radio_chapters.setChecked(True)
    assert dlg.mode() == CHAPTERS and [p.title for p in dlg.plan()] == ["A", "B"]
    dlg.spin_minutes.setValue(20)  # changing the minutes selects the by-duration option
    assert dlg.mode() == DURATION and len(dlg.plan()) == 5
    assert dlg.lbl_files.text().startswith("5 MP3 files")


def test_a_split_choice_asks_for_a_folder_and_starts_the_split_worker(qapp, monkeypatch, tmp_path):
    from unittest.mock import MagicMock

    from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument
    from readgoblin.export.split_plan import Part
    from readgoblin.speech.base import Voice
    from readgoblin.ui.main_window import MainWindow
    from readgoblin.ui.workers import SplitExportWorker

    text = ["Chapter one text.", "Chapter two text."]
    win = MainWindow()
    win.coord.extracted = ExtractedDocument(
        document=Document(path="book.txt", name="book.txt", format=DocumentFormat.TXT, size_bytes=10),
        original_text="\n\n".join(text),
        cleaned_text="\n\n".join(text),
        paragraphs=text,
    )
    voice = Voice(id="v", name="V", language="en", engine="piper", available=True)
    win.voices = [voice]
    win.lang_combo.setCurrentText("en")
    monkeypatch.setattr(win, "_current_voice", lambda: voice)
    monkeypatch.setattr(win, "_engine_factory_for", lambda *a, **k: MagicMock())
    monkeypatch.setattr(win.export_ctl, "_choose_export_plan", lambda chunks, title: [Part(0, 1, "One"), Part(1, 2, "Two")])
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getExistingDirectory", lambda *a, **k: str(tmp_path))
    started = []
    monkeypatch.setattr(SplitExportWorker, "start", lambda self: started.append(self))

    win.export_ctl.on_export_audio()

    assert len(started) == 1
    worker = started[0]
    assert worker.folder == tmp_path / "book" and worker.folder.is_dir()
    assert worker.file_names == ["01 - One.mp3", "02 - Two.mp3"]
    win.export_ctl.cancel_export()
    win.close()


def test_by_duration_closes_at_the_paragraph_end_nearest_the_target():
    # 4 + 4 minutes: closing after the second paragraph (8 min) misses a 5-minute target by 3 minutes,
    # closing after the first (4 min) by 1 minute, so the file ends after the first paragraph.
    chunks = [minutes_of_text(4), minutes_of_text(4), minutes_of_text(4), minutes_of_text(4)]
    assert [(p.start, p.end) for p in by_duration(chunks, 5)] == [(0, 1), (1, 2), (2, 3), (3, 4)]
    # 4 + 1.5 minutes: 5.5 is half a minute past the target, nearer than 4, so the second paragraph stays.
    chunks = [minutes_of_text(4), minutes_of_text(1.5), minutes_of_text(4), minutes_of_text(1.5)]
    assert [(p.start, p.end) for p in by_duration(chunks, 5)] == [(0, 2), (2, 4)]


def test_by_duration_keeps_a_paragraph_longer_than_the_target_in_its_own_file():
    chunks = [minutes_of_text(1), minutes_of_text(12), minutes_of_text(1), minutes_of_text(4)]
    assert [(p.start, p.end) for p in by_duration(chunks, 5)] == [(0, 1), (1, 2), (2, 4)]


def test_duration_choice_starts_at_three_minutes(qapp):
    from readgoblin.ui.export_dialog import MIN_SPLIT_MINUTES, ExportOptionsDialog

    dlg = ExportOptionsDialog([minutes_of_text(1)] * 20, [], 1.0, "Book")
    assert MIN_SPLIT_MINUTES == 3
    assert dlg.spin_minutes.minimum() == 3
    dlg.spin_minutes.setValue(1)
    assert dlg.spin_minutes.value() == 3


def _running_split_export(monkeypatch, tmp_path):
    from unittest.mock import MagicMock

    from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument
    from readgoblin.export.split_plan import Part
    from readgoblin.speech.base import Voice
    from readgoblin.ui.main_window import MainWindow
    from readgoblin.ui.workers import SplitExportWorker

    text = ["Chapter one text.", "Chapter two text."]
    win = MainWindow()
    win.coord.extracted = ExtractedDocument(
        document=Document(path="book.txt", name="book.txt", format=DocumentFormat.TXT, size_bytes=10),
        original_text="\n\n".join(text),
        cleaned_text="\n\n".join(text),
        paragraphs=text,
    )
    voice = Voice(id="v", name="V", language="en", engine="piper", available=True)
    win.voices = [voice]
    win.lang_combo.setCurrentText("en")
    monkeypatch.setattr(win, "_current_voice", lambda: voice)
    monkeypatch.setattr(win, "_engine_factory_for", lambda *a, **k: MagicMock())
    monkeypatch.setattr(win.export_ctl, "_choose_export_plan", lambda chunks, title: [Part(0, 1, "One"), Part(1, 2, "Two")])
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getExistingDirectory", lambda *a, **k: str(tmp_path))
    monkeypatch.setattr(SplitExportWorker, "start", lambda self: None)
    win.export_ctl.on_export_audio()
    assert isinstance(win.export_ctl.worker, SplitExportWorker)
    return win


def test_user_cancel_of_a_split_export_says_the_files_were_removed(qapp, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QMessageBox

    win = _running_split_export(monkeypatch, tmp_path)
    messages = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: messages.append(a[2]) or QMessageBox.StandardButton.Ok)
    win.export_ctl.on_action_export_clicked()  # the button reads "Cancel Export" while exporting
    assert win.export_ctl.worker is None
    assert win.lbl_status.text() == "EXPORT CANCELLED"
    assert win._active_task is None
    assert messages and "removed" in messages[0]
    win.close()


def test_cancel_caused_by_opening_another_document_stays_silent(qapp, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QMessageBox

    win = _running_split_export(monkeypatch, tmp_path)
    messages = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: messages.append(a[2]) or QMessageBox.StandardButton.Ok)
    win.export_ctl.cancel_export()
    assert win.export_ctl.worker is None
    assert win.lbl_status.text() != "EXPORT CANCELLED"
    assert messages == []
    win.close()



def test_export_options_are_cards_and_start_at_fifteen_minutes(qapp):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    from readgoblin.ui.export_dialog import CHAPTERS, DURATION, SINGLE, ExportOptionsDialog

    dlg = ExportOptionsDialog([minutes_of_text(1)] * 40, [], 1.0, "Book")
    assert dlg.spin_minutes.value() == 15
    assert [card.radio for card in dlg.cards] == [dlg.radio_single, dlg.radio_chapters, dlg.radio_duration]
    assert dlg.mode() == SINGLE and dlg.cards[0].property("selected") == "true"

    def click(widget):
        for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            event = QMouseEvent(kind, QPointF(5, 5), QPointF(5, 5), Qt.MouseButton.LeftButton,
                                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(widget, event)

    click(dlg.cards[1].hint)  # the hint text selects its option too
    assert dlg.mode() == CHAPTERS
    assert dlg.cards[1].property("selected") == "true" and dlg.cards[0].property("selected") == "false"
    click(dlg.cards[2])
    assert dlg.mode() == DURATION
