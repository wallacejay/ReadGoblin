"""
Regression tests for BUG-062: Piper models routed to sherpa-onnx crash the process.

sherpa-onnx calls a native exit(-1) when a VITS model lacks 'sample_rate' in its
metadata. These tests ensure such models are never classified as Sherpa, are
rejected by SherpaEngine.load() before sherpa-onnx is touched, and that
generated tokens files never land next to the model.
"""

import json
import pathlib
import sys
import types

import pytest

from readgoblin.app.errors import TtsError
from readgoblin.speech import voices as voices_mod
from readgoblin.speech.sherpa_engine import SherpaEngine, get_or_create_model_tokens
from readgoblin.speech.voices import has_sherpa_metadata, scan_onnx_dir, scan_piper_dir

SHERPA_TAIL = b"\x00metadata\x00sample_rate\x0022050"


def test_has_sherpa_metadata_true_when_key_in_tail(tmp_path: pathlib.Path):
    model = tmp_path / "native.onnx"
    model.write_bytes(b"\x00" * (1024 * 1024) + SHERPA_TAIL)
    assert has_sherpa_metadata(model) is True


def test_has_sherpa_metadata_false_for_piper_model(tmp_path: pathlib.Path):
    model = tmp_path / "es_ES-davefx-medium.onnx"
    model.write_bytes(b"\x00" * (1024 * 1024))
    assert has_sherpa_metadata(model) is False


def test_has_sherpa_metadata_false_for_missing_file(tmp_path: pathlib.Path):
    assert has_sherpa_metadata(tmp_path / "missing.onnx") is False


def test_has_sherpa_metadata_cache_invalidates_on_file_change(tmp_path: pathlib.Path):
    model = tmp_path / "voice.onnx"
    model.write_bytes(b"plain piper weights")
    assert has_sherpa_metadata(model) is False
    model.write_bytes(b"converted weights" + SHERPA_TAIL)  # size changes -> new cache key
    assert has_sherpa_metadata(model) is True


def test_scan_onnx_dir_ignores_piper_model_with_stray_tokens(tmp_path: pathlib.Path, monkeypatch):
    """A Piper model with a sibling .tokens.txt must stay in Piper, not Sherpa."""
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)
    model = tmp_path / "es_ES-davefx-medium.onnx"
    model.write_bytes(b"piper weights without vits metadata")
    (tmp_path / "es_ES-davefx-medium.onnx.json").write_text('{"audio": {"sample_rate": 22050}}', encoding="utf-8")
    (tmp_path / "es_ES-davefx-medium.tokens.txt").write_text("_ 0\n", encoding="utf-8")

    assert str(model) not in [v.id for v in scan_onnx_dir(tmp_path)]
    piper_ids = [v.id for v in scan_piper_dir(tmp_path) if v.available]
    assert str(model) in piper_ids


def test_scan_onnx_dir_lists_named_sherpa_model_only_with_metadata(tmp_path: pathlib.Path):
    """'sherpa' in the file name alone is no longer enough to be classified as Sherpa."""
    (tmp_path / "es_ES-sherpa-fake-medium.onnx").write_bytes(b"no metadata")
    (tmp_path / "es_ES-sherpa-real-medium.onnx").write_bytes(b"weights" + SHERPA_TAIL)
    names = [pathlib.Path(v.id).name for v in scan_onnx_dir(tmp_path)]
    assert names == ["es_ES-sherpa-real-medium.onnx"]


def test_sherpa_load_rejects_model_without_metadata_before_native_init(tmp_path: pathlib.Path, monkeypatch):
    """load() must raise TtsError without ever constructing sherpa_onnx.OfflineTts."""

    def _boom(*_a, **_k):
        raise AssertionError("sherpa_onnx must not be initialized for metadata-less models")

    stub = types.SimpleNamespace(
        OfflineTtsVitsModelConfig=_boom,
        OfflineTtsModelConfig=_boom,
        OfflineTtsConfig=_boom,
        OfflineTts=_boom,
    )
    monkeypatch.setitem(sys.modules, "sherpa_onnx", stub)

    model = tmp_path / "es_ES-davefx-medium.onnx"
    model.write_bytes(b"piper weights without vits metadata")

    engine = SherpaEngine()
    with pytest.raises(TtsError, match="metadata"):
        engine.load(model)
    assert engine._tts is None


def test_generated_tokens_are_not_written_next_to_model(tmp_path: pathlib.Path):
    """Tokens generated from .onnx.json go to the temp cache, never into the voices folder."""
    model = tmp_path / "gen-voice.onnx"
    model.write_bytes(b"weights" + SHERPA_TAIL)
    (tmp_path / "gen-voice.onnx.json").write_text(
        json.dumps({"phoneme_id_map": {"_": [0], " ": [1], "a": [2]}}), encoding="utf-8"
    )

    resolved = get_or_create_model_tokens(model)

    assert resolved is not None and resolved.is_file()
    assert resolved.parent.resolve() != tmp_path.resolve()
    assert not (tmp_path / "gen-voice.tokens.txt").exists()


@pytest.fixture(autouse=True)
def _clear_metadata_cache():
    voices_mod._SHERPA_META_CACHE.clear()
    yield
    voices_mod._SHERPA_META_CACHE.clear()
