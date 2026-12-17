import json
import pathlib
from unittest.mock import patch

import pytest

from readgoblin.speech.sherpa_engine import (
    SherpaEngine,
    generate_tokens_from_json,
    get_or_create_model_tokens,
    sanitize_tokens_file,
)
from readgoblin.speech.piper_engine import get_espeak_data, get_piper_bin
from readgoblin.speech.voices import VOICES_DIR


def test_sanitize_tokens_file_crlf_to_lf(tmp_path: pathlib.Path):
    tokens_file = tmp_path / "test.tokens.txt"
    crlf_content = b"  3\r\n! 4\r\n\" 150\r\na 14\r\n"
    tokens_file.write_bytes(crlf_content)

    sanitized = sanitize_tokens_file(tokens_file)
    assert sanitized == tokens_file
    data = tokens_file.read_bytes()
    assert b"\r" not in data
    assert data == b"  3\n! 4\n\" 150\na 14\n"


def test_sanitize_tokens_file_already_clean(tmp_path: pathlib.Path):
    tokens_file = tmp_path / "clean.tokens.txt"
    lf_content = b"  3\n! 4\n\" 150\na 14\n"
    tokens_file.write_bytes(lf_content)

    sanitized = sanitize_tokens_file(tokens_file)
    assert sanitized == tokens_file
    assert tokens_file.read_bytes() == lf_content


def test_generate_tokens_from_json(tmp_path: pathlib.Path):
    json_file = tmp_path / "model.onnx.json"
    dummy_config = {
        "audio": {"sample_rate": 22050},
        "phoneme_id_map": {
            "_": [0],
            "^": [1],
            "$": [2],
            " ": [3],
            "!": [4],
            "a": [14],
        },
    }
    json_file.write_text(json.dumps(dummy_config), encoding="utf-8")

    out_file = generate_tokens_from_json(json_file, target_stem="model", target_dir=tmp_path)
    assert out_file is not None
    assert out_file.is_file()
    assert out_file.name == "model.tokens.txt"

    lines = out_file.read_text(encoding="utf-8").splitlines()
    assert "_ 0" in lines
    assert "^ 1" in lines
    assert "$ 2" in lines
    assert "  3" in lines  # Space token must be indented by 2 spaces
    assert "! 4" in lines
    assert "a 14" in lines

    # Verify no CRLF in raw bytes
    raw = out_file.read_bytes()
    assert b"\r" not in raw


def test_get_or_create_model_tokens_creates_from_json_when_missing(tmp_path: pathlib.Path):
    onnx_file = tmp_path / "custom-sherpa.onnx"
    onnx_file.write_bytes(b"dummy onnx content")

    json_file = tmp_path / "custom-sherpa.onnx.json"
    dummy_config = {
        "phoneme_id_map": {
            "_": [0],
            " ": [1],
            "e": [2],
        }
    }
    json_file.write_text(json.dumps(dummy_config), encoding="utf-8")

    resolved = get_or_create_model_tokens(onnx_file)
    assert resolved is not None
    assert resolved.is_file()
    assert resolved.name == "custom-sherpa.tokens.txt"
    assert b"\r" not in resolved.read_bytes()


def test_get_or_create_model_tokens_sanitizes_existing_crlf(tmp_path: pathlib.Path):
    onnx_file = tmp_path / "voice.onnx"
    onnx_file.write_bytes(b"dummy")

    tokens_file = tmp_path / "voice.tokens.txt"
    tokens_file.write_bytes(b"  1\r\na 2\r\n")

    resolved = get_or_create_model_tokens(onnx_file)
    assert resolved == tokens_file
    assert b"\r" not in tokens_file.read_bytes()


def test_get_espeak_data_resolves_valid_dir():
    espeak_dir = get_espeak_data()
    if not espeak_dir.is_dir():
        pytest.skip("Integration check: espeak-ng-data directory not bundled in this checkout (e.g. CI)")
    assert isinstance(espeak_dir, pathlib.Path)
    assert espeak_dir.is_dir()


def test_get_espeak_data_resolution_logic(tmp_path, monkeypatch):
    """Verify the resolution priority logic when espeak-ng-data exists in project or cwd."""
    fake_data = tmp_path / "piper_bin" / "espeak-ng-data"
    fake_data.mkdir(parents=True)
    monkeypatch.setattr("readgoblin.speech.piper_engine.PROJECT_ROOT", tmp_path)
    from readgoblin.speech.piper_engine import get_espeak_data as resolve_data
    assert resolve_data() == fake_data


def test_get_piper_bin_resolves_path():
    piper_bin = get_piper_bin()
    assert isinstance(piper_bin, pathlib.Path)


@pytest.mark.needs_voices
def test_all_voices_dir_tokens_are_lf_only():
    """Verify that all checked-in or generated token files in voices/ have pure LF endings."""
    from readgoblin.speech.voices import get_voices_dir

    v_dir = get_voices_dir()
    for tf in v_dir.glob("*.tokens.txt"):
        raw = tf.read_bytes()
        assert b"\r" not in raw, f"File {tf.name} has CRLF line endings!"

    generic = v_dir / "tokens.txt"
    if generic.is_file():
        assert b"\r" not in generic.read_bytes(), "voices/tokens.txt has CRLF line endings!"
