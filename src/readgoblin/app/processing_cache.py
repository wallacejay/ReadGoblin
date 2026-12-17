"""Disk cache for slow processing results (today: translations), bounded in size.

Purpose:
    Translating a long document takes minutes to hours. The result of each translated piece is kept on
    disk, so translating the same document again, or resuming an interrupted translation, is fast.

Data:
    One SQLite file (``cache.sqlite``) in the app's data folder; values are zlib-compressed text.
    Keys are SHA-256 digests of everything the result depends on (``make_key``), so a different model,
    language pair or code version never reuses an entry. When the cache grows past its limit, the
    least recently used entries are removed. A limit of 0 turns the cache off.

Privacy:
    The cache holds text of the documents the user processed. It stays on this computer, and the user
    can turn it off or clear it in Settings > Storage.

This module must stay free of Qt (the limit setting is read through ``cache_limit_bytes``).
"""

from __future__ import annotations

import contextlib
import hashlib
import sqlite3
import threading
import time
import zlib
from collections.abc import Iterator
from pathlib import Path

DEFAULT_LIMIT_MB = 250
MAX_LIMIT_MB = 500
SETTINGS_KEY = "storage/cache_limit_mb"
_FILE_NAME = "cache.sqlite"
_EVICT_TO = 0.9  # after an eviction the cache is at most 90% of its limit


def make_key(*parts: str) -> str:
    """Digest of the parts (kind, versions, languages, text, ...)."""
    h = hashlib.sha256()
    for part in parts:
        h.update(part.encode("utf-8"))
        h.update(b"\x1f")
    return h.hexdigest()


class ProcessingCache:
    """Thread-safe, size-bounded key/value store for text results."""

    def __init__(self, folder: Path, limit_bytes: int) -> None:
        self.path = Path(folder) / _FILE_NAME
        self.limit_bytes = max(0, int(limit_bytes))
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self.limit_bytes > 0

    @contextlib.contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """A connection that commits on success and is always closed (Windows cannot delete an open file)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(self.path), timeout=5)
        try:
            con.execute(
                "CREATE TABLE IF NOT EXISTS entries (key TEXT PRIMARY KEY, value BLOB NOT NULL, "
                "size INTEGER NOT NULL, last_used REAL NOT NULL)"
            )
            yield con
            con.commit()
        finally:
            con.close()

    def get(self, key: str) -> str | None:
        """The cached text for ``key``, or None (also when the cache is off or unreadable)."""
        if not self.enabled or not self.path.exists():
            return None
        try:
            with self._lock, self._connect() as con:
                row = con.execute("SELECT value FROM entries WHERE key = ?", (key,)).fetchone()
                if row is None:
                    return None
                con.execute("UPDATE entries SET last_used = ? WHERE key = ?", (time.time(), key))
                return zlib.decompress(row[0]).decode("utf-8")
        except (sqlite3.Error, zlib.error, UnicodeDecodeError, OSError):
            return None

    def put(self, key: str, text: str) -> None:
        """Store ``text`` under ``key`` and keep the cache within its limit (no-op when off)."""
        if not self.enabled:
            return
        blob = zlib.compress(text.encode("utf-8"))
        if len(blob) > self.limit_bytes:
            return
        try:
            with self._lock, self._connect() as con:
                con.execute(
                    "INSERT OR REPLACE INTO entries (key, value, size, last_used) VALUES (?, ?, ?, ?)",
                    (key, blob, len(blob), time.time()),
                )
                self._evict(con)
        except (sqlite3.Error, OSError):
            return

    def _evict(self, con: sqlite3.Connection) -> None:
        total = con.execute("SELECT COALESCE(SUM(size), 0) FROM entries").fetchone()[0]
        if total <= self.limit_bytes:
            return
        target = int(self.limit_bytes * _EVICT_TO)
        for key, size in con.execute("SELECT key, size FROM entries ORDER BY last_used ASC").fetchall():
            if total <= target:
                break
            con.execute("DELETE FROM entries WHERE key = ?", (key,))
            total -= size

    def set_limit(self, limit_bytes: int) -> None:
        """Change the limit; shrinking it evicts at once, 0 turns the cache off (its entries are kept)."""
        self.limit_bytes = max(0, int(limit_bytes))
        if self.enabled and self.path.exists():
            try:
                with self._lock, self._connect() as con:
                    self._evict(con)
            except (sqlite3.Error, OSError):
                pass

    def usage_bytes(self) -> int:
        """Disk space used by the cache file (0 when there is none)."""
        try:
            return self.path.stat().st_size if self.path.exists() else 0
        except OSError:
            return 0

    def clear(self) -> None:
        """Remove every entry and, when possible, the cache file itself."""
        with self._lock:
            if self.path.exists():
                try:
                    with self._connect() as con:
                        con.execute("DELETE FROM entries")
                    con = sqlite3.connect(str(self.path), timeout=5)
                    try:
                        con.execute("VACUUM")  # give the space back even if the file cannot be deleted
                    finally:
                        con.close()
                except (sqlite3.Error, OSError):
                    pass
            try:
                self.path.unlink(missing_ok=True)
            except OSError:
                pass


def cache_folder() -> Path:
    """Where the cache lives: next to the portable app's data in a frozen build, else the user's data dir."""
    from readgoblin.app.paths import exe_dir, is_frozen

    if is_frozen():
        return exe_dir() / "data" / "cache"
    from readgoblin.app.logging_config import get_app_data_dir

    return get_app_data_dir() / "cache"


def cache_limit_bytes() -> int:
    """The limit chosen in Settings (default 250 MB, clamped to 0..500 MB)."""
    try:
        from readgoblin.app.settings import app_settings

        mb = int(app_settings().value(SETTINGS_KEY, DEFAULT_LIMIT_MB))
    except Exception:
        mb = DEFAULT_LIMIT_MB
    return max(0, min(MAX_LIMIT_MB, mb)) * 1024 * 1024


_shared: ProcessingCache | None = None
_shared_lock = threading.Lock()


def shared_cache() -> ProcessingCache:
    """The app-wide cache, created on first use with the current limit."""
    global _shared
    with _shared_lock:
        if _shared is None:
            _shared = ProcessingCache(cache_folder(), cache_limit_bytes())
        return _shared
