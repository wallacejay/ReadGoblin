"""
Input size limits shared by the document readers.

They keep a huge or maliciously crafted file (for example a zip bomb inside an EPUB, ODT or
DOCX) from exhausting memory: the file itself is capped, and every archive member is checked
against its declared uncompressed size before it is read.
"""

from __future__ import annotations

import pathlib
import zipfile

from readgoblin.app.errors import DocumentReadError

MAX_DOCUMENT_BYTES = 1024 * 1024 * 1024  # 1 GiB for the file on disk
MAX_ARCHIVE_MEMBER_BYTES = 256 * 1024 * 1024  # 256 MiB for one decompressed archive member


def ensure_document_size(path: str | pathlib.Path) -> None:
    """Raise DocumentReadError when the file on disk is larger than MAX_DOCUMENT_BYTES."""
    try:
        size = pathlib.Path(path).stat().st_size
    except OSError:
        return  # missing or unreadable files are reported by the readers themselves
    if size > MAX_DOCUMENT_BYTES:
        raise DocumentReadError(
            f"File is too large to open ({size / (1024 * 1024):.0f} MB; the limit is "
            f"{MAX_DOCUMENT_BYTES // (1024 * 1024)} MB)."
        )


def read_zip_member(archive: zipfile.ZipFile, name: str, max_bytes: int = MAX_ARCHIVE_MEMBER_BYTES) -> bytes:
    """Read one archive member, refusing it when its declared uncompressed size exceeds ``max_bytes``."""
    info = archive.getinfo(name)
    if info.file_size > max_bytes:
        raise DocumentReadError(
            f"Archive member '{name}' is too large to read ({info.file_size // (1024 * 1024)} MB uncompressed)."
        )
    return archive.read(info)


def ensure_archive_safe(path: str | pathlib.Path, max_member_bytes: int = MAX_ARCHIVE_MEMBER_BYTES) -> None:
    """Refuse a zip-based file (e.g. .docx) whose members declare an excessive uncompressed size."""
    try:
        with zipfile.ZipFile(str(path), "r") as z:
            infos = z.infolist()
    except (zipfile.BadZipFile, OSError):
        return  # corrupt or unreadable archives are reported by the reader that opens them
    total = sum(i.file_size for i in infos)
    if any(i.file_size > max_member_bytes for i in infos) or total > MAX_DOCUMENT_BYTES:
        raise DocumentReadError(
            f"Archive is too large to open safely ({total // (1024 * 1024)} MB uncompressed)."
        )
