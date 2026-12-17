import socket
import pytest

try:
    import urllib3  # Pre-warm module-level IPv6 detection probe so import side-effects don't trip socket guards
except ImportError:
    pass

from readgoblin.app.errors import TranslationError, TtsError


def test_no_socket_during_readers(monkeypatch):
    attempts = []

    def fail(*a, **k):
        attempts.append(("socket", a, k))
        raise AssertionError("Network call detected — offline violation")

    monkeypatch.setattr(socket, "socket", fail)
    monkeypatch.setattr(socket, "create_connection", fail)
    monkeypatch.setattr(socket, "getaddrinfo", fail)

    from pathlib import Path
    from readgoblin.document.txt_reader import TxtReader
    from readgoblin.document.markdown_reader import MarkdownReader

    p = Path("tests/fixtures/sample.txt")
    if p.exists():
        ex = TxtReader().read(p)
        assert ex.cleaned_text != ""

    p2 = Path("tests/fixtures/sample.md")
    if p2.exists():
        ex2 = MarkdownReader().read(p2)
        assert ex2.cleaned_text != ""

    assert attempts == [], f"Network access attempted during reader extraction: {attempts}"


def test_translator_offline_without_model(monkeypatch):
    attempts = []

    def fail(*a, **k):
        attempts.append(("socket", a, k))
        raise AssertionError("Network call during translate")

    monkeypatch.setattr(socket, "socket", fail)
    monkeypatch.setattr(socket, "create_connection", fail)
    monkeypatch.setattr(socket, "getaddrinfo", fail)
    from readgoblin.translation.argos_translator import ArgosTranslator

    t = ArgosTranslator()
    # is_available() must complete without making network calls (socket is blocked)
    result = t.is_available()
    assert isinstance(result, bool), f"Expected bool, got {type(result)}"
    try:
        t.translate("Hello world")
        # If it succeeds, model is installed and no network call was made ✓
    except Exception:
        pass  # Model not found or not installed is acceptable, but network calls must fail the test

    assert attempts == [], f"Network access attempted during translation: {attempts}"


def test_tts_offline(monkeypatch):
    attempts = []

    def fail(*a, **k):
        attempts.append(("socket", a, k))
        raise AssertionError("Network call during TTS")

    monkeypatch.setattr(socket, "socket", fail)
    monkeypatch.setattr(socket, "create_connection", fail)
    monkeypatch.setattr(socket, "getaddrinfo", fail)
    from readgoblin.speech.pyttsx3_engine import Pyttsx3Engine
    from readgoblin.speech.sherpa_engine import SherpaEngine
    from readgoblin.speech.base import Voice

    e = SherpaEngine()
    v = Voice(id="test", name="test", language="en", engine="test")
    try:
        list(e.synthesize("hello", v, 1.0))
    except Exception:
        pass

    e2 = Pyttsx3Engine()
    try:
        list(e2.synthesize("hello", v, 1.0))
    except Exception:
        pass

    assert attempts == [], f"Network access attempted during TTS: {attempts}"
