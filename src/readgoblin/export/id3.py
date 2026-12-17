"""Minimal ID3v2.3 tag writer (title, album, track number) for the exported MP3 files.

No external dependency: only the three text frames ReadGoblin needs, UTF-16 encoded so any language's
characters are kept. Players use them to show and order the parts of a split export.

This module must stay free of Qt.
"""

from __future__ import annotations

import struct
from pathlib import Path


def _text_frame(frame_id: str, text: str) -> bytes:
    payload = b"\x01" + text.encode("utf-16")  # encoding 1: UTF-16 with BOM
    return frame_id.encode("ascii") + struct.pack(">I", len(payload)) + b"\x00\x00" + payload


def _syncsafe(n: int) -> bytes:
    return bytes(((n >> 21) & 0x7F, (n >> 14) & 0x7F, (n >> 7) & 0x7F, n & 0x7F))


def id3_tag(title: str, album: str, track: int, total: int) -> bytes:
    """An ID3v2.3 tag with TIT2 (title), TALB (album) and TRCK ('n/total')."""
    frames = _text_frame("TIT2", title) + _text_frame("TALB", album) + _text_frame("TRCK", f"{track}/{total}")
    return b"ID3\x03\x00\x00" + _syncsafe(len(frames)) + frames


def prepend_tag(path: Path, tag: bytes) -> None:
    """Write ``tag`` at the start of the MP3 file ``path`` (via a temporary file, then replaced)."""
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tag")
    with open(tmp, "wb") as out, open(path, "rb") as src:
        out.write(tag)
        while block := src.read(1 << 20):
            out.write(block)
    tmp.replace(path)
