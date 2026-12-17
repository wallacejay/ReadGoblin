"""
Unit tests for scientific text sanitization, Greek phonetics, quantum Dirac notations,
LaTeX diacritic normalization, and publisher cover filtering.

All tests utilize generic synthetic examples and formulas.
"""

from __future__ import annotations

import re

from readgoblin.document.pdf_reader import _is_publisher_download_cover
from readgoblin.speech.sanitize import (
    sanitize_for_tts,
    sanitize_greek_and_units,
    sanitize_quantum_notation,
)
from readgoblin.text.normalize import (
    detect_headings,
    normalize_latex_accents,
    normalize_text,
    unwrap_pdf_text,
)


def test_greek_alphabet_verbalization_bilingual():
    """Greek symbols must be verbalized phonetically in both English and Spanish."""
    text_en = "Parameters: alpha is α, beta is β, frequency is ω, wavefunction is ψ, and matrix is σ_z."
    res_en = sanitize_for_tts(text_en, lang="en")
    assert "alpha is alpha" in res_en
    assert "beta is beta" in res_en
    assert "frequency is omega" in res_en
    assert "wavefunction is psi" in res_en
    assert "matrix is sigma z" in res_en

    text_es = "Parámetros: alfa es α, beta es β, frecuencia es ω, función de onda es ψ, y matriz es σ_z."
    res_es = sanitize_for_tts(text_es, lang="es")
    assert "alfa es alfa" in res_es
    assert "beta es beta" in res_es
    assert "frecuencia es omega" in res_es
    assert "función de onda es psi" in res_es
    assert "matriz es sigma z" in res_es


def test_planck_and_delta_greek_variables():
    """Fundamental constants (ħ) and capital Greek letters (Δ, Ω) must be verbalized without data loss."""
    res_en = sanitize_for_tts("Energy change ΔE = ħω and resistance Ω.", lang="en")
    assert "Delta" in res_en
    assert "h-bar" in res_en
    assert "omega" in res_en
    assert "Omega" in res_en

    res_es = sanitize_for_tts("Cambio de energía ΔE = ħω y resistencia Ω.", lang="es")
    assert "Delta" in res_es
    assert "h barra" in res_es
    assert "omega" in res_es
    assert "Omega" in res_es


def test_micro_units_verbalized():
    """Physical units prefixed with micro (μ) must be expanded to spoken unit names."""
    res_en = sanitize_for_tts("Pulse of 5 μs at 10 μm distance with 2 μg mass.", lang="en")
    assert "5 microseconds" in res_en
    assert "10 micrometers" in res_en
    assert "2 micrograms" in res_en

    res_es = sanitize_for_tts("Pulso de 5 μs a 10 μm de distancia con 2 μg de masa.", lang="es")
    assert "5 microsegundos" in res_es
    assert "10 micrómetros" in res_es
    assert "2 microgramos" in res_es


def test_quantum_kets_bras_and_inner_products():
    """Dirac notation (|0⟩, ⟨0|, ⟨0|1⟩) must be verbalized gracefully without choking on symbols."""
    # Kets
    res_en = sanitize_for_tts("The system starts in state |0⟩ and transitions to |1⟩.", lang="en")
    assert "state ket 0" in res_en
    assert "ket 1" in res_en

    res_es = sanitize_for_tts("El sistema comienza en el estado |0⟩ y transiciona a |1⟩.", lang="es")
    assert "estado ket 0" in res_es
    assert "ket 1" in res_es

    # Bras and inner products
    inner_en = sanitize_for_tts("The inner product ⟨0|1⟩ is zero.", lang="en")
    assert "braket 0 1" in inner_en

    inner_es = sanitize_for_tts("El producto interno ⟨0|1⟩ es cero.", lang="es")
    assert "braket 0 con 1" in inner_es


def test_author_footnote_daggers_distinguished_from_quantum_operators():
    """
    Author footnote markers (†, ‡, *) must be silently stripped, while quantum creation
    operators (a†, S†) must be spoken as 'dagger' / 'daga'.
    """
    sample_en = "Alice Smith† and Bob Jones*. The creation operator a† satisfies [a, a†] = 1."
    res_en = sanitize_for_tts(sample_en, lang="en")
    assert "Alice Smith and Bob Jones." in res_en
    assert "creation operator a dagger" in res_en

    sample_es = "Autores: Juan Pérez† y Ana Gómez*. El operador a† conmuta con a."
    res_es = sanitize_for_tts(sample_es, lang="es")
    assert "Juan Pérez y Ana Gómez." in res_es
    assert "operador a daga" in res_es


def test_absolute_value_and_markdown_tables_preserved():
    """Absolute value bars (|x| < 1) and pipe characters must NOT be misidentified as kets."""
    res = sanitize_for_tts("The domain is valid where |x| < 1 and |y| <= 5.", lang="en")
    assert "|x| < 1" in res
    assert "ket x" not in res


def test_unicode_minus_converted_to_spoken_hyphen():
    """Unicode minus (\\u2212) must be preserved as hyphen-minus so negative eigenvalues are not flipped."""
    res_en = sanitize_for_tts("Eigenvalues are +1/2 and −1/2 with lowering operator S−.", lang="en")
    assert "-1/2" in res_en
    assert "S-" in res_en


def test_pacs_and_classification_codes():
    """Technical classification codes (PACS, MSC) must be smoothed into friendly spoken placeholders."""
    res_es = sanitize_for_tts("PACS numbers: 03.65.Ta, 42.50.Pq, 85.25.Cp. Resumen del trabajo.", lang="es")
    assert "código PACS" in res_es
    assert "03.65.Ta" not in res_es

    res_en = sanitize_for_tts("PACS numbers: 03.65.Ta, 42.50.Pq. Abstract.", lang="en")
    assert "PACS code" in res_en


