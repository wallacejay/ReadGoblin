"""
Unit tests for the unified TokenMasker and placeholder preservation engine.
"""

from __future__ import annotations

import pytest

from readgoblin.text.masking import (
    TokenMasker,
    mask_placeholders,
    unmask_placeholders,
)


def test_token_masker_basic_roundtrip():
    """Verify that masking and unmasking preserves text exactly on simple entities."""
    sample = (
        "Visit https://github.com/wallacejay/ReadGoblin for updates. "
        "Contact: dev@example.com. Code: `import antigravity`. "
        "Form items: [x] Yes, [ ] No, ☐ Other."
    )
    masked, tokens = mask_placeholders(sample)

    assert len(tokens) >= 5
    assert "https://github.com/wallacejay/ReadGoblin" in tokens
    assert "dev@example.com" in tokens
    assert "`import antigravity`" in tokens
    assert "[x]" in tokens
    assert "[ ]" in tokens

    # Tokens appear in masked text as [RG0], [RG1], etc.
    for i in range(len(tokens)):
        assert f"[RG{i}]" in masked

    # Restoration recovers the exact original text
    restored = unmask_placeholders(masked, tokens)
    assert restored == sample


def test_token_masker_quantum_and_math_formulas():
    """
    Verify that Dirac notation, quantum parity factors, Greek letters, and formulas
    are captured as protected tokens.
    """
    sample = (
        "Hamiltonian H0 = ωca † a + ωa σz + g σx(a + a † ), "
        "parity operator Π =σ z⊗(−1) n, "
        "Dirac state |e⟩, expectation ⟨σ z⟩, "
        "display math: $$E = mc^2$$, inline math: $x^2 + y^2 = z^2$."
    )
    masked, tokens = mask_placeholders(sample)

    assert any("$$E = mc^2$$" in t for t in tokens)
    assert any("$x^2 + y^2 = z^2$" in t for t in tokens)
    assert any("|e⟩" in t for t in tokens)
    assert any("⟨σ z⟩" in t for t in tokens)
    assert any("Π" in t or "⊗" in t for t in tokens)

    restored = unmask_placeholders(masked, tokens)
    assert restored == sample


def test_token_masker_custom_prefix():
    """Verify that TokenMasker supports custom prefixes and formats."""
    custom_masker = TokenMasker(prefix="MATH_TOKEN_")
    sample = "Calculate: $E = h \\nu$ and check https://example.org"

    res = custom_masker.mask(sample)
    assert "[MATH_TOKEN_0]" in res.text
    assert "[MATH_TOKEN_1]" in res.text

    restored = custom_masker.unmask(res.text, res.placeholders)
    assert restored == sample


def test_token_masker_resilient_to_whitespace_variations():
    """Verify unmasking handles extra spaces or casing inserted by tokenizers or regexes."""
    masker = TokenMasker(prefix="RG")
    tokens = ["$x=1$", "https://test.org", "⟨ψ|"]

    # Injected variations: [ RG 0 ], [rg1], [ RG2 ]
    deformed_text = "Formula: [ RG 0 ], link: [rg1], ket: [ RG2 ]"
    restored = masker.unmask(deformed_text, tokens)
    assert restored == "Formula: $x=1$, link: https://test.org, ket: ⟨ψ|"


def test_token_masker_fallback_append_omitted_placeholders():
    """Verify that if downstream processing completely dropped a placeholder, it is appended to end."""
    masker = TokenMasker(prefix="RG")
    tokens = ["https://keep.me", "$dropped=1$"]

    text_with_lost_token = "Only kept [RG0] here."
    restored = masker.unmask(text_with_lost_token, tokens, fallback_append=True)
    assert "https://keep.me" in restored
    assert "$dropped=1$" in restored


def test_token_masker_prevents_operator_hat_collision_bug033():
    """
    Regression Test: Simulates BUG-033 where a naive operator hat regex would strip
    exponents from mathematical powers like (-1)^n or x^n.
    When masked, the exponent is protected inside the token.
    """
    raw_text = "The parity operator is (-1)^n while operator is ^a."
    masked, tokens = mask_placeholders(raw_text)

    # Naive operator hat regex that caused BUG-033: replaces ^X with X
    import re
    mutilating_regex = re.compile(r"\^([a-zA-Z])")
    processed_masked = mutilating_regex.sub(r" \1 ", masked)

    # Unmasking restores (-1)^n safely because it was shielded inside a token
    restored = unmask_placeholders(processed_masked, tokens)
    assert "(-1)^n" in restored, "Formula exponent was destroyed by regex"


