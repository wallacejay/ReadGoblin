"""
Unit tests for universal speech loudness normalization and custom voice handling.
"""

import io
import wave
import numpy as np
import pytest

from readgoblin.speech.audio import (
    normalize_speech_samples,
    normalize_speech_audio,
    scale_pcm_volume,
)
from readgoblin.speech.base import Voice
from readgoblin.speech.voices import scan_onnx_dir, scan_piper_dir


def test_normalize_speech_samples_empty_and_silence():
    # Empty
    empty = np.array([], dtype=np.float32)
    assert len(normalize_speech_samples(empty)) == 0

    # Digital silence
    silence = np.zeros(16000, dtype=np.float32)
    norm = normalize_speech_samples(silence)
    assert np.all(norm == 0.0)

    # Near-zero noise (< 1e-4) should not be amplified
    noise = np.random.uniform(-0.00005, 0.00005, 16000).astype(np.float32)
    norm_noise = normalize_speech_samples(noise)
    assert np.max(np.abs(norm_noise)) < 0.001


def test_normalize_speech_samples_quiet_audio():
    """Verify that a quiet voice signal (like Miro was) is amplified towards target RMS."""
    t = np.linspace(0, 1, 16000)
    # 0.15 peak sine
    samples = (np.sin(2 * np.pi * 440 * t) * 0.15).astype(np.float32)
    orig_peak = np.max(np.abs(samples))
    orig_rms = np.sqrt(np.mean(samples**2))

    norm = normalize_speech_samples(samples, target_rms=0.145, max_peak=0.92)
    norm_peak = np.max(np.abs(norm))
    norm_rms = np.sqrt(np.mean(norm**2))

    assert norm_peak > orig_peak
    assert norm_rms > orig_rms
    assert norm_peak <= 0.92 + 1e-4
    assert np.isclose(norm_rms, 0.145, atol=0.03)


def test_normalize_speech_samples_loud_audio():
    """Verify that an overly loud/hot voice signal is attenuated to prevent clipping."""
    t = np.linspace(0, 1, 16000)
    # Loud saturated signal
    samples = (np.sin(2 * np.pi * 440 * t) * 0.98).astype(np.float32)
    orig_rms = np.sqrt(np.mean(samples**2))

    norm = normalize_speech_samples(samples, target_rms=0.145, max_peak=0.92)
    norm_peak = np.max(np.abs(norm))
    norm_rms = np.sqrt(np.mean(norm**2))

    assert norm_peak <= 0.92 + 1e-4
    assert norm_rms < orig_rms


def test_normalize_speech_audio_wav_roundtrip():
    """Verify WAV bytes decode, normalize, and re-encode to valid 16-bit PCM WAV."""
    sample_rate = 22050
    t = np.linspace(0, 1, sample_rate)
    # Low amplitude audio in 16-bit PCM
    float_samples = np.sin(2 * np.pi * 440 * t) * 0.15
    int16_samples = (float_samples * 32767.0).astype(np.int16)

    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(int16_samples.tobytes())
    raw_wav = bio.getvalue()

    norm_wav = normalize_speech_audio(raw_wav, target_rms=0.145, max_peak=0.92)
    assert norm_wav.startswith(b"RIFF")

    with wave.open(io.BytesIO(norm_wav), "rb") as r:
        assert r.getnchannels() == 1
        assert r.getsampwidth() == 2
        assert r.getframerate() == sample_rate
        assert r.getnframes() == sample_rate
        norm_frames = r.readframes(sample_rate)

    norm_pcm = np.frombuffer(norm_frames, dtype=np.int16)
    norm_float = norm_pcm.astype(np.float32) / 32768.0
    norm_rms = np.sqrt(np.mean(norm_float**2))
    assert np.isclose(norm_rms, 0.145, atol=0.02)
    assert np.max(np.abs(norm_float)) > np.max(np.abs(float_samples))


def test_normalize_speech_audio_invalid_inputs():
    """Verify that corrupt or non-WAV data returns original input safely without raising."""
    assert normalize_speech_audio(b"") == b""
    assert normalize_speech_audio(b"not a valid wav") == b"not a valid wav"
    assert normalize_speech_audio(b"RIFFshort") == b"RIFFshort"


def test_custom_voice_discovery_piper_and_sherpa(tmp_path, monkeypatch):
    """Verify that user-dropped custom unknown models are properly discovered by the correct engine."""
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)
    # 1. Custom unknown Sherpa voice: custom_model.onnx + custom_model.tokens.txt
    sherpa_onnx = tmp_path / "custom_narrator.onnx"
    sherpa_tokens = tmp_path / "custom_narrator.tokens.txt"
    sherpa_onnx.write_bytes(b"dummy onnx sample_rate")  # carries sherpa VITS metadata
    sherpa_tokens.write_text("a 1\nb 2", encoding="utf-8")

    # 2. Custom unknown Piper voice: alien_voice.onnx + alien_voice.onnx.json
    piper_onnx = tmp_path / "alien_voice.onnx"
    piper_json = tmp_path / "alien_voice.onnx.json"
    piper_onnx.write_bytes(b"dummy onnx")
    piper_json.write_text('{"audio": {"sample_rate": 22050}}', encoding="utf-8")

    sherpa_voices = scan_onnx_dir(tmp_path)
    piper_voices = scan_piper_dir(tmp_path)

    sherpa_available_ids = [v.id for v in sherpa_voices if v.available]
    piper_available_ids = [v.id for v in piper_voices if v.available]

    assert str(sherpa_onnx) in sherpa_available_ids
    assert str(piper_onnx) not in sherpa_available_ids  # Piper model not falsely available in Sherpa

    assert str(piper_onnx) in piper_available_ids
    assert str(sherpa_onnx) not in piper_available_ids  # Sherpa model not falsely available in Piper


def test_scale_pcm_volume_standard_and_passthrough():
    """Verify that scale_pcm_volume attenuates 16-bit PCM WAV audio without clipping."""
    # 1. Passthrough on full volume
    t = np.linspace(0, 1, 16000)
    samples = (np.sin(2 * np.pi * 440 * t) * 20000).astype(np.int16)
    out_io = io.BytesIO()
    with wave.open(out_io, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(samples.tobytes())
    wav_bytes = out_io.getvalue()

    full_vol = scale_pcm_volume(wav_bytes, 1.0)
    assert full_vol == wav_bytes

    # 2. 50% attenuation
    half_vol = scale_pcm_volume(wav_bytes, 0.5)
    with wave.open(io.BytesIO(half_vol), "rb") as r:
        half_samples = np.frombuffer(r.readframes(r.getnframes()), dtype=np.int16)
    assert np.max(np.abs(half_samples)) < np.max(np.abs(samples))
    assert np.isclose(np.max(np.abs(half_samples)), 10000, atol=200)

    # 3. 0% volume (silence)
    zero_vol = scale_pcm_volume(wav_bytes, 0.0)
    with wave.open(io.BytesIO(zero_vol), "rb") as r:
        zero_samples = np.frombuffer(r.readframes(r.getnframes()), dtype=np.int16)
    assert np.all(zero_samples == 0)


def test_scale_pcm_volume_invalid_and_empty():
    """Verify scale_pcm_volume handles corrupt or empty input gracefully."""
    assert scale_pcm_volume(b"", 0.5) == b""
    assert scale_pcm_volume(b"not a valid wav riff header", 0.5) == b"not a valid wav riff header"