def test_postfixed_latex_umlauts_and_accents():
    """Combining or postfixed diacritics (u¨, o¨, a¨, e´) from TeX Type 1 fonts must form valid Unicode accents."""
    raw = "The institut fu¨r Festko¨rperphysik at Universita¨t examined Scho¨n and cre´dito."
    normalized = normalize_latex_accents(raw)
    assert "für" in normalized
    assert "Festkörperphysik" in normalized
    assert "Universität" in normalized
    assert "Schön" in normalized
    assert "crédito" in normalized


def test_publisher_download_cover_detection():
    """Publisher injected cover sheets must be detected while genuine manuscript pages are preserved."""
    generic_cover = (
        "This content has been downloaded from AcademicPress.\n"
        "Please scroll down to see the full text.\n"
        "Download details: IP Address: 192.168.1.1\n"
        "Terms and conditions apply.\n"
        "You may also be interested in other articles."
    )
    assert _is_publisher_download_cover(generic_cover) is True

    # Manuscript page with abstract must NEVER be marked as cover
    genuine_page = (
        "This content has been downloaded from AcademicPress.\n"
        "Abstract.\n"
        "We present a theoretical analysis of coupled quantum oscillators.\n"
        "1. Introduction\n"
        "Quantum computing relies on coherent states."
    )
    assert _is_publisher_download_cover(genuine_page) is False


def test_headings_filtering_false_positives():
    """Captions, author initials, TOC page numbers, and math fragments must not be detected as section headings."""
    candidates = [
        "1. Introduction",
        "FIG. 1. Schematic layout of the apparatus.",
        "Table 2. Measured parameters and decay rates.",
        "A. J. Smith and B. K. Doe",
        "I. Introduction 357",
        "II. Theoretical Model 359",
        "2. Theoretical Model",
        "Conclusions",
    ]
    detected = detect_headings(candidates)
    titles = [h[1] for h in detected]
    assert "1. Introduction" in titles
    assert "2. Theoretical Model" in titles
    assert "Conclusions" in titles

    # Captions, author lines, and TOC page references must be excluded
    assert not any("FIG." in t for t in titles)
    assert not any("Table" in t for t in titles)
    assert not any("Smith" in t for t in titles)
    assert not any("357" in t for t in titles)


def test_researchgate_cover_detection():
    """ResearchGate automated repository cover pages must be detected."""
    rg_cover = (
        "See discussions, stats, and author profiles for this publication at: "
        "https://www.researchgate.net/publication/99999999\n"
        "50 PUBLICATIONS 100 CITATIONS\n"
        "SEE PROFILE\n"
        "All content following this page was uploaded by Author on 01 Jan 2020.\n"
        "The user has requested enhancement of the downloaded file."
    )
    assert _is_publisher_download_cover(rg_cover) is True


def test_tex_cmmi_braket_font_artifacts():
    """TeX Computer Modern math font artifacts (|...i and h...|) must be verbalized as kets and bras."""
    res_en = sanitize_for_tts("State |ψi = c_g |gi + c_e |ei with transition element he|H_I|gi.", lang="en")
    assert "ket psi" in res_en
    assert "ket g" in res_en
    assert "ket e" in res_en
    assert "bra e" in res_en

    res_es = sanitize_for_tts("El estado fundamental es |gi y el excitado es |ei.", lang="es")
    assert "ket g" in res_es
    assert "ket e" in res_es


def test_arxiv_preprint_verbalization():
    """arXiv repository metadata headers must be verbalized smoothly."""
    res_en = sanitize_for_tts("arXiv:2021.12345v1 [quant-ph] 10 Jan 2021. Model analysis.", lang="en")
    assert "arXiv preprint" in res_en
    assert "2021.12345" not in res_en

    res_es = sanitize_for_tts("arXiv:2021.12345v1 [quant-ph] 10 Jan 2021. Análisis del modelo.", lang="es")
    assert "prepublicación arXiv" in res_es
    assert "2021.12345" not in res_es


def test_numbered_affiliation_and_math_heading_exclusion():
    """Numbered academic affiliations and isolated math expressions must not become chapter headings."""
    candidates = [
        "1 Department of Physics, National University of Science",
        "2 Institute for Advanced Studies, Faculty of Mathematics",
        "1. Introduction",
        "R ), (4)",
        "Z ∞",
        "0 H−",
        "EXPERIMENTAL RESULTS",
    ]
    detected = detect_headings(candidates)
    titles = [h[1] for h in detected]
    assert "1. Introduction" in titles
    assert "EXPERIMENTAL RESULTS" in titles

    # Affiliations and math fragments must be excluded
    assert not any("Department" in t for t in titles)
    assert not any("Institute" in t for t in titles)
    assert not any("R )," in t for t in titles)
    assert not any("Z ∞" in t for t in titles)
    assert not any("0 H" in t for t in titles)


def test_copyright_year_verbalization():
    """Copyright notices with degree OCR artifacts (°c 2001) must be verbalized as copyright."""
    res_en = sanitize_for_tts("Part 1, March 2001 °c 2001 Physical Society.", lang="en")
    assert "copyright 2001" in res_en

    res_es = sanitize_for_tts("Edición especial © 2020 Sociedad Científica.", lang="es")
    assert "copyright 2020" in res_es


def test_creation_operator_hat_a_dagger_verbalization():
    """Creation operator \\hat{a}^\\dagger and extracted artifacts (â†, â† â, aˆ†, a^†) must be spoken cleanly."""
    # LaTeX macro
    res_en1 = sanitize_for_tts(r"The number operator is \hat{a}^\dagger\hat{a}.", lang="en")
    assert "a dagger" in res_en1
    assert "dagger a" in res_en1

    res_es1 = sanitize_for_tts(r"El operador de número es \hat{a}^\dagger\hat{a}.", lang="es")
    assert "a daga" in res_es1
    assert "daga a" in res_es1

    # Extracted â† and â† â
    res_en2 = sanitize_for_tts("The mode operators are â† and â, giving â† â.", lang="en")
    assert "a dagger" in res_en2
    assert "dagger and a" in res_en2
    assert "a dagger a" in res_en2

    res_es2 = sanitize_for_tts("Los operadores son â† y â, dando â† â.", lang="es")
    assert "a daga" in res_es2
    assert "daga y a" in res_es2
    assert "a daga a" in res_es2

    # Hats and caret variants: aˆ†, ˆa†, a^†, b̂†, ĉ†
    res_en3 = sanitize_for_tts("Fermionic modes b̂† and cˆ† satisfy anticommutation.", lang="en")
    assert "b dagger" in res_en3
    assert "c dagger" in res_en3


