"""
Dependency smoke and contract hardening tests for ReadGoblin.

Verifies third-party integration contracts and safety invariants for:
- Argos Translate (sentence boundary engine, default compute precision, log suppression, portable isolation)
- Stanza (offline network interception)
- Sherpa-ONNX (tokens.txt LF normalization, permission fallback, tokens generation from json)
- Piper (binary resolution contract, Windows .exe resolution, frozen execution paths)
- Speech volume scaling (NumPy vectorized scaling across Piper, Sherpa, and Pyttsx3 engines)
"""

import io
import math
import os
import pathlib
import sys
import tempfile
import wave
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from readgoblin.app.logging_config import setup_logging
from readgoblin.speech.audio import scale_pcm_volume
from readgoblin.speech.piper_engine import get_piper_bin, piper_available, PiperEngine
from readgoblin.speech.pyttsx3_engine import Pyttsx3Engine
from readgoblin.speech.sherpa_engine import (
    SherpaEngine,
    generate_tokens_from_json,
    get_or_create_model_tokens,
    sanitize_tokens_file,
)
from readgoblin.translation.argos_translator import (
    ArgosTranslator,
    configure_argos_settings,
)


def _generate_synthetic_pcm16_wav(
    duration_sec: float = 0.1,
    sample_rate: int = 16000,
    frequency: float = 440.0,
    amplitude: int = 20000,
) -> bytes:
    """Generate a clean in-memory 16-bit PCM WAV byte string with known amplitude."""
    num_samples = int(duration_sec * sample_rate)
    samples = np.array(
        [
            int(amplitude * math.sin(2.0 * math.pi * frequency * t / sample_rate))
            for t in range(num_samples)
        ],
        dtype=np.int16,
    )
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(samples.tobytes())
    return bio.getvalue()


class TestArgosTranslateContract:
    """Smoke tests for Argos Translate runtime settings and contracts."""

    def test_argos_environment_defaults(self):
        """Verify environment variables are set to stable defaults."""
        configure_argos_settings()
        assert os.environ.get("ARGOS_CHUNK_TYPE") == "MINISBD"
        assert os.environ.get("ARGOS_COMPUTE_TYPE") == "default"

    def test_argos_portable_mode_isolation(self, monkeypatch, tmp_path):
        """Verify frozen application isolates Argos packages and cache inside local data directory."""
        fake_exe = tmp_path / "readgoblin.exe"
        fake_exe.touch()

        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "executable", str(fake_exe))
        monkeypatch.delenv("ARGOS_PACKAGES_DIR", raising=False)

        configure_argos_settings()

        expected_packages = str(tmp_path / "data" / "argos-translate" / "packages")
        assert os.environ.get("ARGOS_PACKAGES_DIR") == expected_packages

    def test_argos_settings_module_configuration(self):
        """Verify configure_argos_settings sets attributes on argostranslate.settings if present."""
        configure_argos_settings()
        try:
            import argostranslate.settings as argos_settings

            assert argos_settings.compute_type == "default"
            chunk_type_enum = getattr(argos_settings, "ChunkType", None)
            if chunk_type_enum and hasattr(chunk_type_enum, "MINISBD"):
                assert argos_settings.chunk_type == chunk_type_enum.MINISBD
        except ImportError:
            pytest.skip("argostranslate not installed in test environment")

    def test_argos_logging_suppression(self):
        """Verify argostranslate loggers and info callbacks are silenced by setup_logging."""
        setup_logging(level="WARNING")
        try:
            import argostranslate.utils

            assert argostranslate.utils.logger.level >= 30  # WARNING or higher
            assert argostranslate.utils.logger.propagate is False
            # Verify dummy info callable does not raise
            argostranslate.utils.info("Test message should be discarded")
        except ImportError:
            pytest.skip("argostranslate not installed in test environment")


class TestStanzaOfflineContract:
    """Smoke tests ensuring Stanza cannot trigger unexpected network downloads."""

    def test_stanza_offline_interception_applied(self):
        """Verify _ensure_stanza_offline wraps Pipeline.__init__ and forces offline mode."""
        orig_calls = []

        class DummyPipeline:
            def __init__(self, *args, **kwargs):
                orig_calls.append((args, kwargs))

        class DummyStanza:
            Pipeline = DummyPipeline

            class DownloadMethod:
                REUSE_RESOURCES = "reuse_resources"

        with patch.dict(sys.modules, {"stanza": DummyStanza}):
            ArgosTranslator._ensure_stanza_offline()

            # Verify it was wrapped
            wrapped_init = DummyStanza.Pipeline.__init__
            assert getattr(wrapped_init, "_readgoblin_offline", False) is True

            # Call wrapped_init without download_method and assert injected
            pipe_instance = DummyStanza.Pipeline(lang="es", processors="tokenize")
            assert len(orig_calls) == 1
            args, kwargs = orig_calls[0]
            assert kwargs.get("download_method") == "reuse_resources"

    def test_stanza_offline_idempotency(self):
        """Verify calling _ensure_stanza_offline multiple times does not chain wraps."""
        class DummyPipeline:
            def __init__(self, *args, **kwargs):
                pass

        class DummyStanza:
            Pipeline = DummyPipeline

            class DownloadMethod:
                REUSE_RESOURCES = "reuse_resources"

        with patch.dict(sys.modules, {"stanza": DummyStanza}):
            ArgosTranslator._ensure_stanza_offline()
            first_wrapped = DummyStanza.Pipeline.__init__
            ArgosTranslator._ensure_stanza_offline()
            second_wrapped = DummyStanza.Pipeline.__init__

            assert first_wrapped is second_wrapped

    def test_stanza_offline_resilient_to_missing_package(self):
        """Verify missing stanza package does not raise any exception."""
        with patch.dict(sys.modules, {"stanza": None}):
            # Should silently pass without exception
            ArgosTranslator._ensure_stanza_offline()


