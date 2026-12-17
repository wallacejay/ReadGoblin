"""
Unit test asserting that production code in src/ contains no test pollution:
- No inspection of 'MagicMock' class name.
- No inspection of 'PYTEST_CURRENT_TEST' or test runner environment variables.
- No '__dict__.get' workarounds for monkeypatched worker methods.
- No '_force_check_first_run_in_test' hacks.
"""

from __future__ import annotations

import pathlib
import pytest


def test_production_code_has_no_test_pollution_heuristics():
    """Scan all .py files in src/ to ensure no test-pollution heuristics exist."""
    src_dir = pathlib.Path(__file__).resolve().parents[3] / "src" / "readgoblin"
    assert any(src_dir.rglob("*.py")), f"No python source files found in {src_dir}"
    violations = []

    prohibited_snippets = [
        ('type(pkg.download).__name__ == "MagicMock"', "MagicMock class name inspection"),
        ('os.environ.get("PYTEST_CURRENT_TEST")', "PYTEST_CURRENT_TEST environment check"),
        ('__dict__.get("_stop_worker")', "__dict__ reflection for _stop_worker"),
        ('__dict__.get("_launch_worker")', "__dict__ reflection for _launch_worker"),
        ('_force_check_first_run_in_test', "test-specific override flag in production"),
    ]

    for py_file in src_dir.rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        rel_path = py_file.as_posix()
        for snippet, desc in prohibited_snippets:
            if snippet in content:
                violations.append(f"{rel_path}: {desc}")

    assert not violations, f"Found test-pollution heuristics in production code:\n" + "\n".join(violations)
