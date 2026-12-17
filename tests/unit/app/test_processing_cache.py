"""Disk cache of processing results: get/put, keys, size limit, off switch, clearing, and translation reuse."""
from readgoblin.app.processing_cache import ProcessingCache, make_key


def test_put_and_get_roundtrip(tmp_path):
    cache = ProcessingCache(tmp_path, 1024 * 1024)
    cache.put("k", "Texte traduit — avec accents.")
    assert cache.get("k") == "Texte traduit — avec accents."
    assert cache.get("missing") is None


def test_keys_depend_on_every_part():
    assert make_key("translation", "1", "m", "en", "fr", "Hello") != make_key("translation", "1", "m", "en", "de", "Hello")
    assert make_key("a", "bc") != make_key("ab", "c")  # parts are separated, not concatenated


def test_limit_zero_turns_the_cache_off(tmp_path):
    cache = ProcessingCache(tmp_path, 0)
    cache.put("k", "v")
    assert cache.get("k") is None
    assert cache.usage_bytes() == 0


def test_least_recently_used_entries_are_evicted(tmp_path):
    import os
    import time

    def blob():
        return os.urandom(1000).hex()  # about 1.1 KB once compressed

    cache = ProcessingCache(tmp_path, 3500)
    for key in ("k0", "k1", "k2"):
        cache.put(key, blob())
        time.sleep(0.01)
    assert cache.get("k0") is not None  # k0 is now the most recently used of the three
    time.sleep(0.01)
    cache.put("k3", blob())  # over the limit: the least recently used go first
    assert cache.get("k0") is not None and cache.get("k3") is not None
    assert cache.get("k1") is None


def test_clear_removes_everything(tmp_path):
    cache = ProcessingCache(tmp_path, 1024 * 1024)
    cache.put("k", "v")
    cache.clear()
    assert cache.get("k") is None
    assert cache.usage_bytes() == 0


def test_a_document_translated_twice_reuses_the_cached_pieces():
    from readgoblin.ui.workers import TranslateWorker
    import readgoblin.translation.argos_translator as amod

    calls: list[str] = []

    class CountingFake:
        def __init__(self, *args, **kwargs):
            pass

        def is_available(self):
            return True

        def translate(self, text):
            calls.append(text)
            return text.upper()

    orig = amod.ArgosTranslator
    amod.ArgosTranslator = CountingFake
    try:
        results: list[str] = []
        for _ in range(2):
            w = TranslateWorker("First paragraph.\n\nSecond paragraph.", "en", "fr")
            w.finished_text.connect(results.append)
            w.run()
    finally:
        amod.ArgosTranslator = orig
    assert results[0] == results[1]
    assert len(calls) == 2  # each piece translated once; the second run came from the cache


def test_no_connection_is_left_open(tmp_path, monkeypatch):
    """Every connection is closed after use: on Windows an open connection would block deleting the file."""
    import sqlite3

    opened = []
    real_connect = sqlite3.connect

    class Tracked:
        def __init__(self, *args, **kwargs):
            self._con = real_connect(*args, **kwargs)
            self.closed = False
            opened.append(self)

        def __getattr__(self, name):
            return getattr(self._con, name)

        def close(self):
            self.closed = True
            self._con.close()

    monkeypatch.setattr("readgoblin.app.processing_cache.sqlite3.connect", Tracked)
    cache = ProcessingCache(tmp_path, 1024 * 1024)
    cache.put("k", "v")
    cache.get("k")
    cache.set_limit(512 * 1024)
    cache.clear()
    assert opened and all(con.closed for con in opened)