class TestSherpaOnnxContract:
    """Smoke tests for Sherpa-ONNX model token sanitization and generator."""

    def test_sanitize_tokens_file_normalizes_crlf_to_lf(self, tmp_path):
        """Ensure CRLF endings are converted to UNIX LF to prevent sherpa C++ abort."""
        tokens_file = tmp_path / "tokens.txt"
        crlf_content = b"<blank> 0\r\na 1\r\nb 2\r\n"
        tokens_file.write_bytes(crlf_content)

        sanitized_path = sanitize_tokens_file(tokens_file)
        result_bytes = sanitized_path.read_bytes()

        assert b"\r" not in result_bytes
        assert result_bytes == b"<blank> 0\na 1\nb 2\n"

    def test_sanitize_tokens_file_idempotent_on_clean_lf(self, tmp_path):
        """Ensure already clean tokens file is left untouched."""
        tokens_file = tmp_path / "clean_tokens.txt"
        lf_content = b"<blank> 0\na 1\nb 2\n"
        tokens_file.write_bytes(lf_content)

        sanitized_path = sanitize_tokens_file(tokens_file)
        assert sanitized_path == tokens_file
        assert sanitized_path.read_bytes() == lf_content

    def test_sanitize_tokens_file_readonly_fallback(self, tmp_path, monkeypatch):
        """Verify fallback to temporary cache if source tokens file cannot be written in-place."""
        tokens_file = tmp_path / "readonly_tokens.txt"
        tokens_file.write_bytes(b"token 1\r\n")

        # Mock open on this specific path to raise PermissionError on write
        real_open = open

        def guarded_open(file, mode="r", *args, **kwargs):
            if str(file) == str(tokens_file) and "w" in mode:
                raise PermissionError("Access is denied")
            return real_open(file, mode, *args, **kwargs)

        with patch("builtins.open", side_effect=guarded_open):
            result_path = sanitize_tokens_file(tokens_file)
            assert result_path != tokens_file
            assert result_path.is_file()
            assert b"\r" not in result_path.read_bytes()

    def test_generate_tokens_from_json(self, tmp_path):
        """Verify generate_tokens_from_json parses phoneme map and writes sorted tokens."""
        import json

        json_path = tmp_path / "model.json"
        phonemes = {
            "phoneme_id_map": {
                "<blank>": [0],
                "h": [1],
                "e": [2],
                "l": [3],
                "o": [4],
            }
        }
        json_path.write_text(json.dumps(phonemes), encoding="utf-8")

        tokens_path = generate_tokens_from_json(
            json_path, target_stem="model", target_dir=tmp_path
        )
        assert tokens_path is not None
        assert tokens_path.is_file()

        lines = tokens_path.read_text(encoding="utf-8").splitlines()
        assert lines[0] == "<blank> 0"
        assert lines[1] == "h 1"
        assert lines[2] == "e 2"
        assert lines[3] == "l 3"
        assert lines[4] == "o 4"

    def test_get_or_create_model_tokens_resolution(self, tmp_path):
        """Verify get_or_create_model_tokens resolves adjacent .tokens.txt properly."""
        model_file = tmp_path / "vits-model.onnx"
        model_file.touch()
        tokens_file = tmp_path / "vits-model.tokens.txt"
        tokens_file.write_bytes(b"<blank> 0\n")

        resolved = get_or_create_model_tokens(model_file)
        assert resolved is not None
        assert resolved.name == "vits-model.tokens.txt"


class TestPiperBinaryContract:
    """Smoke tests for Piper binary resolution contract."""

    def test_piper_bin_windows_extension(self):
        """On Windows, get_piper_bin must return a Path pointing to a .exe file."""
        bin_path = get_piper_bin()
        assert isinstance(bin_path, pathlib.Path)
        if sys.platform == "win32":
            assert bin_path.suffix.lower() == ".exe"

    def test_piper_available_safe_query(self):
        """piper_available must return a boolean without raising uncaught exceptions."""
        avail = piper_available()
        assert isinstance(avail, bool)

    def test_piper_bin_resolution_priority_frozen(self, monkeypatch, tmp_path):
        """Verify PyInstaller frozen resolution finds piper.exe next to executable."""
        fake_exe = tmp_path / "readgoblin.exe"
        fake_exe.touch()
        piper_dir = tmp_path / "piper_bin"
        piper_dir.mkdir(parents=True)
        bin_name = "piper.exe" if sys.platform == "win32" else "piper"
        fake_piper = piper_dir / bin_name
        fake_piper.touch()

        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "executable", str(fake_exe))

        resolved = get_piper_bin()
        assert resolved == fake_piper


