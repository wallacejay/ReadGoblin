"""
Unit tests validating packaging specification and pyproject.toml cleanup (Task 1b).
"""

from __future__ import annotations

import pathlib
import tomllib


def test_pyproject_toml_clean_from_inert_pyinstaller_section() -> None:
    """Validate that pyproject.toml does not contain inoperative [tool.pyinstaller] section."""
    root_dir = pathlib.Path(__file__).resolve().parents[3]
    pyproject_path = root_dir / "pyproject.toml"
    assert pyproject_path.exists(), "pyproject.toml not found"

    with open(pyproject_path, "rb") as f:
        data = tomllib.load(f)

    tools = data.get("tool", {})
    assert "pyinstaller" not in tools, "[tool.pyinstaller] must be removed from pyproject.toml"


def test_readgoblin_spec_includes_all_required_datas() -> None:
    """Validate that ReadGoblin.spec specifies resources, piper_bin, voices, and argos_models."""
    root_dir = pathlib.Path(__file__).resolve().parents[3]
    spec_path = root_dir / "ReadGoblin.spec"
    assert spec_path.exists(), "ReadGoblin.spec must exist in project root"

    spec_content = spec_path.read_text(encoding="utf-8")

    # Essential asset data directories
    assert "('resources', 'resources')" in spec_content
    assert "('src/readgoblin/resources', 'readgoblin/resources')" in spec_content
    assert "('piper_bin', 'piper_bin')" in spec_content
    # Only the recommended starter voices are bundled, never the whole local voices/ folder
    assert "('voices', 'voices')" not in spec_content
    assert "PORTABLE_VOICES = ('en_US-ljspeech-medium',)" in spec_content
    assert "datas.append((_path, 'voices'))" in spec_content
    assert "('argos_models', 'argos_models')" in spec_content