def test_jaynes_cummings_hamiltonian_spoken():
    """The Jaynes-Cummings Hamiltonian with operators and Pauli ladder transitions must be spoken fluently."""
    text_en = (
        "The Hamiltonian (15.6) can then be written as "
        "H^ = ωâ† â + ωAσ^z - g(âσ^+ + a† σ^) (20.1) "
        "where the coupling constant g is the dipole interaction."
    )
    res_en = sanitize_for_tts(text_en, lang="en")
    assert "omega a dagger a" in res_en
    assert "omega A sigma z" in res_en
    assert "a sigma plus" in res_en
    assert "a dagger sigma" in res_en

    text_es = (
        "El hamiltoniano se escribe como "
        "H^ = ωâ† â + ωAσ^z - g(âσ^+ + a† σ^) (20.1) "
        "donde la constante de acoplamiento g representa la interacción."
    )
    res_es = sanitize_for_tts(text_es, lang="es")
    assert "omega a daga a" in res_es
    assert "omega A sigma z" in res_es
    assert "a sigma más" in res_es
    assert "a daga sigma" in res_es


def test_tofu_boxes_and_assembly_delimiters_stripped():
    """Matrix assembly bracket pieces and tofu boxes (▯, □, \\ufffd) must be stripped from normalized text."""
    matrix_raw = "▯ |n + 1-g |n-e ▯ ▯ = ▯  (n + 1)ω − 1 2ωA  ▯"
    cleaned, _ = normalize_text(matrix_raw)
    assert "▯" not in cleaned
    assert "" not in cleaned
    assert "" not in cleaned
    assert "\ufffd" not in cleaned


def test_bullet_point_not_merged_with_following_section_in_unwrap():
    """A bullet point item must never absorb the subsequent section heading or narrative paragraph."""
    raw_pdf = (
        "Lecture 20: Cavity QED — the Jaynes–Cummings model\n\n"
        "• Jaynes–Cummings Hamiltonian, dressed states\n"
        "• Collapse and revival of atomic populations\n\n"
        "Jaynes–Cummings Hamiltonian, dressed states: We now turn away from the atom in "
        "free space and consider an atom in a high-quality resonator."
    )
    unwrapped = unwrap_pdf_text(raw_pdf)
    paragraphs = [p.strip() for p in unwrapped.split("\n\n") if p.strip()]

    # Bullet must be in its own paragraph/line, not concatenated with Jaynes-Cummings...
    bullet_found = any("• Collapse and revival of atomic populations" in p for p in paragraphs)
    assert bullet_found
    for p in paragraphs:
        if "• Collapse and revival of atomic populations" in p:
            assert "We now turn away" not in p


def test_dirac_bra_kets_with_minus_and_commas():
    """Bra-ket quantum states with minus, plus-minus, and commas (|Ψ−⟩, |n, ±⟩, |n + 1, g⟩) must be verbalized."""
    res_en = sanitize_for_tts("States |Ψ−⟩ and |n, ±⟩ combine into |n + 1, g⟩ and |n, e⟩.", lang="en")
    assert "ket Psi" in res_en
    assert "ket n" in res_en
    assert "ket n + 1, g" in res_en
    assert "ket n, e" in res_en

    res_es = sanitize_for_tts("Los estados |Ψ−⟩ y |n, ±⟩ forman la base.", lang="es")
    assert "ket Psi" in res_es
    assert "ket n" in res_es


def test_schroedinger_prefixed_diaeresis_spoken():
    """Prefixed TeX diaeresis in names (Schr¨odinger) must be verbalized as Schrödinger."""
    res_en = sanitize_for_tts("This is an entangled state known as Schr¨odinger cat state.", lang="en")
    assert "Schrödinger" in res_en

    res_es = sanitize_for_tts("Este estado se conoce como el gato de Schr¨odinger.", lang="es")
    assert "Schrödinger" in res_es


def test_academic_metadata_unmerging_title_author_affil_abstract():
    """Title, Author line, Affiliation, Received/Published dates, and Abstract must each be in separate paragraphs."""
    raw_pdf_text = (
        "PHYSICAL REVIEW A 999, 000001 (2020)\n"
        "Synthetic Jaynes-Cummings lattice model\n"
        "Jan-Erik Doe,* Mei-Lin Roe,† and Karl-Otto Poe‡\n"
        "Key Laboratory of Example Wave Physics of Ministry of Education,\n"
        "Key Laboratory for Example Materials and Devices of Example Province,\n"
        "Department of Physics, Example Normal University, Springfield 410081, China\n"
        "(Received 3 March 2019; revised manuscript received 14 January 2020; published 28 April 2020)\n"
        "We propose a simple scheme to study a driven Jaynes-Cummings lattice by periodically\n"
        "tuning the transition frequencies of the qubit and the cavity mode.\n"
        "DOI: 10.5555/PhysRevA.999.000001\n\n"
        "I. INTRODUCTION\n\n"
        "The strong-coupling regime offers a useful testbed for light-matter interactions."
    )
    unwrapped = unwrap_pdf_text(raw_pdf_text)
    paragraphs = [p.strip() for p in unwrapped.split("\n\n") if p.strip()]

    # Verify Title is in its own paragraph
    title_p = [p for p in paragraphs if "Synthetic Jaynes-Cummings lattice model" in p]
    assert len(title_p) == 1
    assert "Jan-Erik Doe" not in title_p[0]
    assert "PHYSICAL REVIEW" not in title_p[0]

    # Verify Authors are in their own paragraph
    author_p = [p for p in paragraphs if "Jan-Erik Doe" in p]
    assert len(author_p) == 1
    assert "Key Laboratory" not in author_p[0]
    assert "Ultrastrong" not in author_p[0]

    # Verify Affiliations are together in their own paragraph
    affil_p = [p for p in paragraphs if "Key Laboratory of Example Wave Physics" in p]
    assert len(affil_p) == 1
    assert "Example Normal University" in affil_p[0]
    assert "Received" not in affil_p[0]

    # Verify Received / Published is in its own paragraph
    pub_p = [p for p in paragraphs if "Received 3 March 2019" in p]
    assert len(pub_p) == 1
    assert "We propose" not in pub_p[0]

    # Verify Abstract starts in its own paragraph
    abstract_p = [p for p in paragraphs if "We propose a simple scheme" in p]
    assert len(abstract_p) == 1
    assert "Received" not in abstract_p[0]


