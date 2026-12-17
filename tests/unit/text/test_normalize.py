from readgoblin.text.normalize import normalize_text, split_paragraphs


def test_normalize_preserves_unicode():
    raw = "café naïve piñata  áéíóú"
    cleaned, warnings = normalize_text(raw)
    assert "café" in cleaned
    assert cleaned == raw


def test_normalize_strips_and_collapses():
    raw = "hello\n\n\n\nworld  \n"
    cleaned, _ = normalize_text(raw)
    assert cleaned == "hello\n\nworld"


def test_original_immutable_via_reader():
    from pathlib import Path

    from readgoblin.document.txt_reader import TxtReader

    p = Path("tests/fixtures/sample.txt")
    if not p.exists():
        return
    ex = TxtReader().read(p)
    assert ex.original_text != ""
    assert ex.cleaned_text != ""
    # original_text must match the raw file content (reader must not alter it)
    raw = p.read_text(encoding="utf-8", errors="replace")
    assert ex.original_text == raw or ex.original_text == raw.strip()
    # Cleaning must not destroy content — cleaned text retains substantial body
    assert len(ex.cleaned_text) >= len(ex.original_text) * 0.5


def test_split_paragraphs():
    assert split_paragraphs("a\n\nb\n\nc") == ["a", "b", "c"]
    assert split_paragraphs("single") == ["single"]


def test_split_sentences():
    from readgoblin.text.normalize import split_sentences

    assert split_sentences("Hello world. How are you? Fine!") == ["Hello world.", "How are you?", "Fine!"]
    assert split_sentences("Hola, esto es una prueba.") == ["Hola, esto es una prueba."]
    long_text = "word " * 50
    assert len(split_sentences(long_text.strip() + ".", max_len=120)) > 1
    assert split_sentences("") == [""]


def test_split_sentences_keeps_initials():
    from readgoblin.text.normalize import split_sentences

    parts = split_sentences("A. B. Johnson, C. D. Williams, and others.")
    assert parts == ["A. B. Johnson, C. D. Williams, and others."]
    assert split_sentences("Mr. Smith went home. He slept.") == ["Mr. Smith went home.", "He slept."]


def test_unwrap_pdf_heals_mid_sentence_paragraph_breaks():
    from readgoblin.text.normalize import split_paragraphs, unwrap_pdf_text

    raw = (
        "This bound requires no assumption about the degeneracy structure ofw 0, "
        "strengthening the perturbative version obtained from ordinary second-order, "
        "non-degenerate perturbation theory. We illustrate both bounds in the quantum "
        "Rabi model across the coupling-temperature plane, for two independent odd-parity "
        "channels, and show that a\n\n"
        "parity-even channel, for which the theorem’s hypothesis no longer applies, "
        "exhibits genuine enhancement over a substantial region of parameter space, though "
        "not one the corollary guarantees. Beyond photonic cavity QED, the QRM describes "
        "a broad class of hybrid systems in which a two-level degree of freedom couples to "
        "a quantized bosonic mode representing a material or mechanical excitation rather than "
        "a photon, making the global thermal state assumed below physically natural."
    )
    unwrapped = unwrap_pdf_text(raw)
    paras = split_paragraphs(unwrapped)
    assert len(paras) == 1
    assert "and show that a parity-even channel" in paras[0]


def test_unwrap_pdf_heals_broken_citations_and_brackets():
    from readgoblin.text.normalize import split_paragraphs, split_sentences, unwrap_pdf_text

    raw = (
        "Representative realizations include nanoelectromechanical systems, where a "
        "two-level system coupled to a mechanical oscillator naturally exceeds the "
        "Jaynes-Cummings approximation at strong coupling [?\n\n"
        "]; trapped ions, where the full quantum Rabi model has been experimentally "
        "simulated from weak to deep-strong coupling using a vibrational mode as the bosonic "
        "degree of freedom [?]; and vibronic systems, where an explicit correspondence between "
        "molecular vibrational Hamiltonians and the QRM has recently been established [? ? ]."
    )
    unwrapped = unwrap_pdf_text(raw)
    paras = split_paragraphs(unwrapped)
    assert len(paras) == 1
    assert "coupling [?];" in paras[0]

    sentences = split_sentences(paras[0])
    # Must not cut at 'coupling [?' and must not create orphan single-char '?' sentences
    assert not any(s.strip() == "?" for s in sentences)
    assert any("at strong coupling [?];" in s for s in sentences)
    assert any("established [? ? ]." in s for s in sentences)


def test_normalize_latex_accents():
    from readgoblin.text.normalize import normalize_latex_accents

    raw = "Departamento de F´ ısica, Instituto de Tecnolog´ ıa y Ciencias, Universidad Nacional Aut´ onoma de M´ exico"
    res = normalize_latex_accents(raw)
    assert "Física" in res
    assert "Tecnología" in res
    assert "Autónoma" in res
    assert "México" in res

    # Tilde on n
    assert normalize_latex_accents("Pe~na") == "Peña"
    assert normalize_latex_accents("Pe˜ na") == "Peña"


