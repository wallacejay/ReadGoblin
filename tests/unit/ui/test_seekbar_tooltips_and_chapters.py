"""
Unit tests for hierarchical chapter/section detection, 2% visual spacing clamping,
and SeekSlider interactive hover tooltips with ellipsis truncation.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent

from readgoblin.app.coordinator import Coordinator
from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument
from readgoblin.text.normalize import detect_headings, truncate_title
from readgoblin.ui.seekbar import SeekSlider


def test_truncate_title_short_and_long():
    """Verify that truncate_title respects word boundaries and adds ellipsis only when needed."""
    short = "Chapter 1: A quantum preview"
    assert truncate_title(short, max_chars=45) == short

    long_title = "1.3 Non-demolition quantum measurements of photon numbers using circular Rydberg states"
    truncated = truncate_title(long_title, max_chars=45)
    assert len(truncated) <= 45
    assert truncated.endswith("...")
    assert not truncated.endswith(" ...")
    assert not truncated.endswith(",...")


def test_detect_headings_book_mode_filters_subsections():
    """
    In a multi-chapter book (e.g. a physics textbook), when >= 2 chapters are present,
    only major Level 1 chapters are retained; all micro-subsections (1.1, 1.2, 1.2.1) are excluded.
    """
    paras = [
        "Foundations of Quantum Optics",
        "Preface",
        "Some introductory text in the preface.",
        "Chapter 1: A quantum preview",
        "Introductory paragraph of chapter 1.",
        "1.1 Classical versus quantum mechanics",
        "Detailed explanation of quantum formalism.",
        "1.2 Harmonic oscillator states",
        "More formulas and explanations.",
        "1.2.1 Coherent states",
        "Sub-subsection details.",
        "Chapter 2: Field quantization",
        "Opening text of chapter 2.",
        "2.1 Cavity modes",
        "Field operator equations.",
        "Appendix A: Mathematical tools",
        "Reference formulas.",
    ]
    headings = detect_headings(paras)
    titles = [t for _, t in headings]

    # Major Level 1 divisions must be present
    assert any("Chapter 1" in t for t in titles)
    assert any("Chapter 2" in t for t in titles)
    assert "Preface" in titles or any("Preface" in t for t in titles)
    assert any("Appendix A" in t for t in titles)

    # Micro Level 3 sub-sections must be completely filtered out
    assert not any("1.1" in t for t in titles)
    assert not any("1.2" in t for t in titles)
    assert not any("1.2.1" in t for t in titles)
    assert not any("2.1" in t for t in titles)


def test_detect_headings_paper_mode_preserves_primary_sections():
    """
    In a scientific paper (no chapters, but >= 2 primary sections),
    main sections (1., 2., Abstract, References) are kept, while sub-sections (1.1, 2.1) are excluded.
    """
    paras = [
        "Quantum state dynamics of local uncertainty",
        "Abstract",
        "We investigate state dynamics in a quantum Rabi model.",
        "1. Introduction",
        "Quantum information processing requires robust coherence.",
        "1.1 Theoretical background",
        "Prior work in cavity QED.",
        "2. The Rabi model Hamiltonian",
        "The Hamiltonian of the coupled system is given below.",
        "2.1 Symmetries and parity operator",
        "Discussion of discrete Z2 symmetry.",
        "3. Results and discussion",
        "Numerical simulation data confirms parity protection.",
        "References",
        "1. A. Author, Foundations of Quantum Optics, 2006.",
    ]
    headings = detect_headings(paras)
    titles = [t for _, t in headings]

    # Main sections must be detected
    assert "Abstract" in titles
    assert any(t.startswith("1. Introduction") for t in titles)
    assert any(t.startswith("2. The Rabi model") for t in titles)
    assert any(t.startswith("3. Results") for t in titles)
    assert "References" in titles

    # Subsections (1.1, 2.1) must be filtered out
    assert not any("1.1" in t for t in titles)
    assert not any("2.1" in t for t in titles)


def test_detect_headings_two_line_chapter_merging():
    """Verify that standalone 'CHAPTER 1' followed by the title line merges cleanly."""
    paras = [
        "CHAPTER 1",
        "A quantum preview",
        "This is the opening text of the chapter.",
        "CHAPTER 2",
        "Field quantization in cavities",
        "This is the opening text of chapter 2.",
    ]
    headings = detect_headings(paras)
    titles = [t for _, t in headings]
    assert len(titles) == 2
    assert "CHAPTER 1: A quantum preview" in titles
    assert "CHAPTER 2: Field quantization in cavities" in titles


def test_coordinator_get_section_fractions_2_percent_clamping():
    """Verify that coordinator clamps consecutive section fractions so ticks are never closer than 2%."""
    from pathlib import Path

    doc = Document(path=Path("dummy.pdf"), name="dummy.pdf", format=DocumentFormat.PDF, size_bytes=100)
    # Create 100 paragraphs of 100 chars each = total 10000 chars (each chunk = 1%)
    paragraphs = [f"Paragraph {i} content text " * 5 for i in range(100)]
    # Mark headings at chunk 5, chunk 6 (1% apart), and chunk 20 (14% apart)
    extracted = ExtractedDocument(
        document=doc,
        original_text="\n\n".join(paragraphs),
        cleaned_text="\n\n".join(paragraphs),
        paragraphs=paragraphs,
        headings=["Chapter 1", "Chapter 1 Subtitle", "Chapter 2"],
        heading_chunks=[5, 6, 20],
    )
    coord = Coordinator()
    coord.extracted = extracted

    fractions = coord.get_section_fractions()
    assert len(fractions) >= 2
    # Consecutive fractions must be separated by at least 0.02 (2%)
    for i in range(len(fractions) - 1):
        diff = fractions[i + 1][0] - fractions[i][0]
        assert diff >= 0.02, f"Ticks too close: {fractions[i]} and {fractions[i+1]}"


def test_seek_slider_hover_tooltip(qtbot):
    """Verify SeekSlider mouse move starts 1-second hover timer before showing tooltip."""
    slider = SeekSlider()
    qtbot.addWidget(slider)
    slider.resize(500, 40)
    slider.show()

    # Configure sections at 10% and 50%
    sections = [(0.10, "Chapter 1: A quantum preview"), (0.50, "Chapter 2: Field quantization")]
    slider.set_sections([], 100, fractions=sections)

    # Hover at ~20% of width
    pos = QPointF(100, 20)
    ev = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        pos,
        pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    slider.mouseMoveEvent(ev)

    # Hover timer must be active with 1000ms delay
    assert slider._hover_timer.isActive()
    assert slider._hover_timer.interval() == 1000

    # Resolve section at 200/1000 (0.20)
    title = slider.section_at(200)
    assert title == "Chapter 1: A quantum preview"

    # Firing the timeout executes _show_hover_tooltip without error
    slider._show_hover_tooltip()

    # Mouse drag with LeftButton stops timer
    drag_ev = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        pos,
        pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    slider.mouseMoveEvent(drag_ev)
    assert not slider._hover_timer.isActive()

    # Leave event stops timer and hides tooltip without errors
    slider.mouseMoveEvent(ev)
    assert slider._hover_timer.isActive()
    slider.leaveEvent(None)
    assert not slider._hover_timer.isActive()


def test_seek_slider_hover_preserves_smooth_and_walk(qtbot):
    """Verify hover (no button) preserves smooth animation timer and walking frame, while dragging stops them."""
    slider = SeekSlider()
    qtbot.addWidget(slider)
    slider.resize(500, 40)
    slider.show()

    # Engage walking and smooth timer
    slider._walk_frame = 1
    slider._smooth_timer.start()
    assert slider._smooth_timer.isActive()
    assert slider._walk_frame == 1

    # Mouse move with NoButton (pure hover)
    pos = QPointF(100, 20)
    hover_ev = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        pos,
        pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    slider.mouseMoveEvent(hover_ev)

    # Must NOT stop smooth timer and must NOT reset walking frame
    assert slider._smooth_timer.isActive()
    assert slider._walk_frame == 1

    # Mouse move with LeftButton (scrubbing/dragging)
    drag_ev = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        pos,
        pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    slider.mouseMoveEvent(drag_ev)

    # Dragging MUST stop smooth timer and reset walking frame
    assert not slider._smooth_timer.isActive()
    assert slider._walk_frame == 0
