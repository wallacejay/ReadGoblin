"""
Unit tests for AudioCache and Piper synthesis caching (Phase 2).
"""

from __future__ import annotations

import concurrent.futures
import os
import pathlib
import time
from unittest.mock import MagicMock

from readgoblin.speech.audio_cache import AudioCache
from readgoblin.speech.base import Voice
from readgoblin.speech.piper_service import PiperProcessManager


def test_audio_cache_basic_put_get() -> None:
    cache = AudioCache(max_bytes=10_000)
    assert cache.get("missing_key") is None
    assert cache.stats()["misses"] == 1

    sample_audio = b"RIFF....WAVEfmt ...."
    cache.put("key_1", sample_audio)

    retrieved = cache.get("key_1")
    assert retrieved == sample_audio
    assert cache.stats()["hits"] == 1
    assert cache.item_count == 1
    assert cache.total_bytes == len(sample_audio)


def test_audio_cache_key_generation(tmp_path: pathlib.Path) -> None:
    model_file = tmp_path / "model.onnx"
    model_file.write_bytes(b"dummy onnx content")

    key1 = AudioCache.make_key("  Hello world  ", model_file, speed=1.0)
    key2 = AudioCache.make_key("Hello world", model_file, speed=1.0)
    assert key1 == key2, "Leading/trailing whitespace should be stripped"

    key_diff_speed = AudioCache.make_key("Hello world", model_file, speed=1.25)
    assert key1 != key_diff_speed, "Different speed must produce distinct cache key"

    key_speed_rounded = AudioCache.make_key("Hello world", model_file, speed=1.254)
    assert key_diff_speed == key_speed_rounded, "Speed should be rounded to 2 decimals"


def test_audio_cache_mtime_invalidation(tmp_path: pathlib.Path) -> None:
    model_file = tmp_path / "model.onnx"
    model_file.write_bytes(b"model 1")

    key_orig = AudioCache.make_key("Text", model_file, speed=1.0)

    # Modify mtime
    new_mtime = time.time() + 100.0
    os.utime(model_file, (new_mtime, new_mtime))

    key_updated = AudioCache.make_key("Text", model_file, speed=1.0)
    assert key_orig != key_updated, "Modified file mtime must invalidate cache key"


def test_audio_cache_lru_eviction() -> None:
    # 300 bytes capacity limit
    cache = AudioCache(max_bytes=300)

    data1 = b"A" * 100
    data2 = b"B" * 100
    data3 = b"C" * 100

    cache.put("k1", data1)
    cache.put("k2", data2)
    cache.put("k3", data3)
    assert cache.item_count == 3
    assert cache.total_bytes == 300

    # Access k1 to make k2 the oldest (least recently used)
    assert cache.get("k1") == data1

    # Insert k4 (100 bytes) -> should evict k2
    data4 = b"D" * 100
    cache.put("k4", data4)

    assert cache.get("k2") is None, "k2 should have been evicted as LRU"
    assert cache.get("k1") == data1, "k1 was recently accessed, should remain"
    assert cache.get("k3") == data3
    assert cache.get("k4") == data4
    assert cache.total_bytes == 300


def test_audio_cache_oversized_item_rejected() -> None:
    cache = AudioCache(max_bytes=200)
    oversized = b"X" * 300
    cache.put("oversized", oversized)
    assert cache.item_count == 0
    assert cache.total_bytes == 0
    assert cache.get("oversized") is None


def test_audio_cache_clear() -> None:
    cache = AudioCache(max_bytes=1000)
    cache.put("k1", b"12345")
    cache.put("k2", b"67890")
    assert cache.item_count == 2
    assert cache.total_bytes == 10

    cache.clear()
    assert cache.item_count == 0
    assert cache.total_bytes == 0
    assert cache.get("k1") is None


def test_audio_cache_concurrent_access() -> None:
    cache = AudioCache(max_bytes=5000)

    def worker(worker_id: int) -> None:
        for i in range(50):
            k = f"key_{worker_id}_{i % 5}"
            payload = f"audio_{worker_id}_{i}".encode() * 5
            cache.put(k, payload)
            _ = cache.get(k)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futures = [ex.submit(worker, w) for w in range(8)]
        concurrent.futures.wait(futures)

    assert cache.total_bytes <= cache.max_bytes
    stats = cache.stats()
    assert stats["hits"] > 0
    assert stats["item_count"] > 0