def test_empty_input_handling():
    """Verify that empty text or empty tokens return cleanly."""
    m_empty, ph_empty = mask_placeholders("")
    assert m_empty == ""
    assert ph_empty == []

    assert unmask_placeholders("", []) == ""
    assert unmask_placeholders("Some text", []) == "Some text"


def test_equation_pattern_no_false_positive_prose():
    """
    Verify that ordinary prose words (such as 'I', 'a', 'y', 'o', 'or'),
    isolated digits, and parentheses are NOT falsely captured as equation tokens.
    """
    prose = "I went to a store (yesterday) with 5 dogs, y o 2 cats or 1 bird."
    masked, tokens = mask_placeholders(prose)

    assert len(tokens) == 0, f"Expected 0 placeholders for normal prose, got {tokens}"
    assert masked == prose


def test_equation_pattern_preserves_legitimate_math():
    """
    Verify that legitimate mathematical equations and expressions with operators
    are properly masked and preserved.
    """
    math_text = "Compute x + y = z and E = mc^2 along with a - b * c."
    masked, tokens = mask_placeholders(math_text)

    assert len(tokens) >= 2, f"Expected math equations to be masked, got {tokens}"
    assert unmask_placeholders(masked, tokens) == math_text

@pytest.mark.parametrize(
    "prose_text",
    [
        "item(s)",
        "user(s)",
        "archivo(s)",
        "he/she",
        "and/or",
        "y/o",
        "km/h",
        "50 km/h",
        "palabra (como esto)",
        "casa - jardín",
        "in (1995) the study began",
    ],
)
def test_masking_no_false_positives_on_prose_and_contractions(prose_text: str):
    """Ensure standard prose, contractions, units, and plural suffixes are not falsely masked."""
    masked, tokens = mask_placeholders(prose_text)
    assert len(tokens) == 0, f"Expected 0 placeholders for '{prose_text}', got {tokens}"
    assert masked == prose_text


@pytest.mark.parametrize(
    "math_expr",
    [
        "f(x)",
        "f(x + 1)",
        "H(t)",
        "H_eff(t)",
        "U_JC(t)",
        "E_n(k)",
        "ψ_0(x)",
        r"\hbar \omega / 2",
        "x = 2y + 1",
    ],
)
def test_masking_captures_legitimate_mathematical_expressions(math_expr: str):
    """Ensure quantum functions, subscripts, and scientific formulas are properly masked and restored."""
    masked, tokens = mask_placeholders(math_expr)
    assert len(tokens) >= 1, f"Expected math expression '{math_expr}' to be masked, got {tokens}"
    restored = unmask_placeholders(masked, tokens)
    assert restored == math_expr


def test_unmask_out_of_bounds_fallback_and_warning(caplog):
    """Verify that unmask handles orphan/out-of-bounds tokens gracefully and logs warnings."""
    import logging

    masker = TokenMasker(prefix="RG")
    with caplog.at_level(logging.WARNING):
        # 1. Fallback keep_original: out-of-bounds token [RG99] stays in text
        text_with_orphan = "Valid [RG0] and invalid [RG99] token."
        restored = masker.unmask(text_with_orphan, ["$x=1$"], fallback="keep_original")
        assert restored == "Valid $x=1$ and invalid [RG99] token."
        assert any("out-of-bounds placeholder token [RG99]" in r.message for r in caplog.records)

    caplog.clear()
    with caplog.at_level(logging.WARNING):
        # 2. Dropped placeholder gets appended and logs warning
        dropped_tokens = ["$x=1$", "$y=2$"]
        restored_dropped = masker.unmask("Only [RG0] present.", dropped_tokens, fallback_append=True)
        assert "$y=2$" in restored_dropped
        assert any("Dropped placeholder tokens" in r.message for r in caplog.records)