def test_journal_headers_and_dois_excluded_from_headings():
    """Journal publication banners, DOIs, and PACS numbers must not be recognized as chapter headings."""
    candidates = [
        "PHYSICAL REVIEW A 999, 000001 (2020)",
        "Eur.Phys.J.SpecialTopics 203,163-183(2012)",
        "THE EUROPEAN PHYSICAL JOURNAL SPECIAL TOPICS",
        "DOI: 10.5555/PhysRevA.999.000001",
        "PACS numbers: 73.21.La, 42.50.Pq",
        "arXiv:0101.00001v3 [quant-ph] 13 Jan 2017",
        "I. INTRODUCTION",
        "II. THE MODEL",
    ]
    detected = detect_headings(candidates)
    titles = [h[1] for h in detected]
    assert "I. INTRODUCTION" in titles
    assert "II. THE MODEL" in titles

    assert not any("PHYSICAL REVIEW" in t for t in titles)
    assert not any("SpecialTopics" in t for t in titles)
    assert not any("EUROPEAN PHYSICAL" in t for t in titles)
    assert not any("DOI:" in t for t in titles)
    assert not any("PACS" in t for t in titles)
    assert not any("arXiv:" in t for t in titles)


def test_email_footnote_isolated_and_unmerged():
    """Author email footnote lines must be isolated into their own paragraphs without merging into text."""
    raw = (
        "Ana N. Author\n"
        "Department of Physics, Example University, P.O. Private Bag, Exampletown, Kenya\n"
        "e-mail: author@univ-a.example ; author@univ-b.example\n"
        "20 February 2021\n\n"
        "This note answers a question that stayed open for years."
    )
    unwrapped = unwrap_pdf_text(raw)
    paragraphs = [p.strip() for p in unwrapped.split("\n\n") if p.strip()]

    email_p = [p for p in paragraphs if "author@univ-a.example" in p]
    assert len(email_p) == 1
    assert "This note answers" not in email_p[0]
    assert "Department of Physics" not in email_p[0]


def test_reduced_planck_constant_hbar_normalized_and_spoken():
    """Reduced Planck constant variations (\\bar{h}, ¯h, h¯, \\hbar) must normalize to ħ and be pronounced."""
    text_raw = "El Hamiltoniano es HR = ¯hω a† a + ¯hω0 sz + \\bar{h}g(a + a†)(s- + s+)."
    cleaned, _ = normalize_text(text_raw)
    assert "¯h" not in cleaned
    assert "\\bar{h}" not in cleaned
    assert "ħω" in cleaned

    res_es = sanitize_for_tts(cleaned, lang="es")
    assert "h barra" in res_es

    res_en = sanitize_for_tts("Energy E = ¯hω.", lang="en")
    assert "h-bar" in res_en


def test_operator_variable_half_fractions_spoken():
    """Variable fractions like Ω/2 σ_z or ω0 / 2 must be spoken as 'sobre 2' (ES) or 'over 2' (EN)."""
    text = "HQRM = ωa† a + Ω 2 σz + gσx(a† + a)"
    cleaned, _ = normalize_text(text)
    assert "Ω / 2" in cleaned or "Ω / 2" in cleaned or "/ 2" in cleaned

    res_es = sanitize_for_tts(cleaned, lang="es")
    assert "Omega sobre 2" in res_es or "omega sobre 2" in res_es

    res_en = sanitize_for_tts(cleaned, lang="en")
    assert "Omega over 2" in res_en or "omega over 2" in res_en


def test_creation_operator_hat_variants_with_indices():
    """Creation operator variants with subscripts (\\hat{a}_k^\\dagger, ˆa†, a † a) must speak cleanly."""
    res_en = sanitize_for_tts(r"Operators are \hat{a}_k^\dagger and \hat{a}^\dagger_k with mode ˆa†ˆa and isolated a † a.", lang="en")
    assert "a k dagger" in res_en or "a dagger k" in res_en
    assert "a dagger a" in res_en
    assert "ˆ" not in res_en

    res_es = sanitize_for_tts("Operadores ˆa† y â con acoplamiento a † a.", lang="es")
    assert "a daga" in res_es
    assert "a daga a" in res_es
    assert "ˆ" not in res_es


def test_detached_accents_inside_words_recombined():
    """Detached accents inside French or Spanish words (Boit ´e, Mat ´eriaux) must be recombined into Unicode."""
    raw = "Alexandre Le Boit ´e y Laboratoire Mat ´eriaux et Ph ´enom`enes"
    healed = normalize_latex_accents(raw)
    assert "Boité" in healed
    assert "Matériaux" in healed
    assert "Phénomènes" in healed


