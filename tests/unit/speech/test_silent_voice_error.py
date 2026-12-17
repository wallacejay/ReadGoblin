"""A voice that returns no audio stops reading with a clear message instead of running on in silence."""

import numpy as np
import pytest
from PySide6.QtWidgets import QMessageBox

from readgoblin.app.errors import TtsError
from readgoblin.speech.base import Voice
from readgoblin.speech.sherpa_engine import _require_audio
from readgoblin.ui.workers import SpeakWorker

VOICE = Voice(id="it_IT-sample-medium", name="Sample", language="it", engine="sherpa", available=True)


def test_empty_audio_for_speakable_text_raises():
    with pytest.raises(TtsError, match='"Sample" produced no audio'):
        _require_audio(np.zeros(0, dtype=np.float32), "Ciao mondo.", VOICE)


def test_empty_audio_for_punctuation_only_is_accepted():
    _require_audio(np.zeros(0, dtype=np.float32), "...", VOICE)
    _require_audio(np.zeros(10, dtype=np.float32), "Ciao.", VOICE)


class _SilentEngine:
    """Engine whose synthesis fails the way a broken Sherpa voice does."""

    def set_speed(self, speed):
        pass

    def set_volume(self, volume):
        pass

    def start(self, text, voice, speed, on_playback_start=None, lead_in_ms=None):
        _require_audio(np.zeros(0, dtype=np.float32), text, voice)

    def stop(self):
        pass


def test_speak_worker_reports_the_voice_message(qapp):
    worker = SpeakWorker(
        engine_factory=_SilentEngine,
        voice=VOICE,
        chunks=["Ciao mondo. Una frase.", "Seconda frase."],
        start_index=0,
        speed=1.0,
        volume=1.0,
    )
    failures = []
    worker.failed.connect(failures.append)
    worker.run()
    assert failures
    assert failures[0].startswith('The voice "Sample" produced no audio')


def test_reading_failure_with_a_user_message_shows_a_warning(qapp, monkeypatch):
    from readgoblin.ui.main_window import MainWindow

    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: shown.append(a[2]) or QMessageBox.StandardButton.Ok)
    win = MainWindow()
    win.playback_ctl.on_worker_failed('The voice "Sample" produced no audio.')
    assert shown == ['The voice "Sample" produced no audio.']
    win.playback_ctl.on_worker_failed("[SpeakWorker] TTS engine error (X): boom")
    assert len(shown) == 1  # technical messages stay in the log and the LCD
    win.close()
