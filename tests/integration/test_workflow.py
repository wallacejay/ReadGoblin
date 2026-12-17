import pathlib

import pytest

from readgoblin.app.coordinator import Coordinator
from readgoblin.app.state import AppState


def test_open_txt_and_playback_flow():
    c = Coordinator()
    p = pathlib.Path("tests/fixtures/sample.txt")
    if not p.exists():
        pytest.skip("no fixture")
    ex = c.open_document(p)
    assert ex.document.name == "sample.txt"
    assert ex.cleaned_text != ""
    assert ex.original_text != ""
    assert c.state.state == AppState.READY
    c.start()
    assert c.state.state == AppState.PLAYING
    c.pause()
    assert c.state.state == AppState.PAUSED
    pos = c.position
    c.resume()
    assert c.state.state == AppState.PLAYING
    assert c.position == pos
    c.set_speed(1.5)
    assert c.speed == 1.5
    c.stop()
    assert c.state.state == AppState.STOPPED
    assert c.position == 0


def test_markdown_extract_via_coordinator():
    c = Coordinator()
    p = pathlib.Path("tests/fixtures/sample.md")
    if not p.exists():
        pytest.skip("no fixture")
    ex = c.open_document(p)
    assert "**" not in ex.cleaned_text
    assert c.state.state == AppState.READY


def test_empty_document_error():
    c = Coordinator()
    p = pathlib.Path("tests/fixtures/empty.txt")
    if not p.exists():
        pytest.skip("no fixture")
    with pytest.raises(Exception):
        c.open_document(p)
    assert c.state.state == AppState.ERROR


def test_original_text_recoverable():
    c = Coordinator()
    p = pathlib.Path("tests/fixtures/sample.txt")
    if not p.exists():
        pytest.skip("no fixture")
    ex = c.open_document(p)
    assert ex.original_text != ""
    assert ex.cleaned_text != ""
    assert ex.original_text is not None


def test_workflow_with_translation_flow(tmp_path):
    p = tmp_path / "academic.txt"
    p.write_text("Introduction paragraph in English.\n\nConclusion paragraph in English.", encoding="utf-8")

    c = Coordinator()
    ex = c.open_document(p)
    assert c.state.state == AppState.READY
    assert c.get_active_text() == ex.cleaned_text
    assert c.is_translated() is False

    # Enable and apply translation
    c.set_translate(True)
    c.set_translated("Párrafo de introducción en español.\n\nPárrafo de conclusión en español.")

    assert c.is_translated() is True
    assert "español" in c.get_active_text()
    assert c.extracted.selected_language == "es"
    assert c.extracted.original_text == "Introduction paragraph in English.\n\nConclusion paragraph in English."

    chunks = c.get_chunks()
    assert len(chunks) == 2
    assert "introducción" in chunks[0]

    # Playback on translated chunks
    c.start()
    assert c.state.state == AppState.PLAYING
    assert c.position == 0

    c.advance()
    assert c.position == 1

    c.advance()
    assert c.state.state == AppState.FINISHED