def test_physics_relations_and_tensor_products_bilingual():
    """Physics relations (≪, ≫, ≃, ∼, ⊗, ⊕) must be spoken clearly without being silenced."""
    text_es = "Se cumple E ≪ ω, g ≫ Δ, con energía E ≃ E0 del orden de ∼ 1 eV y base H ⊗ H."
    res_es = sanitize_for_tts(text_es, lang="es")
    assert "mucho menor que" in res_es
    assert "mucho mayor que" in res_es
    assert "aproximadamente igual a" in res_es
    assert "del orden de" in res_es
    assert "producto tensorial" in res_es

    text_en = "Holds when E ≪ ω, g ≫ Δ, with E ≃ E0 of ∼ 1 eV and H ⊗ H."
    res_en = sanitize_for_tts(text_en, lang="en")
    assert "much less than" in res_en
    assert "much greater than" in res_en
    assert "approximately equal to" in res_en
    assert "of the order of" in res_en
    assert "tensor product" in res_en


def test_spin_state_kets_and_arrow_notations():
    """Spin arrows (↑, ↓) inside kets (|↑⟩, |↓⟩, | ↑, 0⟩) must be verbalized gracefully."""
    res_es = sanitize_for_tts("Base de espín |↑⟩ y |↓⟩ con estado acoplado | ↑, 0⟩ y |↓,N⟩.", lang="es")
    assert "ket arriba" in res_es
    assert "ket abajo" in res_es

    res_en = sanitize_for_tts("Spin states |↑⟩ and |↓⟩ with | ↑, 0⟩ and |↓,N⟩.", lang="en")
    assert "ket up" in res_en
    assert "ket down" in res_en


def test_ket_equations_and_parentheses_in_states():
    """Kets with parentheses |n(ω±)⟩ and equations |Ψ±n>=0 must be recognized."""
    res = sanitize_for_tts("Estados |n(ω ± ) > y ecuación |Ψ ± n >= 0.", lang="es")
    assert "ket n( omega mas o menos )" in res
    assert "ket Psi mas o menos n" in res
    assert "= 0" in res

    # Inner products with parentheses
    res_inner = sanitize_for_tts("El solapamiento < n (ω )|n(ω ± ) > no es nulo.", lang="es")
    assert "braket n ( omega ) con n( omega mas o menos )" in res_inner


def test_spin_ladder_operators_verbalization():
    """Spin ladder operators (s+, s-, s±, S_+, S_-, s ±) must be verbalized as plus/minus."""
    res_es = sanitize_for_tts("Operadores de espín s−, s+, s±, S_+ y término s ± . (7)", lang="es")
    assert "s menos" in res_es
    assert "s más" in res_es
    assert "s mas o menos" in res_es
    assert "S más" in res_es

    res_en = sanitize_for_tts("Spin ladder operators s−, s+, s± and S_+.", lang="en")
    assert "s minus" in res_en
    assert "s plus" in res_en
    assert "s plus or minus" in res_en
    assert "S plus" in res_en


def test_postscript_type1_font_glyph_leaks_normalized():
    """PostScript Type 1 glyph leaks (/Minus, /Delta1, /Psi1, /Sigma1is, /Delta1adds) must normalize to Greek."""
    raw = "C/Sigma1is total and /Delta1the gap with /Phi10 flux and RF /MinusX0 with |/Psi1−⟩."
    cleaned, _ = normalize_text(raw)
    assert "/Sigma1" not in cleaned
    assert "/Delta1" not in cleaned
    assert "/Phi1" not in cleaned
    assert "/Minus" not in cleaned
    assert "Σ is" in cleaned
    assert "Δ the" in cleaned
    assert "Φ0" in cleaned
    assert "|Ψ−⟩" in cleaned


def test_spanish_accent_stopword_guard():
    """Function words before detached accents (el ´ atomo, de ´ optica) must NOT be glued into single words."""
    raw = "En el ´ atomo y de ´ optica cu ´antica"
    res = normalize_latex_accents(raw)
    assert "el átomo" in res
    assert "elátomo" not in res
    assert "de óptica" in res
    assert "deóptica" not in res


def test_digital_book_repository_footers_stripped():
    """Digital book repository footers (www.lectulandia.com - Página 25, epublibre) must be stripped."""
    raw = (
        "disfrazando el constante horror con un abrigo\n"
        "www.lectulandia.com - Página 25\n\n"
        "Alabeada por los vientos\n"
        "www.epublibre.org - Página 10 de 100\n"
    )
    unwrapped = unwrap_pdf_text(raw)
    assert "lectulandia" not in unwrapped
    assert "epublibre" not in unwrapped
    assert "Página 25" not in unwrapped
    assert "disfrazando el constante horror con un abrigo" in unwrapped


def test_embedded_print_pagination_and_orphaned_punctuation():
    """Embedded book pagination marks ([24], [140]) and orphaned punctuation must be healed cleanly."""
    raw = (
        "O un boceto a pluma botánico\n"
        "[27]\n"
        ".\n"
        "Alabeada por los vientos,\n"
        "tormento de las empulgueras: un alma sujeta con arrojo\n"
        "[140]\n"
        ",\n"
        "un caballo blanco ahogado"
    )
    unwrapped = unwrap_pdf_text(raw)
    assert "[27]" not in unwrapped
    assert "[140]" not in unwrapped
    assert "O un boceto a pluma botánico." in unwrapped
    assert "un alma sujeta con arrojo," in unwrapped


def test_epistolary_novel_headings_and_literary_divisions():
    """Epistolary letter dates (4 de mayo de 1771) and literary divisions (Libro Primero, Acto I) must be detected."""
    paras = [
        "Libro Primero",
        "4 de mayo de 1771",
        "¡Qué alivio haber dejado la ciudad! ¿Qué pide el ánimo?",
        "26 de mayo",
        "Ya conoces mi pequeño valle; allí me he quedado.",
        "El editor al lector",
        "He juntado con paciencia cuanto supe de mi amigo.",
        "5. HISTORIA DE UNA BAÑERA",
    ]
    headings = detect_headings(paras)
    heading_titles = [h[1] for h in headings]
    assert "Libro Primero" in heading_titles
    assert "4 de mayo de 1771" in heading_titles
    assert "26 de mayo" in heading_titles
    assert "El editor al lector" in heading_titles
    assert "5. HISTORIA DE UNA BAÑERA" in heading_titles