def test_piper_process_manager_cache_integration(tmp_path: pathlib.Path) -> None:
    mgr = PiperProcessManager(max_cache_bytes=50_000)
    mgr._check = lambda: None
    model_path = str(tmp_path / "voice.onnx")
    pathlib.Path(model_path).write_bytes(b"dummy")
    voice = Voice(id=model_path, name="Test Voice", language="es", engine="piper")

    synth_mock = MagicMock(return_value=b"RIFF_FAKE_WAV_BYTES_DATA")
    mgr._synthesize_streaming = synth_mock
    mgr._persistent_enabled = True

    # 1. First call: cache miss, invokes synthesis
    wav1 = mgr.synthesize_wav("Hola mundo", voice, speed=1.0)
    assert wav1 == b"RIFF_FAKE_WAV_BYTES_DATA"
    assert synth_mock.call_count == 1
    assert mgr.get_cache_stats()["misses"] == 1
    assert mgr.get_cache_stats()["hits"] == 0

    # 2. Second call with same text, voice, speed: cache hit, no synthesis invocation
    wav2 = mgr.synthesize_wav("Hola mundo", voice, speed=1.0)
    assert wav2 == b"RIFF_FAKE_WAV_BYTES_DATA"
    assert synth_mock.call_count == 1, "Synthesis should not be called again on cache hit"
    assert mgr.get_cache_stats()["hits"] == 1

    # 3. Third call with different speed: cache miss, triggers synthesis
    wav3 = mgr.synthesize_wav("Hola mundo", voice, speed=1.5)
    assert wav3 == b"RIFF_FAKE_WAV_BYTES_DATA"
    assert synth_mock.call_count == 2
    assert mgr.get_cache_stats()["hits"] == 1
    assert mgr.get_cache_stats()["misses"] == 2

    # 4. Fourth call with use_cache=False: bypasses cache
    wav4 = mgr.synthesize_wav("Hola mundo", voice, speed=1.0, use_cache=False)
    assert wav4 == b"RIFF_FAKE_WAV_BYTES_DATA"
    assert synth_mock.call_count == 3


def test_piper_process_manager_clear_cache(tmp_path: pathlib.Path) -> None:
    mgr = PiperProcessManager(max_cache_bytes=50_000)
    mgr._check = lambda: None
    model_path = str(tmp_path / "voice.onnx")
    pathlib.Path(model_path).write_bytes(b"dummy")
    voice = Voice(id=model_path, name="Test Voice", language="es", engine="piper")

    mgr._synthesize_streaming = MagicMock(return_value=b"WAV")
    mgr._persistent_enabled = True

    mgr.synthesize_wav("Sentence", voice, speed=1.0)
    assert mgr.cache.item_count == 1

    mgr.clear_cache()
    assert mgr.cache.item_count == 0
    assert mgr.cache.total_bytes == 0


def test_export_audio_worker_disables_cache(tmp_path: pathlib.Path) -> None:
    import struct

    from readgoblin.ui.workers import ExportAudioWorker

    header = (
        b"RIFF"
        + struct.pack("<I", 44)
        + b"WAVEfmt "
        + struct.pack("<I", 16)
        + struct.pack("<HHIIHH", 1, 1, 22050, 44100, 2, 16)
        + b"data"
        + struct.pack("<I", 8)
        + b"\x00" * 8
    )
    mock_engine = MagicMock()
    mock_engine.synthesize_wav = MagicMock(return_value=header)

    out_file = tmp_path / "out.wav"
    worker = ExportAudioWorker(
        engine_factory=lambda: mock_engine,
        voice=Voice(id="voice.onnx", name="Test", language="es", engine="piper"),
        chunks=["Export audio test chunk without caching."],
        output_path=out_file,
    )
    worker.run()

    assert mock_engine.synthesize_wav.called
    call_kwargs = mock_engine.synthesize_wav.call_args.kwargs
    assert call_kwargs.get("use_cache") is False, "ExportAudioWorker must pass use_cache=False to prevent cache pollution"