class TestVectorizedAudioScalingContract:
    """Smoke tests verifying vectorized NumPy volume scaling across all speech engines."""

    def test_scale_pcm_volume_full_gain(self):
        """At volume 1.0 (>= 0.999), scale_pcm_volume returns the original WAV unmodified."""
        wav = _generate_synthetic_pcm16_wav(amplitude=15000)
        scaled = scale_pcm_volume(wav, 1.0)
        assert scaled == wav

    def test_scale_pcm_volume_half_gain(self):
        """At volume 0.5, audio amplitudes must be scaled by ~50%."""
        wav = _generate_synthetic_pcm16_wav(duration_sec=0.05, amplitude=20000)
        scaled = scale_pcm_volume(wav, 0.5)
        assert scaled != wav

        with wave.open(io.BytesIO(scaled), "rb") as r:
            frames = r.readframes(r.getnframes())
            scaled_samples = np.frombuffer(frames, dtype=np.int16)

        max_amp = np.max(np.abs(scaled_samples))
        # Expected max amplitude ~10000 (within rounding of float multiplication)
        assert 9800 <= max_amp <= 10200

    def test_scale_pcm_volume_zero_gain(self):
        """At volume 0.0, output audio must be completely muted (all zeros)."""
        wav = _generate_synthetic_pcm16_wav(duration_sec=0.05, amplitude=20000)
        scaled = scale_pcm_volume(wav, 0.0)

        with wave.open(io.BytesIO(scaled), "rb") as r:
            frames = r.readframes(r.getnframes())
            scaled_samples = np.frombuffer(frames, dtype=np.int16)

        assert np.all(scaled_samples == 0)

    def test_scale_pcm_volume_clamps_bounds(self):
        """Negative volume clamps to 0.0, volume > 1.0 clamps to 1.0."""
        wav = _generate_synthetic_pcm16_wav(duration_sec=0.05, amplitude=16000)

        scaled_neg = scale_pcm_volume(wav, -0.5)
        with wave.open(io.BytesIO(scaled_neg), "rb") as r:
            frames = r.readframes(r.getnframes())
            samples_neg = np.frombuffer(frames, dtype=np.int16)
        assert np.all(samples_neg == 0)

        scaled_high = scale_pcm_volume(wav, 1.5)
        assert scaled_high == wav

    def test_scale_pcm_volume_handles_invalid_data(self):
        """Corrupt or non-WAV bytes must be returned unchanged without raising exceptions."""
        assert scale_pcm_volume(b"", 0.5) == b""
        assert scale_pcm_volume(b"NOT_A_WAV_FILE", 0.5) == b"NOT_A_WAV_FILE"

    def test_speech_engines_volume_scaling_delegation(self):
        """Verify PiperEngine, Pyttsx3Engine, and SherpaEngine all delegate volume scaling."""
        wav = _generate_synthetic_pcm16_wav(duration_sec=0.05, amplitude=20000)

        # 1. Pyttsx3Engine
        with patch("pyttsx3.init"):
            pyttsx3_engine = Pyttsx3Engine()
            pyttsx3_engine.set_volume(0.5)
            scaled_pyttsx3 = pyttsx3_engine._scale_volume(wav)
            with wave.open(io.BytesIO(scaled_pyttsx3), "rb") as r:
                s_pyttsx3 = np.frombuffer(r.readframes(r.getnframes()), dtype=np.int16)
            assert 9800 <= np.max(np.abs(s_pyttsx3)) <= 10200

        # 2. PiperEngine
        piper_engine = PiperEngine(model_path="dummy.onnx")
        piper_engine.set_volume(0.5)
        scaled_piper = piper_engine._scale_volume(wav)
        with wave.open(io.BytesIO(scaled_piper), "rb") as r:
            s_piper = np.frombuffer(r.readframes(r.getnframes()), dtype=np.int16)
        assert 9800 <= np.max(np.abs(s_piper)) <= 10200

        # 3. SherpaEngine
        sherpa_engine = SherpaEngine.__new__(SherpaEngine)
        sherpa_engine._volume = 0.5
        scaled_sherpa = sherpa_engine._scale_volume(wav)
        with wave.open(io.BytesIO(scaled_sherpa), "rb") as r:
            s_sherpa = np.frombuffer(r.readframes(r.getnframes()), dtype=np.int16)
        assert 9800 <= np.max(np.abs(s_sherpa)) <= 10200
