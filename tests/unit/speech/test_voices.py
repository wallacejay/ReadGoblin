import pytest

from readgoblin.speech.base import Voice
from readgoblin.speech.voices import infer_language_from_name, pick_voice, scan_onnx_dir

# Minimal fake ONNX payload carrying the sherpa-onnx VITS metadata key (BUG-062).
SHERPA_FAKE = b"fake onnx graph\x00sample_rate\x0022050"


def test_infer_language():
    assert infer_language_from_name("es_MX-claude-high") == "es"
    assert infer_language_from_name("en_US-amy-medium") == "en"
    assert infer_language_from_name("Microsoft David Desktop") == "en"
    assert infer_language_from_name("fr_FR-siwis-medium") == "fr"
    assert infer_language_from_name("ja_JP-haruka") == "ja"
    assert infer_language_from_name("de_DE-hedda") == "de"


def test_scan_onnx_dir(tmp_path):
    (tmp_path / "en_US-test-medium.onnx").write_bytes(SHERPA_FAKE)
    (tmp_path / "en_US-test-medium.onnx.json").write_text("{}")
    (tmp_path / "es_MX-test-high.onnx").write_bytes(SHERPA_FAKE)
    import pathlib

    voices = scan_onnx_dir(tmp_path)
    by_id = {pathlib.Path(v.id).name: v.language for v in voices}
    assert by_id["en_US-test-medium.onnx"] == "en"
    assert by_id["es_MX-test-high.onnx"] == "es"


def test_scan_real_voices_dir(tmp_path):
    """Hermetic test scanning mock Sherpa/ONNX voices in an isolated directory."""
    d = tmp_path / "mock_voices"
    d.mkdir(parents=True, exist_ok=True)
    (d / "en_US-test-medium.onnx").write_bytes(SHERPA_FAKE)
    (d / "en_US-test-medium.tokens.txt").write_text("tok", encoding="utf-8")
    (d / "es_MX-test-high.onnx").write_bytes(SHERPA_FAKE)
    (d / "es_MX-test-high.tokens.txt").write_text("tok", encoding="utf-8")

    voices = scan_onnx_dir(d)
    langs = {v.language for v in voices}
    assert "en" in langs
    assert "es" in langs


@pytest.mark.needs_voices
def test_scan_real_voices_installed_if_present():
    """Optional non-hermetic check for real installed voices if present."""
    import pytest
    from readgoblin.speech.voices import get_voices_dir

    voices = scan_onnx_dir(get_voices_dir())
    if not voices:
        pytest.skip("No installed voices found in voices/ directory.")
    for v in voices:
        assert v.language, f"Voice {v.id} has empty language" 


def test_pick_voice_prefers_primary():
    """pick_voice returns primary-engine voice when available, fallback otherwise — never None
    when at least one engine has an available voice."""

    class PrimaryEngine:
        def list_voices(self):
            return [Voice(id="a", name="en_primary", language="en", engine="primary", available=True)]

    class FallbackEngine:
        def list_voices(self):
            return [Voice(id="b", name="en_fallback", language="en", engine="fallback", available=True)]

    # Primary has a voice → should return the primary voice
    v = pick_voice("en", PrimaryEngine(), FallbackEngine())
    assert v is not None
    assert v.id == "a"  # primary engine preferred

    # Primary engine has no voices → fallback voice returned
    class EmptyEngine:
        def list_voices(self):
            return []

    v2 = pick_voice("en", EmptyEngine(), FallbackEngine())
    assert v2 is not None
    assert v2.id == "b"  # falls back correctly


def test_scan_marks_sherpa_unavailable_until_converted(tmp_path):
    """An unconverted model (no sherpa metadata) must never be offered as an available Sherpa voice."""
    (tmp_path / "en_US-test-medium.onnx").write_bytes(b"fake")
    voices = scan_onnx_dir(tmp_path)
    assert not any(v.available for v in voices)


def test_pick_voice_skips_unavailable():
    class Empty:
        def list_voices(self):
            return [Voice(id="x", name="x", language="en", engine="sherpa", available=False)]

    class Full:
        def list_voices(self):
            return [Voice(id="y", name="y", language="en", engine="pyttsx3", available=True)]

    v = pick_voice("en", Empty(), Full())
    assert v is not None and v.id == "y"


def test_coordinator_chunks():
    from readgoblin.app.coordinator import Coordinator

    c = Coordinator()
    assert c.get_chunks() == []
    c.extracted = type(
        "E",
        (),
        {"cleaned_text": "a\n\nb\n\nc", "translated_text": None, "original_text": "a\n\nb\n\nc"},
    )()
    c.translate_enabled = False
    assert c.get_chunks() == ["a", "b", "c"]


def test_scan_relative_path_deduplication(tmp_path):
    """Verify that models with the same filename in different subdirectories are not deduplicated,
    while models in the same relative path across multiple scan targets are deduplicated."""
    from unittest.mock import patch
    from readgoblin.speech.voices import scan_piper_dir

    dir1 = tmp_path / "dir1"
    dir2 = tmp_path / "dir2"
    dir1.mkdir()
    dir2.mkdir()

    # Subdirectory in dir1: sub/en_US-voice.onnx
    sub = dir1 / "sub"
    sub.mkdir()
    (sub / "en_US-voice.onnx").write_bytes(b"data1")
    (sub / "en_US-voice.onnx.json").write_text("{}")

    # Root in dir1: en_US-voice.onnx (same filename, different relative path)
    (dir1 / "en_US-voice.onnx").write_bytes(b"data2")
    (dir1 / "en_US-voice.onnx.json").write_text("{}")

    # Duplicate of root in dir2: en_US-voice.onnx (same relative path across scan targets)
    (dir2 / "en_US-voice.onnx").write_bytes(b"data3")
    (dir2 / "en_US-voice.onnx.json").write_text("{}")

    with patch("readgoblin.speech.voices.get_voices_dir", return_value=dir1), \
         patch("readgoblin.app.paths.bundled_voices_dirs", return_value=[dir2]), \
         patch("readgoblin.speech.piper_engine.piper_available", return_value=True):
        voices = scan_piper_dir()
        assert len(voices) == 2
        ids = [v.id for v in voices]
        assert any("sub" in vid for vid in ids)
