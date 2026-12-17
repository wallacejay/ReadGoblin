"""
Unit tests for portable environment setup, AppData fallback, and bundled voice protection.
"""

from __future__ import annotations

import ctypes
import os
from pathlib import Path

import pytest

from readgoblin.main import _prepare_portable_environment
from readgoblin.speech import voice_catalog


def test_portable_environment_no_voices_dir_does_not_exit(tmp_path, monkeypatch):
    """Frozen portable mode must start cleanly when _internal exists even if voices/ is missing."""
    exe_dir = tmp_path / "portable_app"
    exe_dir.mkdir()
    (exe_dir / "_internal").mkdir()

    # voices/ directory does not exist yet
    assert not (exe_dir / "voices").exists()

    monkeypatch.delenv("READGOBLIN_VOICES_DIR", raising=False)
    _prepare_portable_environment(exe_dir)

    # Startup logic must create voices/ and export it to the environment
    assert (exe_dir / "voices").is_dir()
    assert os.environ.get("READGOBLIN_VOICES_DIR") == str(exe_dir / "voices")


def test_portable_environment_unextracted_zip_calls_exit(tmp_path, monkeypatch):
    """Missing _internal/ indicates user launched directly from unextracted archive; must exit."""
    exe_dir = tmp_path / "empty_dir"
    exe_dir.mkdir()

    if hasattr(ctypes, "windll"):
        monkeypatch.setattr(ctypes.windll.user32, "MessageBoxW", lambda *args: 0)

    with pytest.raises(SystemExit) as exc:
        _prepare_portable_environment(exe_dir)
    assert exc.value.code == 1


def test_portable_environment_readonly_media_fallback_to_appdata(tmp_path, monkeypatch):
    """If exe directory is read-only, voices and data must fall back to AppData directory."""
    exe_dir = tmp_path / "readonly_app"
    exe_dir.mkdir()
    (exe_dir / "_internal").mkdir()

    fake_appdata = tmp_path / "fake_appdata"
    fake_appdata.mkdir()

    monkeypatch.setattr("readgoblin.app.logging_config.get_app_data_dir", lambda: fake_appdata)
    monkeypatch.delenv("READGOBLIN_VOICES_DIR", raising=False)

    orig_touch = Path.touch

    def mock_touch(self, *args, **kwargs):
        if self.name == ".write_test":
            raise PermissionError("Read-only file system")
        return orig_touch(self, *args, **kwargs)

    monkeypatch.setattr(Path, "touch", mock_touch)

    _prepare_portable_environment(exe_dir)

    expected_voices = fake_appdata / "voices"
    assert expected_voices.is_dir()
    assert os.environ.get("READGOBLIN_VOICES_DIR") == str(expected_voices)


def test_uninstall_voice_bundled_voice_not_deleted(tmp_path, monkeypatch):
    """Bundled voices in read-only package must never be deleted by uninstall_voice."""
    bundled_dir = tmp_path / "bundle" / "voices"
    bundled_dir.mkdir(parents=True)
    voice_onnx = bundled_dir / "bundled_voice.onnx"
    voice_json = bundled_dir / "bundled_voice.onnx.json"
    voice_onnx.write_text("model-data", encoding="utf-8")
    voice_json.write_text("{}", encoding="utf-8")

    writable_dir = tmp_path / "writable_voices"
    writable_dir.mkdir()

    monkeypatch.setattr("readgoblin.app.paths.bundled_voices_dirs", lambda: [bundled_dir])
    monkeypatch.setattr("readgoblin.speech.voices.get_voices_dir", lambda: writable_dir)

    # Voice must be reported as installed
    assert voice_catalog.is_voice_installed("bundled_voice") is True

    # Attempting to uninstall must return False and keep files intact
    res = voice_catalog.uninstall_voice("bundled_voice", voices_dir=[writable_dir])
    assert res is False
    assert voice_onnx.is_file()
    assert voice_json.is_file()