def test_unwrap_pdf_heals_abbreviation_and_equation_number():
    from readgoblin.text.normalize import split_paragraphs, split_sentences, unwrap_pdf_text

    raw = (
        "The Rabi Hamiltonian, Eq.\n\n"
        "(1), satisfies this term by term: the free termsω ca†aand (ω a/2)σz each haveπ SπB = (+1)(+1), "
        "and the couplinggσ x(a+a †) hasπ SπB = (−1)(−1). The Jaynes-Cummings coupling g(σ+a+σ−a†) decomposes "
        "the same productσ x(a+a †) into two terms that individually satisfy the same condition,π SπB = (−1)(−1) = +1, "
        "so dropping the counterrotating pairσ +a† +σ−ato obtain the JC Hamiltonian leaves this joint-parity "
        "structure intact term by term."
    )
    unwrapped = unwrap_pdf_text(raw)
    paras = split_paragraphs(unwrapped)
    assert len(paras) == 1
    assert "The Rabi Hamiltonian, Eq. (1), satisfies" in paras[0]

    # split_sentences must not cut right after "Eq."
    sentences = split_sentences(paras[0])
    assert not any(s.strip() == "The Rabi Hamiltonian, Eq." for s in sentences)


def test_unwrap_pdf_heals_math_formulas_and_operator_breaks():
    from readgoblin.text.normalize import split_paragraphs, unwrap_pdf_text

    # Sample: terms \n\n S⊗B
    raw_terms = (
        ": Equation (1) commutes with the parity operator Π =σ z⊗(−1) ˆn,ˆn=a †a,(2) so that [Π,H 0] = 0. "
        "More generally, any Hamiltonian built from a sum of qubit–bosonic-mode product terms\n\n"
        "S⊗Bcommutes with the parity operator."
    )
    unwrapped_terms = unwrap_pdf_text(raw_terms)
    paras_terms = split_paragraphs(unwrapped_terms)
    assert len(paras_terms) == 1
    assert "product terms S⊗Bcommutes" in paras_terms[0]

    # Sample: Boltzmann formula split across vertical equation layers
    raw_boltz = (
        "The equilibrium density matrixρ 0 is diagonal in the eigenbasis{|α n⟩}ofH 0, withH 0|αn⟩=E αn|αn⟩, "
        "ρ0 = ∑︂ αn λαn|αn⟩⟨αn|,(4) with Boltzmann weights λαn = e−βEαn\n\n"
        "Z , Z=\n\n"
        "∑︂ αn e−βEαn,(5) β="
    )
    unwrapped_boltz = unwrap_pdf_text(raw_boltz)
    paras_boltz = split_paragraphs(unwrapped_boltz)
    assert "weights λαn = e−βEαn Z , Z= ∑︂" in paras_boltz[0]


def test_normalize_ligatures():
    from readgoblin.text.normalize import normalize_ligatures

    raw = "The \ufb01eld of quantum optics includes coe\ufb03cients, \ufb02uctuations, and e\ufb00ects."
    assert normalize_ligatures(raw) == "The field of quantum optics includes coefficients, fluctuations, and effects."


def test_unwrap_pdf_floating_figure_caption_reattachment():
    from readgoblin.text.normalize import split_paragraphs, unwrap_pdf_text

    raw = (
        "as confirmed by direct calculation:\n"
        "applying a Hilbert transform to Re[F αnαm(ω)] does not\n"
        "6\n"
        "FIG. 3. Spectral structure of the quantum Rabi model near the transition. (a) Full spectrum.\n"
        "FIG. 4. Maximum excess over the full sweep for both channels. Both curves remain below zero.\n"
        "reproduce Im[Fαnαm(ω)], with a discrepancy comparable to the scale of the function itself."
    )
    unwrapped = unwrap_pdf_text(raw)
    paras = split_paragraphs(unwrapped)

    # Paragraph 0 should contain the continuous sentence
    assert "does not reproduce Im[Fαnαm(ω)]" in paras[0]
    # Figures should be separate paragraphs
    fig_paras = [p for p in paras if p.startswith("FIG.")]
    assert len(fig_paras) == 2
    assert "FIG. 3. Spectral structure" in fig_paras[0]
    assert "FIG. 4. Maximum excess" in fig_paras[1]


