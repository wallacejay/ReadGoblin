"""
In-memory Least-Recently-Used (LRU) audio cache for synthesized speech.

Purpose:
    Stores rendered WAV audio byte arrays in RAM across worker and phrase lifecycles,
    enabling near-instant (<1ms) audio replay on previous phrase navigation (PREV),
    seeking, or repeated sentences, eliminating redundant neural inference overhead.

Usage:
    cache = AudioCache(max_bytes=50 * 1024 * 1024)
    key = cache.make_key(text, model_path, speed=1.0)
    cached_wav = cache.get(key)
    if cached_wav is None:
        cached_wav = synthesize(text)
        cache.put(key, cached_wav)
"""

from __future__ import annotations

import collections
import hashlib
import os
import pathlib
import threading
from typing import Any


class AudioCache:
    """
    Thread-safe, memory-bounded LRU cache for raw WAV audio bytes.

    Purpose:
        Holds audio synthesis results in memory bounded by a total byte ceiling.
        Automatically evicts the oldest (least recently accessed) audio buffers
        when total retained memory exceeds max_bytes.
    """

    DEFAULT_MAX_BYTES: int = 50 * 1024 * 1024  # 50 MB (~190 sentences of 16-bit mono 22.05 kHz audio)

    def __init__(self, max_bytes: int = DEFAULT_MAX_BYTES) -> None:
        """
        Initialize the audio cache with a maximum memory threshold.

        Args:
            max_bytes: Maximum memory limit in bytes before evicting LRU entries (minimum 1 MB).
        """
        self._max_bytes: int = max(64, int(max_bytes))
        self._cache: collections.OrderedDict[str, bytes] = collections.OrderedDict()
        self._current_bytes: int = 0
        self._lock = threading.Lock()
        self._hits: int = 0
        self._misses: int = 0

    @staticmethod
    def make_key(
        text: str,
        model_path: str | pathlib.Path,
        speed: float = 1.0,
        speaker_id: int | None = None,
    ) -> str:
        """
        Build a deterministic hash key for audio synthesis caching.

        Purpose:
            Ensures identical text, model identity, file modification time,
            and playback speed map to the same cache entry while excluding
            playback volume (which is applied post-synthesis on playback).

        Args:
            text: Sanitized text content.
            model_path: Path to the TTS voice model (.onnx).
            speed: Speech playback speed factor.
            speaker_id: Optional speaker ID for multi-speaker models.

        Returns:
            Deterministic string key.
        """
        norm_model = str(pathlib.Path(model_path).resolve()) if model_path else ""
        mtime = 0.0
        json_mtime = 0.0
        if norm_model and os.path.exists(norm_model):
            try:
                mtime = os.path.getmtime(norm_model)
                p = pathlib.Path(norm_model)
                json_path = p.with_suffix(".onnx.json") if p.suffix == ".onnx" else p.parent / f"{p.name}.json"
                if json_path.is_file():
                    json_mtime = os.path.getmtime(json_path)
            except OSError:
                pass

        norm_text = text.strip()
        text_hash = hashlib.sha256(norm_text.encode("utf-8")).hexdigest()
        rounded_speed = f"{speed:.2f}"
        spk = str(speaker_id) if speaker_id is not None else "0"
        return f"{text_hash}:{norm_model}:{mtime}:{json_mtime}:{rounded_speed}:{spk}"

    def get(self, key: str) -> bytes | None:
        """
        Retrieve audio bytes from cache if present, updating LRU recency.

        Args:
            key: Cache key generated via make_key().

        Returns:
            Cached WAV bytes if found, or None on cache miss.
        """
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                self._hits += 1
                return self._cache[key]
            self._misses += 1
            return None

    def put(self, key: str, data: bytes) -> None:
        """
        Store audio bytes in the cache, evicting oldest entries if memory limit is exceeded.

        Args:
            key: Deterministic cache key.
            data: WAV audio bytes to store.
        """
        if not data:
            return
        data_len = len(data)
        if data_len > self._max_bytes:
            # If a single audio buffer exceeds entire cache limit, do not store it
            return

        with self._lock:
            if key in self._cache:
                old_data = self._cache.pop(key)
                self._current_bytes -= len(old_data)

            self._cache[key] = data
            self._current_bytes += data_len
            self._cache.move_to_end(key)

            while self._current_bytes > self._max_bytes and self._cache:
                _, evicted = self._cache.popitem(last=False)
                self._current_bytes -= len(evicted)

    def clear(self) -> None:
        """
        Purge all cached audio entries and reset byte counter.
        """
        with self._lock:
            self._cache.clear()
            self._current_bytes = 0

    def stats(self) -> dict[str, Any]:
        """
        Return cache diagnostic statistics.

        Returns:
            Dictionary containing hits, misses, total_bytes, max_bytes, and item_count.
        """
        with self._lock:
            return {
                "hits": self._hits,
                "misses": self._misses,
                "total_bytes": self._current_bytes,
                "max_bytes": self._max_bytes,
                "item_count": len(self._cache),
            }

    @property
    def total_bytes(self) -> int:
        """Current total bytes stored in cache."""
        with self._lock:
            return self._current_bytes

    @property
    def max_bytes(self) -> int:
        """Configured maximum capacity in bytes."""
        return self._max_bytes

    @property
    def item_count(self) -> int:
        """Number of distinct audio items cached."""
        with self._lock:
            return len(self._cache)
