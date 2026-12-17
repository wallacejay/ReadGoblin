"""
Centralized path resolution utilities for ReadGoblin.

Provides pure functions (no Qt or heavyweight dependencies) to resolve:
- Executable directory and PyInstaller bundle directory.
- Project root directory across source and frozen modes.
- Writable voice model directory with environment variable override.
- Bundled read-only voice model directories.
"""

from __future__ import annotations

import getpass
import os
import re
import sys
import tempfile
from pathlib import Path

ENV_VOICES_DIR = "READGOBLIN_VOICES_DIR"


def is_frozen() -> bool:
    """Return True if running in a PyInstaller or frozen executable bundle."""
    return bool(getattr(sys, "frozen", False))


def exe_dir() -> Path:
    """Return the parent directory of the running executable or script."""
    return Path(sys.executable).resolve().parent


def bundle_dir() -> Path | None:
    """
    Return the read-only bundle directory containing bundled assets.

    In PyInstaller onefile or onefolder, returns sys._MEIPASS if present,
    or <exe_dir>/_internal if that directory exists.
    Returns None when running from source.
    """
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS).resolve()
    internal = exe_dir() / "_internal"
    if is_frozen() and internal.is_dir():
        return internal.resolve()
    return None


def project_root() -> Path:
    """
    Locate the root directory of the ReadGoblin repository or frozen bundle.

    In frozen mode: returns exe_dir().
    In source mode: traverses parent directories looking for pyproject.toml;
    falls back to Path.cwd() if not found.
    """
    if is_frozen():
        return exe_dir()

    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    return Path.cwd()


def voices_dir() -> Path:
    """
    Return the writable directory where downloaded voice models (.onnx) reside.

    Priority:
    1. os.environ[ENV_VOICES_DIR], if set and non-empty.
    2. In frozen mode, <exe_dir>/voices.
    3. In source mode, <project_root>/voices.

    Note: Does not create the directory on disk.
    """
    env_dir = os.environ.get(ENV_VOICES_DIR)
    if env_dir:
        return Path(env_dir).resolve()

    if is_frozen():
        return exe_dir() / "voices"

    return project_root() / "voices"


def bundled_voices_dirs() -> list[Path]:
    """
    Return read-only directories containing bundled voice models.

    In frozen mode: returns [<bundle_dir>/voices] if it exists and is distinct
    from voices_dir().
    In source mode: returns empty list.
    """
    if not is_frozen():
        return []

    b = bundle_dir()
    if b is None:
        return []

    bundled_v = b / "voices"
    try:
        if bundled_v.is_dir() and bundled_v.resolve() != voices_dir().resolve():
            return [bundled_v]
    except OSError:
        if bundled_v.is_dir():
            return [bundled_v]

    return []


def find_resource(relative_subpath: str) -> Path | None:
    """
    Resolve a bundled read-only resource (fonts, theme images, icons).

    Search order:
    1. <bundle_dir>/<relative_subpath> (PyInstaller _MEIPASS or <exe>/_internal).
    2. <exe_dir>/<relative_subpath> (frozen mode only).
    3. <project_root>/<relative_subpath> (source checkout).
    4. <package_dir>/<relative_subpath> (installed package layout).

    Returns None if the resource cannot be found.
    """
    candidates: list[Path] = []
    b = bundle_dir()
    if b is not None:
        candidates.append(b)
    if is_frozen():
        candidates.append(exe_dir())
    candidates.append(project_root())
    candidates.append(Path(__file__).resolve().parents[1])
    for base in candidates:
        p = base / relative_subpath
        if p.exists():
            return p
    return None


def _user_tag() -> str:
    try:
        name = getpass.getuser()
    except Exception:
        name = "user"
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name) or "user"


def private_temp_dir(name: str) -> Path:
    """Return (creating it if needed) a per-user temp subdirectory called ``name``."""
    root = Path(tempfile.gettempdir()) / f"readgoblin-{_user_tag()}"
    target = root / name
    try:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.mkdir(mode=0o700, exist_ok=True)
        if sys.platform != "win32":
            for d in (root, target):
                st = os.lstat(d)
                if d.is_symlink() or st.st_uid != os.getuid():
                    raise PermissionError(f"Unsafe temp directory: {d}")
        return target
    except OSError:
        return Path(tempfile.mkdtemp(prefix=f"readgoblin-{name}-"))