def test_unwrap_pdf_equation_tag_reattachment():
    from readgoblin.text.normalize import split_paragraphs, unwrap_pdf_text

    raw = (
        "gives the correlation matrix\n"
        "w0 ij = ∑︂ αnαm λ1/2 αnλ1/2 αm⟨αn|σi⊗IB|αm⟩⟨αm|σj⊗IB|αn⟩.\n\n"
        "(7) We specializeρ 1 to the quantum linear-response regime: the two-level–bosonic system."
    )
    unwrapped = unwrap_pdf_text(raw)
    paras = split_paragraphs(unwrapped)

    # (7) should be attached to the equation, and "We specialize..." starts paragraph
    assert any("(7)" in p and "w0 ij" in p for p in paras)
    assert any(p.startswith("We specialize") for p in paras)


def test_detect_headings_excludes_math_expressions():
    from readgoblin.text.normalize import detect_headings

    paras = [
        "I. INTRODUCTION",
        "E(0)",
        "2 Ω/2",
        "w0 xx(η) = w0 zz(η)",
        "A. The quantum Rabi model and its parity symmetry",
        "A normal narrative paragraph discussing the quantum Hamiltonian.",
    ]
    headings = detect_headings(paras)
    heading_texts = [h[1] for h in headings]

    assert "I. INTRODUCTION" in heading_texts
    assert "A. The quantum Rabi model and its parity symmetry" in heading_texts
    assert "E(0)" not in heading_texts
    assert "2 Ω/2" not in heading_texts
    assert "w0 xx(η) = w0 zz(η)" not in heading_texts


def test_split_sentences_colon_and_semicolon_clauses():
    """Verify split_sentences breaks clauses at colons and semicolons when preceded by full phrases,
    preventing over-long sequences in neural TTS while preserving short prefixes and URLs."""
    from readgoblin.text.normalize import split_sentences

    text = (
        "We prove an exact parity theorem: whenever the equilibrium Hamiltonian commutes with the "
        "parity operator, the first-order correction vanishes on the diagonal: driving can only suppress, "
        "never enhance, ground-state discord."
    )
    pieces = split_sentences(text)
    assert len(pieces) == 3
    assert pieces[0] == "We prove an exact parity theorem:"
    assert pieces[2] == "driving can only suppress, never enhance, ground-state discord."

    # Preserves short prefixes like Note: or Section 1:
    assert split_sentences("Note: this is an unbroken note.") == ["Note: this is an unbroken note."]

    # Preserves URLs
    url_text = "Visit https://example.com for more info. It is useful."
    assert split_sentences(url_text) == ["Visit https://example.com for more info.", "It is useful."]


def test_split_sentences_long_scientific_clause_soft_wrap():
    """Verify that oversized run-on clauses (>180 chars) with math and commas are soft-wrapped
    at natural punctuation marks so neural TTS engines do not rush through them."""
    from readgoblin.text.normalize import split_sentences
    from readgoblin.speech.sanitize import sanitize_for_tts

    raw = (
        "We prove an exact parity theorem: whenever the equilibrium Hamiltonian commutes with the "
        "parity operator Π =σ z⊗(−1) n and the driving is parity-odd, the first-order correction to "
        "the LQU correlation matrix vanishes on the diagonal, forcing the driven LQU, uA(ω), to remain "
        "bounded by its equilibrium value, u (0) A , for all frequencies: driving can only suppress, "
        "never enhance, ground-state discord"
    )
    sanitized = sanitize_for_tts(raw, lang="en")
    pieces = split_sentences(sanitized)

    # First piece is the intro ending at colon
    assert pieces[0] == "We prove an exact parity theorem:"
    # The middle 55-word block must be broken into digestible chunks (< 180 chars each)
    for p in pieces:
        assert len(p) <= 180
    assert len(pieces) >= 4


def test_normalize_soft_unwraps_colons_and_semicolons():
    """Verify normalize_text unwraps soft line breaks immediately after colons or semicolons,
    keeping clauses on the same visual line instead of adding an Enter."""
    from readgoblin.text.normalize import normalize_text

    text = "We prove an exact parity theorem:\nwhenever the equilibrium Hamiltonian commutes;"
    cleaned, _ = normalize_text(text)
    assert "theorem: whenever" in cleaned
    assert "\n" not in cleaned

    text_semi = "First condition;\nsecond condition is met."
    cleaned_semi, _ = normalize_text(text_semi)
    assert "condition; second" in cleaned_semi
    assert "\n" not in cleaned_semi


def test_split_sentences_split_clauses_option():
    """Verify split_clauses=False keeps colons and semicolons inside sentences for paragraph grouping,
    while split_clauses=True breaks them for TTS prosody."""
    from readgoblin.text.normalize import split_sentences

    text = "We prove an exact parity theorem: whenever the system commutes; it holds."
    # TTS mode (default): splits clauses
    tts_pieces = split_sentences(text, split_clauses=True)
    assert len(tts_pieces) == 3
    assert tts_pieces[0] == "We prove an exact parity theorem:"

    # Document structure mode: does not split clauses
    doc_pieces = split_sentences(text, split_clauses=False)
    assert len(doc_pieces) == 1
    assert doc_pieces[0] == text

