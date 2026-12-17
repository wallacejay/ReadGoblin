"""Changing the reading rules while narrating reaches the running SpeakWorker."""

from unittest.mock import MagicMock

from readgoblin.app.coordinator import SILENT_CHUNK
from readgoblin.ui.workers import SpeakWorker


def _worker(chunks):
    return SpeakWorker(MagicMock(), MagicMock(), chunks, start_index=0, speed=1.0)


def test_update_chunks_replaces_paragraphs_and_drops_prefetch():
    worker = _worker(["body", "C. Emary, Phys. Rev. E 67 (2003).", "tail"])
    worker._clear_prefetch = MagicMock()
    assert worker.update_chunks(["body", SILENT_CHUNK, "tail"]) is True
    assert worker.chunks[1] == SILENT_CHUNK
    worker._clear_prefetch.assert_called_once()


def test_update_chunks_ignores_a_list_of_different_length():
    worker = _worker(["a", "b"])
    assert worker.update_chunks(["a"]) is False
    assert worker.chunks == ["a", "b"]
