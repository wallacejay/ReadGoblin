"""Plan how a long export is split into several MP3 files (by chapters or by duration).

Purpose:
    Exporting a book to one 15-hour file is impractical. This module estimates the duration of the
    document and decides where each file starts and ends. Cuts always fall between paragraphs (chunks),
    never inside a sentence.

Data:
    Durations are estimates from the word count: ``WORDS_PER_MINUTE`` at speed 1.0, taken from a real
    export with one voice; other voices read somewhat faster or slower. Sizes follow the exporter's 64 kbps mono MP3.

This module must stay free of Qt.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

WORDS_PER_MINUTE = 130  # narration rate at speed 1.0, measured on one Piper export (other voices vary)
MP3_BYTES_PER_SECOND = 8000  # 64 kbps mono, the exporter's encoding
MIN_CHAPTER_MINUTES = 5.0  # shorter chapters are merged with the next one
MAX_CHAPTER_MINUTES = 60.0  # longer chapters are split into equal parts
FALLBACK_MINUTES = 15  # by-chapter export of a document without chapters splits every 15 minutes


@dataclass(frozen=True)
class Part:
    """Chunks ``start`` (inclusive) to ``end`` (exclusive) go to one file titled ``title``."""

    start: int
    end: int
    title: str


def chunk_seconds(chunks: list[str], speed: float = 1.0) -> list[float]:
    """Estimated narration time of each chunk (silenced chunks have no words and take no time)."""
    rate = WORDS_PER_MINUTE * max(speed, 0.1) / 60.0
    return [len(c.split()) / rate for c in chunks]


def estimate_seconds(chunks: list[str], speed: float = 1.0) -> float:
    """Estimated narration time of the whole document."""
    return sum(chunk_seconds(chunks, speed))


def estimate_bytes(seconds: float) -> int:
    """Estimated MP3 size for ``seconds`` of audio."""
    return int(seconds * MP3_BYTES_PER_SECOND)


def format_duration(seconds: float) -> str:
    """'≈ 45 min', '≈ 2 h 10 min' (at least 1 min)."""
    minutes = max(1, round(seconds / 60))
    hours, minutes = divmod(minutes, 60)
    return f"≈ {hours} h {minutes} min" if hours else f"≈ {minutes} min"


def single_file(chunks: list[str], title: str) -> list[Part]:
    """The whole document in one file."""
    return [Part(0, len(chunks), title)] if chunks else []


def by_duration(chunks: list[str], minutes: float, speed: float = 1.0, title: str = "Part") -> list[Part]:
    """Files of about ``minutes`` each: a file closes at the paragraph end nearest to the target, so it can run
    a little shorter or longer (by less than one paragraph)."""
    if not chunks:
        return []
    target = max(1.0, minutes) * 60.0
    times = chunk_seconds(chunks, speed)
    bounds: list[tuple[int, int]] = []
    start, acc = 0, 0.0
    for i, t in enumerate(times):
        before = acc
        acc += t
        if acc < target:
            continue
        if i > start and target - before < acc - target:
            # Closing before this paragraph lands nearer the target than closing after it.
            bounds.append((start, i))
            start, acc = i, t
            if acc < target:
                continue
        if i + 1 < len(chunks):
            bounds.append((start, i + 1))
            start, acc = i + 1, 0.0
    bounds.append((start, len(chunks)))
    # A last file much shorter than the others is merged into the previous one.
    if len(bounds) > 1 and sum(times[bounds[-1][0] : bounds[-1][1]]) < target * 0.25:
        last = bounds.pop()
        bounds[-1] = (bounds[-1][0], last[1])
    return [Part(a, b, f"{title} {n}") for n, (a, b) in enumerate(bounds, 1)]


def by_chapters(
    chunks: list[str],
    sections: list[tuple[int, str]],
    speed: float = 1.0,
    title: str = "Part",
    min_minutes: float = MIN_CHAPTER_MINUTES,
    max_minutes: float = MAX_CHAPTER_MINUTES,
) -> list[Part]:
    """One file per chapter: short chapters merged with the next, long ones split; no chapters -> by duration."""
    if not chunks:
        return []
    starts = sorted({i for i, _ in sections if 0 < i < len(chunks)})
    names = {i: t.strip() for i, t in sections}
    if not starts and not any(i == 0 for i, _ in sections):
        return by_duration(chunks, FALLBACK_MINUTES, speed, title)
    times = chunk_seconds(chunks, speed)
    edges = [0, *starts, len(chunks)]
    segments = [(edges[k], edges[k + 1], names.get(edges[k]) or title) for k in range(len(edges) - 1)]

    merged: list[list] = []
    for a, b, name in segments:
        if merged and sum(times[merged[-1][0] : merged[-1][1]]) < min_minutes * 60:
            merged[-1][1] = b  # the short previous segment absorbs this one; the file names both
            merged[-1][2] = f"{merged[-1][2]} - {name}"
        else:
            merged.append([a, b, name])
    if len(merged) > 1 and sum(times[merged[-1][0] : merged[-1][1]]) < min_minutes * 60:
        last = merged.pop()
        merged[-1][1] = last[1]
        merged[-1][2] = f"{merged[-1][2]} - {last[2]}"

    parts: list[Part] = []
    for a, b, name in merged:
        seconds = sum(times[a:b])
        pieces = max(1, math.ceil(seconds / (max_minutes * 60)))
        if pieces == 1:
            parts.append(Part(a, b, name))
            continue
        sub = by_duration(chunks[a:b], seconds / pieces / 60, speed, name)
        if len(sub) == 1:  # a single very long paragraph cannot be cut
            parts.append(Part(a, b, name))
            continue
        for k, p in enumerate(sub, 1):
            parts.append(Part(a + p.start, a + p.end, f"{name} ({k}/{len(sub)})"))
    return parts


_UNSAFE = re.compile(r"[^\w .\-]+", re.UNICODE)


def safe_file_name(text: str, limit: int = 80) -> str:
    """Letters of any language, digits, spaces and '. _ -' only; trimmed and shortened."""
    name = re.sub(r"\s+", " ", _UNSAFE.sub(" ", text)).strip(" .")
    return name[:limit].rstrip(" .") or "Part"


def part_file_names(parts: list[Part]) -> list[str]:
    """'01 - Introduction.mp3', '02 - Methods.mp3', ... (numbers padded to the number of files)."""
    width = max(2, len(str(len(parts))))
    return [f"{n:0{width}d} - {safe_file_name(p.title)}.mp3" for n, p in enumerate(parts, 1)]
