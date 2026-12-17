"""
Unit tests validating README documentation alignment with the codebase (Task 1a).
"""

from __future__ import annotations

import pathlib
from readgoblin.app.state import AppState


def test_readme_alignment_with_codebase() -> None:
    """Validate that README accurately states 9 AppStates and 8 document reader formats."""
    root_dir = pathlib.Path(__file__).resolve().parents[3]
    readme_path = root_dir / "README.md"
    assert readme_path.exists(), "README.md not found"

    readme_content = readme_path.read_text(encoding="utf-8")

    # Verify exact state count
    assert len(AppState) == 9
    assert "PlaybackStateMachine (9 St.)" in readme_content
    assert "PlaybackStateMachine (11 St.)" not in readme_content

    # Verify 8 document formats listed
    assert "Extensible document reader registry (8 formats:" in readme_content
    assert "zero-trust SHA checksums" not in readme_content
