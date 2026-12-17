"""
Unit tests for centralized paths resolution module (readgoblin.app.paths).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from readgoblin.app import paths
from readgoblin.speech.voices import scan_onnx_dir, scan_piper_dir


def test_project_root_source_mode():
    """In development/source mode, project_root contains pyproject.toml."""
    root = paths.project_root()
    assert isinstance(root, Path)
    assert (root / "pyproject.toml").is_file()


def test_voices_dir_source_mode(monkeypatch):
    """In source mode without env override, voices_dir points to <project_root>/voices."""
    monkeypatch.delenv(paths.ENV_VOICES_DIR, raising=False)
    expected = paths.project_root() / "voices"
    assert paths.voices_dir() == expected


def test_voices_dir_env_override(tmp_path, monkeypatch):
    """READGOBLIN_VOICES_DIR environment variable takes precedence over default locations."""
    custom = tmp_path / "custom_voices_dir"
    monkeypatch.setenv(paths.ENV_VOICES_DIR, str(custom))
    assert paths.voices_dir() == custom.resolve()


def test_paths_frozen_mode(tmp_path, monkeypatch):
    """In simulated PyInstaller frozen mode, exe_dir, project_root and voices_dir resolve beside exe."""
    fake_exe = tmp_path / "ReadGoblin.exe"
    fake_exe.touch()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    # Clear any active env override
    monkeypatch.delenv(paths.ENV_VOICES_DIR, raising=False)

    assert paths.is_frozen() is True
    assert paths.exe_dir() == tmp_path.resolve()
    assert paths.project_root() == tmp_path.resolve()
    assert paths.voices_dir() == (tmp_path / "voices").resolve()


def test_bundled_voices_dirs_source_vs_frozen(tmp_path, monkeypatch):
    """bundled_voices_dirs is empty in source mode, and discovers <bundle_dir>/voices when frozen."""
    # Source mode
    monkeypatch.delenv(paths.ENV_VOICES_DIR, raising=False)
    assert paths.bundled_voices_dirs() == []

    # Frozen mode with _internal/voices
    fake_exe = tmp_path / "ReadGoblin.exe"
    fake_exe.touch()
    internal_voices = tmp_path / "_internal" / "voices"
    internal_voices.mkdir(parents=True)

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))

    bundled = paths.bundled_voices_dirs()
    assert len(bundled) == 1
    assert bundled[0].resolve() == internal_voices.resolve()


def test_scan_piper_dir_combines_writable_and_bundled_without_duplicates(tmp_path, monkeypatch):
    """scan_piper_dir(None) discovers models in both writable and bundled folders without duplication."""
    fake_exe = tmp_path / "ReadGoblin.exe"
    fake_exe.touch()

    writable_dir = tmp_path / "writable_voices"
    writable_dir.mkdir(parents=True)

    internal_dir = tmp_path / "_internal" / "voices"
    internal_dir.mkdir(parents=True)

    # Model 1 in writable
    (writable_dir / "en_US-voice1.onnx").write_bytes(b"dummy onnx")
    (writable_dir / "en_US-voice1.onnx.json").write_text("{}", encoding="utf-8")

    # Model 2 in bundled
    (internal_dir / "es_ES-voice2.onnx").write_bytes(b"dummy onnx")
    (internal_dir / "es_ES-voice2.onnx.json").write_text("{}", encoding="utf-8")

    # Duplicate of Model 1 in bundled (must be deduplicated)
    (internal_dir / "en_US-voice1.onnx").write_bytes(b"dummy duplicate onnx")
    (internal_dir / "en_US-voice1.onnx.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.setenv(paths.ENV_VOICES_DIR, str(writable_dir))

    voices = scan_piper_dir()
    names = [v.name for v in voices]

    assert "en US voice1" in names
    assert "es ES voice2" in names
    assert names.count("en US voice1") == 1
    assert len(voices) == 2


def test_scan_onnx_dir_combines_writable_and_bundled_without_duplicates(tmp_path, monkeypatch):
    """scan_onnx_dir(None) discovers Sherpa models in both writable and bundled folders without duplication."""
    fake_exe = tmp_path / "ReadGoblin.exe"
    fake_exe.touch()

    writable_dir = tmp_path / "writable_voices"
    writable_dir.mkdir(parents=True)

    internal_dir = tmp_path / "_internal" / "voices"
    internal_dir.mkdir(parents=True)

    # Sherpa model 1 in writable
    (writable_dir / "sherpa-model1.onnx").write_bytes(b"dummy onnx sample_rate")
    (writable_dir / "sherpa-model1.tokens.txt").write_text("a 1\n", encoding="utf-8")

    # Sherpa model 2 in bundled
    (internal_dir / "sherpa-model2.onnx").write_bytes(b"dummy onnx sample_rate")
    (internal_dir / "sherpa-model2.tokens.txt").write_text("b 2\n", encoding="utf-8")

    # Duplicate in bundled
    (internal_dir / "sherpa-model1.onnx").write_bytes(b"dummy duplicate onnx sample_rate")
    (internal_dir / "sherpa-model1.tokens.txt").write_text("a 1\n", encoding="utf-8")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.setenv(paths.ENV_VOICES_DIR, str(writable_dir))

    voices = scan_onnx_dir()
    names = [v.name for v in voices]

    assert "sherpa model1" in names
    assert "sherpa model2" in names
    assert names.count("sherpa model1") == 1
    assert len(voices) == 2


def test_private_temp_dir_is_created_per_user(tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(tmp_path))
    d = paths.private_temp_dir("tts")
    assert d.is_dir() and d.parent.name.startswith("readgoblin-")
    assert paths.private_temp_dir("tts") == d  # idempotent


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_private_temp_dir_is_owner_only_and_refuses_symlink(tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(tmp_path))
    d = paths.private_temp_dir("tts")
    assert (os.stat(d).st_mode & 0o077) == 0
    # An attacker-planted symlink in place of the directory must not be used.
    root = d.parent
    d.rmdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    d.symlink_to(elsewhere)
    safe = paths.private_temp_dir("tts")
    assert safe != d and not safe.is_symlink()