def test_spanish_dialogue_hyphen_and_incise_normalization():
    """Spanish narrative dialogue hyphens and incises must convert into natural speech phrasing."""
    sample = "-Nadie quiso escucharle -me contó-, y no abrían sus mensajes;"
    sanitized = sanitize_for_tts(sample, lang="es")
    assert "Nadie quiso escucharle, me contó, y no abrían sus mensajes;" in sanitized


def test_anonymized_censored_names_in_literature():
    """18th/19th century censored names (conde de M***, ciudad de W***) must not speak asterisks."""
    sample = "El difunto conde de M*** fue a la ciudad de W*** en 1771."
    sanitized = sanitize_for_tts(sample, lang="es")
    assert "conde de M" in sanitized
    assert "ciudad de W" in sanitized
    assert "asterisco" not in sanitized
    assert "*" not in sanitized


def test_tab_character_normalization_between_words():
    """Tabs between words in digital books must normalize to standard single spaces."""
    raw = "La\tcámara\toscura\tdel\tojo\tregistra\tlas\tparedes\tpintadas,"
    cleaned, _ = normalize_text(raw)
    assert "\t" not in cleaned
    assert "La cámara oscura del ojo registra las paredes pintadas," in cleaned


def test_endnote_return_symbols_stripped():
    """Hyperlink back-arrows (<<, >>) in endnotes must be stripped."""
    sample = "Color sinónimo de celoso. (N. del T.) <<"
    sanitized = sanitize_for_tts(sample, lang="es")
    assert "<<" not in sanitized
    assert "menor que" not in sanitized


def test_postscript_hex_g_decoding():
    """Hexadecimal-encoded figure labels and Dirac states (/G41/G6D..., /G7C/G65/GF1) must decode properly."""
    raw = "/G41/G6D/G70/G6C/G69/G74/G75/G64/G65 /G46/G72/G65/G71/G75/G65/G6E/G63/G79/G20/G28/G6B/G48/G7A/G29 and state /G7C/G65/GF1."
    cleaned, _ = normalize_text(raw)
    assert "Amplitude Frequency (kHz)" in cleaned
    assert "|e⟩" in cleaned

    sanitized = sanitize_for_tts(cleaned, lang="es")
    assert "ket e" in sanitized
    assert "/G" not in sanitized


def test_winansi_shifted_math_operators():
    """APS and Rev. Mod. Phys. WinAnsi shifted characters (ð -> '(', Þ -> ')', þ -> '+', ¼ -> '=') must normalize."""
    raw = "ˆH0 ¼ ℏω â† â þ ℏΩ b† b. ð18Þ\nω(x) ≈ ω0 þ x ∂ω/∂x þ/C1/C1/C1 ."
    cleaned, _ = normalize_text(raw)
    assert "H0 = ℏω" in cleaned
    assert "+ ℏΩ" in cleaned
    assert "(18)" in cleaned
    assert "+..." in cleaned or "+ ..." in cleaned

    sanitized = sanitize_for_tts(cleaned, lang="es")
    assert "h barra" in sanitized
    assert "a daga a" in sanitized
    assert "b daga b" in sanitized
    assert "ð" not in sanitized
    assert "Þ" not in sanitized
    assert "þ" not in sanitized
    assert "¼" not in sanitized


def test_mathematical_pi_adobe_glyphs():
    """MathematicalPi font glyph identifiers (/H20849 -> '(', /H6036 -> 'ħ', /H9024 -> 'Δ') must normalize."""
    raw = (
        "electrodynamics /H20849CQED/H20850 differs from Eq. /H208491/H20850\n"
        "H = 1 2 /H6036/H9024/H9268ˆx + /H6036/H9261/H9268ˆz(aˆ† + aˆ)+ /H6036/H92750aˆ†aˆ. /H208491/H20850\n"
        "state /H20841N−/H20856 and limit /H9024/ /H92750 /H33355 1."
    )
    cleaned, _ = normalize_text(raw)
    assert "(CQED)" in cleaned
    assert "Eq. (1)" in cleaned
    assert "ħΔσˆx" in cleaned
    assert "ħgσˆz" in cleaned
    assert "|N−⟩" in cleaned
    assert "≪ 1" in cleaned
    assert "/H" not in cleaned

    sanitized = sanitize_for_tts(cleaned, lang="es")
    assert "h barra" in sanitized
    assert "delta" in sanitized.lower()
    assert "sigma" in sanitized.lower()
    assert "ket n" in sanitized.lower()


def test_detached_accents_on_letter_y():
    """Detached accents on letter y (Drobn` y, Stránsk` y) must heal to ý."""
    raw = "V. Bužek, G. Drobn` y, M. Kim, G. Adam, and P. Stránsk` y."
    cleaned, _ = normalize_text(raw)
    assert "Drobný" in cleaned
    assert "Stránský" in cleaned


def test_math_subtractions_not_corrupted_by_incises():
    """Mathematical subtractions (e.g. 'Calculamos a - b - c') must never be converted to commas."""
    math_sample = "Calculamos a - b - c para la diferencia."
    sanitized_math = sanitize_for_tts(math_sample, lang="es")
    assert "a menos b menos c" in sanitized_math or "a - b - c" in sanitized_math
    assert "a, b, c" not in sanitized_math

    lit_sample = "Machine learning - which is evolving rapidly - requires data."
    sanitized_lit = sanitize_for_tts(lit_sample, lang="en")
    assert "Machine learning, which is evolving rapidly, requires data." in sanitized_lit

    dialogue_sample = "-Nadie quiso escucharle -me contó-, y no abrían sus mensajes;"
    sanitized_dia = sanitize_for_tts(dialogue_sample, lang="es")
    assert "Nadie quiso escucharle, me contó, y no abrían sus mensajes;" in sanitized_dia


