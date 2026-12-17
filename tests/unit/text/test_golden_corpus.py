"""
Golden Corpus Regression Harness & Dual-Layer Invariant Tests.

Purpose:
    Validates end-to-end normalization, unwrap, dehyphenation, and heading detection
    against 6 realistic bilingual archetypes:
    1. paper_quantum.txt       (Academic paper, formulas, citations, footnotes)
    2. drama_siglo_oro_es.txt  (Classical Spanish drama, character cues, incises)
    3. fiction_dialogue_en.txt (English fiction, contractions, quotes, em-dashes)
    4. book_historical_toc.txt (Running headers, Roman numerals, TOC pagination)
    5. thesis_accents_es.txt   (LaTeX detached diacritics, ligatures, dehyphenation)
    6. poetry_and_tables.txt   (Poetic stanzas, line breaks, ASCII tabular data)
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import pytest

from readgoblin.text.normalize import (
    detect_headings,
    normalize_text,
    split_paragraphs,
    split_sentences,
    unwrap_pdf_text,
)

CORPUS_DIR = pathlib.Path(__file__).resolve().parent.parent.parent / "fixtures" / "corpus"
SNAPSHOTS_DIR = CORPUS_DIR / "snapshots"


@pytest.fixture(scope="module")
def corpus_files() -> dict[str, str]:
    """Load all 6 golden corpus files as raw UTF-8 text."""
    files = {}
    assert CORPUS_DIR.exists(), f"Corpus directory not found: {CORPUS_DIR}"
    for path in sorted(CORPUS_DIR.glob("*.txt")):
        files[path.name] = path.read_text(encoding="utf-8")
    assert len(files) == 6, f"Expected 6 corpus files, found {len(files)}: {list(files.keys())}"
    return files


# ==============================================================================
# LAYER A: Semantic Invariant Tests (Properties that MUST NEVER break)
# ==============================================================================

def test_semantic_invariant_word_conservation(corpus_files):
    """
    Semantic Invariant: Lexical words from the original raw document must not be
    swallowed, truncated, or dropped during normalization.
    """
    for name, raw_text in corpus_files.items():
        unwrapped = unwrap_pdf_text(raw_text)
        cleaned, _ = normalize_text(unwrapped)

        # Extract words of length >= 4
        import re
        from readgoblin.text.normalize import normalize_latex_accents, normalize_ligatures
        pre_healed_raw = normalize_latex_accents(normalize_ligatures(raw_text))
        raw_words = re.findall(r"\b[a-zA-ZáéíóúñÁÉÍÓÚÑ]{4,}\b", pre_healed_raw)
        cleaned_words_set = set(re.findall(r"\b[a-zA-ZáéíóúñÁÉÍÓÚÑ]{4,}\b", cleaned.lower()))

        # At least 95% of significant words must be preserved in cleaned text
        # (allowing small diffs for dehyphenated fragments like 'putacional')
        matches = [w.lower() in cleaned_words_set for w in raw_words]
        conservation_ratio = sum(matches) / max(1, len(matches))
        assert conservation_ratio >= 0.95, (
            f"Lexical conservation failed for {name}: {conservation_ratio:.1%} preserved (expected >= 95%)"
        )


def test_semantic_invariant_bracket_balancing(corpus_files):
    """
    Semantic Invariant: Structural delimiters (parentheses, brackets, curly braces)
    must remain properly balanced in the normalized output.
    """
    for name, raw_text in corpus_files.items():
        unwrapped = unwrap_pdf_text(raw_text)
        cleaned, _ = normalize_text(unwrapped)

        # Check bracket balances
        counts = {char: cleaned.count(char) for char in "()[]{}"}
        assert counts["("] == counts[")"], f"Unbalanced parentheses in {name}: {counts['(']} != {counts[')']}"
        assert counts["["] == counts["]"], f"Unbalanced square brackets in {name}: {counts['[']} != {counts[']']}"
        assert counts["{"] == counts["}"], f"Unbalanced curly braces in {name}: {counts['{']} != {counts['}']}"


def test_semantic_invariant_drama_character_cues_excluded_from_headings(corpus_files):
    """
    Semantic Invariant: In theatrical drama, character speaking labels
    (e.g., 'ROSAURA:', 'CLOTALDO:', 'SEGISMUNDO:') must NEVER be detected as section headings.
    Authentic structural divisions ('Jornada Primera', 'Escena I') MUST be detected.
    """
    drama_text = corpus_files["drama_siglo_oro_es.txt"]
    unwrapped = unwrap_pdf_text(drama_text)
    cleaned, _ = normalize_text(unwrapped)
    paragraphs = split_paragraphs(cleaned)
    headings = detect_headings(paragraphs)
    heading_titles = [h[1] for h in headings]

    # Structural headings MUST be present
    assert any("Jornada Primera" in t for t in heading_titles), "Jornada Primera not detected in drama"
    assert any("Escena I" in t for t in heading_titles), "Escena I not detected in drama"
    assert any("Escena II" in t for t in heading_titles), "Escena II not detected in drama"

    # Character cues MUST NOT be present
    for cue in ["ROSAURA:", "CLOTALDO:", "SEGISMUNDO:"]:
        assert not any(cue in t for t in heading_titles), f"False positive character cue as heading: {cue}"


def test_semantic_invariant_quantum_formulas_preserved(corpus_files):
    """
    Semantic Invariant: In academic quantum physics papers, formulas with parity operators,
    creation/annihilation daggers, factorials, and expectation values must be preserved intact.
    (Guards against BUG-033 and BUG-039).
    """
    quantum_text = corpus_files["paper_quantum.txt"]
    unwrapped = unwrap_pdf_text(quantum_text)
    cleaned, _ = normalize_text(unwrapped)

    # Parity operator factor (-1) n or (-1)^n must be present (supporting ASCII and Unicode minus \u2212)
    assert "(-1)" in cleaned or "(−1)" in cleaned or "\u22121" in cleaned, "Parity factor (-1) stripped from quantum text"
    # Dagger notation a† or a † must be present
    assert "†" in cleaned or "a †" in cleaned, "Creation operator dagger stripped from quantum text"
    # Factorial notation must be preserved
    assert "n!" in cleaned and "(n+1)!" in cleaned, "Factorials stripped from quantum text"
    # Micro wavelength symbol must be present
    assert "\\mu m" in cleaned or "μm" in cleaned or "mu" in cleaned.lower(), "Wavelength micro symbol missing"

    # Headings must isolate Introduction and Methodology, excluding journal citations
    paras = split_paragraphs(cleaned)
    headings = [h[1] for h in detect_headings(paras)]
    assert any("1. Introduction" in h for h in headings), "Introduction heading missing"
    assert any("2. Methodology" in h for h in headings), "Methodology heading missing"
    assert not any("Phys. Rev. A" in h for h in headings), "Journal running header falsely detected as section"


def test_semantic_invariant_latex_accents_and_dehyphenation(corpus_files):
    """
    Semantic Invariant: Detached LaTeX diacritics ('´optica', 'interacci´on', 'Boit ´e'),
    typographic ligatures ('fi', 'fl'), and wrapped hyphens ('com-\\nputacional')
    must be cleanly healed.
    """
    thesis_text = corpus_files["thesis_accents_es.txt"]
    unwrapped = unwrap_pdf_text(thesis_text)
    cleaned, _ = normalize_text(unwrapped)

    # Dehyphenation: com-\nputacional -> computacional
    assert "computacional" in cleaned.lower(), "Wrapped hyphen 'com- putacional' was not healed"

    # Ligature unpacking: deﬁnición -> definición, inﬂuencia -> influencia
    assert "deﬁnición" not in cleaned and "definición" in cleaned.lower(), "Ligature fi was not unpacked"
    assert "inﬂuencia" not in cleaned and "influencia" in cleaned.lower(), "Ligature fl was not unpacked"

    # LaTeX diacritic healing: ´optica -> óptica, interacci´on -> interacción
    assert "´optica" not in cleaned and "óptica" in cleaned.lower(), "Detached accent '´optica' was not healed"
    assert "interacci´on" not in cleaned and "interacción" in cleaned.lower(), "Detached accent 'interacci´on' was not healed"
    assert "Boit ´e" not in cleaned and "Boité" in cleaned, "Detached surname accent 'Boit ´e' was not healed"


def test_semantic_invariant_book_toc_and_running_headers(corpus_files):
    """
    Semantic Invariant: Repeated running page headers ('24 LA PROMESA', '26 LA PROMESA')
    and table of contents entries with terminal page numbers must not flood the headings list.
    """
    book_text = corpus_files["book_historical_toc.txt"]
    unwrapped = unwrap_pdf_text(book_text)
    cleaned, _ = normalize_text(unwrapped)
    paras = split_paragraphs(cleaned)
    headings = [h[1] for h in detect_headings(paras)]

    # Real chapter must be detected
    assert any("Capítulo I" in h or "Los Orígenes" in h for h in headings), "Real chapter heading not detected"

    # Running page folios and TOC entries must be excluded
    assert not any("24 LA PROMESA" in h for h in headings), "Running header folio falsely detected as heading"
    assert not any("26 LA PROMESA" in h for h in headings), "Running header folio falsely detected as heading"
    assert not any("PREFACIO VII" in h for h in headings), "TOC entry with terminal page falsely detected"


def test_semantic_invariant_sentence_splitting_bounds(corpus_files):
    """
    Semantic Invariant: split_sentences must produce non-empty sentences and never fracture
    clauses into sub-character fragments across all corpus archetypes.
    """
    for name, raw_text in corpus_files.items():
        unwrapped = unwrap_pdf_text(raw_text)
        cleaned, _ = normalize_text(unwrapped)
        sentences = split_sentences(cleaned, max_len=180, split_clauses=True)

        assert len(sentences) > 0, f"No sentences produced for {name}"
        for s in sentences:
            s_stripped = s.strip()
            assert len(s_stripped) > 0, f"Empty sentence produced in {name}"
            # No sentence should exceed max bounds by more than 1.5x (allowing for single unbroken tokens)
            assert len(s_stripped) < 350, f"Runaway sentence length ({len(s_stripped)}) in {name}: {s_stripped[:40]}..."


# ==============================================================================
# LAYER B: Structural Snapshot Verification
# ==============================================================================

def test_golden_corpus_structural_snapshots(corpus_files):
    """
    Structural Snapshot: Verifies deterministic normalization and heading detection
    against canonical golden snapshots for all 6 documents.
    """
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    snapshot_manifest_path = SNAPSHOTS_DIR / "corpus_manifest.json"

    current_data = {}
    for name in sorted(corpus_files.keys()):
        raw = corpus_files[name]
        unwrapped = unwrap_pdf_text(raw)
        cleaned, warnings = normalize_text(unwrapped)
        paras = split_paragraphs(cleaned)
        headings = detect_headings(paras)

        current_data[name] = {
            "cleaned_hash": hashlib.sha256(cleaned.encode("utf-8")).hexdigest(),
            "cleaned_len": len(cleaned),
            "paragraphs_count": len(paras),
            "headings": [{"index": h[0], "title": h[1]} for h in headings],
            "warnings_count": len(warnings),
        }

    # If manifest does not exist, initialize it (first run baseline creation)
    if not snapshot_manifest_path.exists():
        snapshot_manifest_path.write_text(
            json.dumps(current_data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        pytest.fail(f"Initialized Golden Corpus snapshot manifest at {snapshot_manifest_path}. Re-run test to verify.")

    # Compare with frozen manifest
    frozen_manifest = json.loads(snapshot_manifest_path.read_text(encoding="utf-8"))

    for name in current_data:
        assert name in frozen_manifest, f"New corpus document {name} missing from frozen manifest"
        expected = frozen_manifest[name]
        actual = current_data[name]

        assert actual["cleaned_hash"] == expected["cleaned_hash"], (
            f"Structural hash mismatch in {name}! Normalized text changed unexpectedly.\n"
            f"Expected hash: {expected['cleaned_hash']}\n"
            f"Actual hash:   {actual['cleaned_hash']}"
        )
        assert actual["headings"] == expected["headings"], (
            f"Headings mismatch in {name}!\n"
            f"Expected: {expected['headings']}\n"
            f"Actual:   {actual['headings']}"
        )