def test_culinary_recipes_and_measurements_preserve_fractions():
    """Mixed numbers and measurement units (1 ¼ cups, 3 ¼ tbsp) must normalize to fractions, never '='."""
    recipe = "Add 1 ¼ cups of sugar, 3 ¼ tablespoons of salt, and ¼ teaspoon of cinnamon."
    cleaned, _ = normalize_text(recipe)
    assert "1 1/4 cups" in cleaned
    assert "3 1/4 tablespoons" in cleaned
    assert "1/4 teaspoon" in cleaned
    assert "=" not in cleaned


def test_urls_and_viral_acronyms_immune_to_glyph_rules():
    """URLs with /G20 or /H1 and viral acronyms (/H1N1) must not be corrupted by PostScript rules."""
    sample = "See https://github.com/Google/G20 and https://doi.org/10.1016/H1 for the /H1N1 virus with Eq. /H208491/H20850."
    cleaned, _ = normalize_text(sample)
    assert "https://github.com/Google/G20" in cleaned
    assert "https://doi.org/10.1016/H1" in cleaned
    assert "/H1N1" in cleaned
    assert "Eq. (1)" in cleaned


def test_nordic_languages_immune_to_aps_font_shifts():
    """Icelandic/Faroese words (Það, þú) must not be converted by APS formula rules."""
    nordic = "Það er gott að læra og þú veist það."
    cleaned, _ = normalize_text(nordic)
    assert "Það" in cleaned
    assert "þú" in cleaned
    assert ")a(" not in cleaned
    assert "+ú" not in cleaned

    # While paired APS formula delimiters ð...Þ and spaced þ are converted
    aps = "ˆH0 ¼ ℏω â† â þ ℏΩ b† b. ð18Þ"
    cleaned_aps, _ = normalize_text(aps)
    assert "H0 = ℏω" in cleaned_aps
    assert "+ ℏΩ" in cleaned_aps
    assert "(18)" in cleaned_aps

def test_vector_calculus_verbalization_electrodynamics():
    """Vector calculus operators (divergence, curl, Laplacian, partials) must be verbalized naturally."""
    # Spanish verbalization
    em_es = "Las ecuaciones de Maxwell son ∇ · E = ρ/ε0 y ∇ × B = μ0 J + μ0 ε0 ∂/∂t E, con laplaciano ∇² V = -ρ/ε0."
    sanitized_es = sanitize_for_tts(em_es, lang="es")
    assert "divergencia de E" in sanitized_es
    assert "rotacional de B" in sanitized_es
    assert "laplaciano de V" in sanitized_es
    assert "parcial respecto a t" in sanitized_es

    # English verbalization
    em_en = "Maxwell's equations are ∇ · B = 0 and ∇ × E = -∂/∂t B, with ∇² A = -μ0 J."
    sanitized_en = sanitize_for_tts(em_en, lang="en")
    assert "divergence of B" in sanitized_en
    assert "curl of E" in sanitized_en
    assert "Laplacian of A" in sanitized_en
    assert "partial with respect to t" in sanitized_en


def test_glued_hat_operator_and_comma_spacing_separation():
    """Glued hat operators (ˆnand) and commas without trailing spaces (LQU,uA) must be separated cleanly."""
    raw = "Π =σ z⊗(−1) ˆnand the driving is parity-odd, forcing the driven LQU,uA(ω), value,u (0) A ."
    cleaned, _ = normalize_text(raw)
    assert "n and" in cleaned
    assert "LQU, uA" in cleaned
    assert "value, u" in cleaned

    sanitized = sanitize_for_tts(raw, lang="en")
    assert "n and" in sanitized
    assert "LQU, uA" in sanitized
    assert "value, u" in sanitized


def test_parenthetical_negative_numbers_verbalization():
    """Negative numbers or variables in parentheses must keep their minus sign in speech."""
    en_raw = "Values are (-1), (-5) and (-k)."
    san_en = sanitize_for_tts(en_raw, lang="en")
    assert "(minus 1)" in san_en
    assert "(minus 5)" in san_en
    assert "(minus k)" in san_en

    es_raw = "Los valores son (-1), (-5) y (-k)."
    san_es = sanitize_for_tts(es_raw, lang="es")
    assert "(menos 1)" in san_es
    assert "(menos 5)" in san_es
    assert "(menos k)" in san_es


def test_mathtype_control_character_leaks_normalized():
    """
    MathType / Type 1 unmapped glyph control bytes (\\x04, \\x06, \\x08, \\x0c, \\x0f, etc.)
    frequently found in academic PDFs (e.g. Physical Review, IEEE) must be restored to their
    proper Greek and mathematical symbols (Δ, Ψ, Π, Ω, ∑, ⟨, [, ]) without leaking tofu square codes.
    """
    raw_delta = "H_R = \x06/2 σ_z + g(a† σ_- + a σ_+) with \x06 = ω_0 - ω"
    cleaned_delta, _ = normalize_text(raw_delta)
    assert "Δ/2" in cleaned_delta or "Δ / 2" in cleaned_delta
    assert "Δ = ω_0" in cleaned_delta
    assert "\x06" not in cleaned_delta

    raw_psi = "The dressed state is |\x08_{n,±}⟩ with energy E_{n,±} and inner product \x04\x08_{n,±}|."
    cleaned_psi, _ = normalize_text(raw_psi)
    assert "Ψ" in cleaned_psi
    assert "⟨Ψ" in cleaned_psi or "⟨ Ψ" in cleaned_psi
    assert "\x08" not in cleaned_psi
    assert "\x04" not in cleaned_psi

    raw_omega_pi = "Rabi frequency \x0f and parity operator \x0c = σ_z ⊗ (-1)^n."
    cleaned_omega_pi, _ = normalize_text(raw_omega_pi)
    assert "Ω" in cleaned_omega_pi
    assert "Π" in cleaned_omega_pi
    assert "\x0f" not in cleaned_omega_pi
    assert "\x0c" not in cleaned_omega_pi

    # Ensure any residual control characters (\\x01, \\x02, \\x1f, etc.) are completely scrubbed
    raw_tofu = "Equation \x01\x02 E = \x06 m c^2 \x1e\x1f."
    cleaned_tofu, _ = normalize_text(raw_tofu)
    assert "E = Δ m c^2" in cleaned_tofu
    assert not any(ord(c) < 32 and c not in ("\n", "\r", "\t") for c in cleaned_tofu)


def test_mathtype_greek_tts_verbalization():
    """
    Restored MathType Greek letters (Δ, Ψ, Ω) must be verbalized seamlessly by TTS in both EN and ES.
    """
    eq = "with \x06 = ω_0 - ω and state |\x08⟩ with Rabi \x0f."
    cleaned, _ = normalize_text(eq)

    tts_en = sanitize_for_tts(cleaned, lang="en")
    assert "Delta" in tts_en
    assert "Psi" in tts_en
    assert "Omega" in tts_en

    tts_es = sanitize_for_tts(cleaned, lang="es")
    assert "Delta" in tts_es
    assert "Psi" in tts_es
    assert "Omega" in tts_es


def test_file_extensions_prosody_verbalization():
    """File extensions in text must be verbalized with natural prosodic pauses."""
    text_en = "This is a plan, not an execution - nothing of the actual Paper.tex has yet been touched."
    san_en = sanitize_for_tts(text_en, lang="en")
    assert "Paper dot tex," in san_en
    assert "execution, nothing" in san_en

    # Punctuation at end of sentence
    end_en = "Please review the updated Paper.tex."
    assert "Paper dot tex." in sanitize_for_tts(end_en, lang="en")

    # Spanish file extension
    text_es = "El archivo informe.pdf fue analizado por el equipo."
    san_es = sanitize_for_tts(text_es, lang="es")
    assert "informe punto pdf," in san_es


def test_algebraic_subtraction_vs_prose_dashes():
    """Numeric and algebraic subtractions must retain 'minus' while prose dashes become pauses."""
    # Numbers
    assert "500 minus 200 = 300" in sanitize_for_tts("500 - 200 = 300", lang="en")
    assert "500 menos 200 = 300" in sanitize_for_tts("500 - 200 = 300", lang="es")
    assert "10.5 minus 3.2" in sanitize_for_tts("10.5 - 3.2", lang="en")

    # Variables
    assert "x minus y = z" in sanitize_for_tts("x - y = z", lang="en")
    assert "x menos y = z" in sanitize_for_tts("x - y = z", lang="es")
    assert "n minus 1" in sanitize_for_tts("n - 1 elements", lang="en")
    assert "1 minus x" in sanitize_for_tts("1 - x probability", lang="en")

    # Compound words without spaces must be preserved
    assert "qubit-cavity" in sanitize_for_tts("qubit-cavity coupling", lang="en")
    assert "two-level-bosonic-mode" in sanitize_for_tts("two-level-bosonic-mode bipartition", lang="en")
    assert "state-of-the-art" in sanitize_for_tts("state-of-the-art method", lang="en")


def test_latex_citations_and_relations():
    """LaTeX citations, refs, and relation macros must be stripped or spoken naturally."""
    text_cite = "rules on transitions ~\\cite{fornDiaz2016broken} and ref \\cite{lv2018, pirkkalainen2013}."
    san_cite = sanitize_for_tts(text_cite, lang="en")
    assert "cite" not in san_cite
    assert "fornDiaz" not in san_cite
    assert "rules on transitions and ref ." in san_cite

    # $H_{\rm drive}\propto(a+a^\dagger)$
    text_h = "$H_{\\rm drive}\\propto(a+a^\\dagger)$"
    san_h = sanitize_for_tts(text_h, lang="en")
    assert "Hamiltonian H drive" in san_h
    assert "proportional to" in san_h
    assert "dagger" in san_h
    assert "$" not in san_h


def test_ocr_entity_table_artifacts():
    """Broken OCR pipe entities (124;, (124s)) and @-@ tokens must be cleaned."""
    text = '- 124; - 124; "cvity frequency" 124; "bosonic@-@ mode frequency"'
    san = sanitize_for_tts(text, lang="en")
    assert "124" not in san
    assert "bosonic- mode" in san


def test_parity_operator_and_pauli_tensor_products():
    """Parity operators with Pauli matrices, tensor products, and power factors must be verbalized smoothly."""
    # Extracted PDF with space artifacts: Π =σ z⊗(−1) n
    pdf_text_en = "whenever the equilibrium Hamiltonian commutes with the parity operator Π =σ z⊗(−1) n and the driving is parity-"
    san_en = sanitize_for_tts(pdf_text_en, lang="en")
    assert "Pi = sigma z tensor product minus 1 to the n" in san_en

    # Explicit exponent in English: Π =σ z⊗(−1)^n
    exp_text_en = "with the parity operator Π =σ z⊗(−1)^n and driving"
    san_exp_en = sanitize_for_tts(exp_text_en, lang="en")
    assert "Pi = sigma z tensor product minus 1 to the n" in san_exp_en

    # LaTeX parity operator in Spanish: \Pi = \sigma_z \otimes (-1)^n
    latex_text_es = "El operador de paridad es Π = \\sigma_z \\otimes (-1)^n para un oscilador."
    san_es = sanitize_for_tts(latex_text_es, lang="es")
    assert "Pi = sigma z producto tensorial menos 1 a la n" in san_es

    # Explicit hat notation: \hat{\Pi} = \hat{\sigma}_z \otimes (-1)^{\hat{n}}
    hat_text = "\\hat{\\Pi} = \\hat{\\sigma}_z \\otimes (-1)^{\\hat{n}}"
    san_hat = sanitize_for_tts(hat_text, lang="en")
    assert "Pi = sigma z tensor product minus 1 to the n" in san_hat




