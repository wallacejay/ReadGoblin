"""
Unit and regression tests for enhanced reader capabilities:
- English & Spanish abbreviations and sentence splitting guards
- Initialisms & acronyms (API, FBI, LLM, etc.)
- Honorific titles (Mr., Dr., St. vs Street)
- Literary dashes, unspaced em-dashes, and scene dividers
- Web URLs, emails, and DOIs
- Roman numerals for centuries and monarchs
- Solitary Roman numerals as chapter headings
"""

from __future__ import annotations

from readgoblin.speech.sanitize import (
    sanitize_abbreviations_and_titles,
    sanitize_aps_revtex_artifacts,
    sanitize_citations_and_urls,
    sanitize_for_tts,
    sanitize_hamiltonians,
    sanitize_hermitian_conjugate,
    sanitize_initialisms_and_acronyms,
    sanitize_markdown_for_tts,
    sanitize_medium_equations,
    sanitize_quantum_notation,
    sanitize_roman_numerals,
)
from readgoblin.text.normalize import detect_headings, normalize_latex_accents, split_sentences, unwrap_pdf_text


def test_split_sentences_preserves_english_abbreviations() -> None:
    """Verify sentences with Dr., St., Jr., Inc., p.m. are not falsely split."""
    text = "Mr. Smith arrived at 5 p.m. It was cold outside."
    sentences = split_sentences(text)
    assert len(sentences) == 2
    assert sentences[0] == "Mr. Smith arrived at 5 p.m."
    assert sentences[1] == "It was cold outside."

    text2 = "Dr. House and Prof. Charles visited St. Patrick on Baker St. They met Martin Luther King, Jr."
    sentences2 = split_sentences(text2)
    assert len(sentences2) == 1

    text3 = "Published by Penguin Books, Inc. The novel became a bestseller."
    sentences3 = split_sentences(text3)
    assert len(sentences3) == 2
    assert "Inc." in sentences3[0]


def test_split_sentences_preserves_parenthetical_abbreviations() -> None:
    """Verify citations and examples in parentheses like (e.g., Fig. 1) don't cause early sentence breaks."""
    text = "The effect was clear (e.g., Fig. 1). Further analysis confirmed this."
    sentences = split_sentences(text)
    assert len(sentences) == 2
    assert "(e.g., Fig. 1)." in sentences[0]


def test_initialisms_verbalization_en() -> None:
    """Verify unambiguous initialisms are spaced for letter-by-letter pronunciation in English."""
    raw = "We created an API using an LLM for TTS and UI design."
    sanitized = sanitize_initialisms_and_acronyms(raw, lang="en")
    assert "A P I" in sanitized
    assert "L L M" in sanitized
    assert "T T S" in sanitized
    assert "U I" in sanitized


def test_initialisms_verbalization_es() -> None:
    """Verify Spanish initialisms like EE.UU. and ONU expand properly."""
    raw = "La reunión en EE.UU. con la ONU abordó la IA y el PIB."
    sanitized = sanitize_initialisms_and_acronyms(raw, lang="es")
    assert "Estados Unidos" in sanitized
    assert "O N U" in sanitized
    assert "I A" in sanitized
    assert "P I B" in sanitized


def test_initialisms_guard_all_caps_title() -> None:
    """Verify ALL CAPS titles are not mutated by initialism replacement."""
    title = "HOW TO DESIGN AN API IN PYTHON"
    sanitized = sanitize_initialisms_and_acronyms(title, lang="en")
    assert sanitized == title


def test_abbreviations_and_titles_en() -> None:
    """Verify honorifics and titles expand naturally in English."""
    raw = "Dr. Watson visited Prof. Moriarty near Baker St. and met Martin Luther King, Jr."
    sanitized = sanitize_abbreviations_and_titles(raw, lang="en")
    assert "Doctor Watson" in sanitized
    assert "Professor Moriarty" in sanitized
    assert "Baker Street" in sanitized
    assert "Junior" in sanitized

    st_pat = sanitize_abbreviations_and_titles("The festival at St. Patrick Cathedral was lively.", lang="en")
    assert "Saint Patrick" in st_pat


def test_abbreviations_and_titles_es() -> None:
    """Verify Spanish honorifics expand naturally."""
    raw = "El Dr. Gómez y la Sra. Morales leyeron el cap. 3 en la pág. 45."
    sanitized = sanitize_abbreviations_and_titles(raw, lang="es")
    assert "Doctor Gómez" in sanitized
    assert "Señora Morales" in sanitized
    assert "capítulo 3" in sanitized
    assert "página 45" in sanitized


def test_literary_dashes_and_scene_dividers() -> None:
    """Verify unspaced em-dashes and double-hyphens become commas, but compound words are preserved."""
    dialogue = "He paused—slowly—and opened the door--carefully."
    sanitized = sanitize_markdown_for_tts(dialogue, lang="en")
    assert "He paused, slowly, and opened the door, carefully." == sanitized

    compound = "This is a state-of-the-art and self-consistent model."
    sanitized_compound = sanitize_markdown_for_tts(compound, lang="en")
    assert "state-of-the-art" in sanitized_compound
    assert "self-consistent" in sanitized_compound

    scene_break = "Chapter 1\n\n* * *\n\nThe next morning arrived."
    sanitized_scene = sanitize_markdown_for_tts(scene_break, lang="en")
    assert "* * *" not in sanitized_scene


def test_numeric_ranges_and_urls() -> None:
    """Verify en-dash ranges become 'to' and URLs/emails are friendly."""
    range_text = "During the years 1990–2000, pp. 15–20 were studied."
    sanitized_range = sanitize_citations_and_urls(range_text, lang="en")
    assert "1990 to 2000" in sanitized_range
    assert "15 to 20" in sanitized_range

    url_text = "Check www.nature.com and github.com/user/repo or email user@test.com."
    sanitized_url = sanitize_citations_and_urls(url_text, lang="en", speak_links=True)
    assert "link to nature dot com" in sanitized_url
    assert "link to github dot com" in sanitized_url
    assert "user at test dot com" in sanitized_url

    # Guard: code filenames like main.py or app.log must NOT become web links
    code_text = "Open main.py and read app.log."
    sanitized_code = sanitize_citations_and_urls(code_text, lang="en")
    assert "main.py" in sanitized_code
    assert "app.log" in sanitized_code
    assert "link to" not in sanitized_code


def test_doi_verbalization() -> None:
    """Verify DOIs become friendly spoken references."""
    doi_text = "Reference available at doi: 10.5555/s00000-020-0000-0."
    sanitized = sanitize_citations_and_urls(doi_text, lang="en", speak_links=True)
    assert "DOI reference" in sanitized
    assert "10.5555" not in sanitized
    skipped = sanitize_citations_and_urls(doi_text, lang="en")
    assert "DOI" not in skipped and "10.5555" not in skipped


def test_roman_numerals_centuries_and_monarchs() -> None:
    """Verify centuries and monarch Roman numerals verbalize accurately while guarding pronouns."""
    text_en = "Henry VIII and Elizabeth II ruled during century XVI."
    sanitized_en = sanitize_roman_numerals(text_en, lang="en")
    assert "Henry the Eighth" in sanitized_en
    assert "Elizabeth the Second" in sanitized_en
    assert "sixteenth century" in sanitized_en

    text_es = "Carlos V y Felipe II gobernaron en el siglo XVI."
    sanitized_es = sanitize_roman_numerals(text_es, lang="es")
    assert "Carlos quinto" in sanitized_es
    assert "Felipe segundo" in sanitized_es
    assert "siglo dieciséis" in sanitized_es

    # Pronoun guard: The word "I" must NOT become "the First"
    pronoun_text = "I believe that I saw Henry VIII."
    sanitized_pronoun = sanitize_roman_numerals(pronoun_text, lang="en")
    assert sanitized_pronoun.startswith("I believe that I saw Henry the Eighth.")


def test_detect_headings_solitary_roman_numerals() -> None:
    """Verify solitary Roman numerals are detected as chapter divisions."""
    paragraphs = [
        "I",
        "It was the best of times, it was the worst of times.",
        "II",
        "A wonderful fact to reflect upon.",
    ]
    headings = detect_headings(paragraphs)
    assert len(headings) == 2
    assert headings[0] == (0, "Chapter I")
    assert headings[1] == (2, "Chapter II")


def test_full_pipeline_sanitize_for_tts() -> None:
    """Verify integrated sanitize_for_tts handles realistic literary and technical passages seamlessly."""
    passage_en = (
        "Dr. Jekyll—hesitating for a moment—entered the laboratory. "
        "He consulted the FBI report on p. 45 regarding the 21st century API."
    )
    res_en = sanitize_for_tts(passage_en, lang="en")
    assert "Doctor Jekyll, hesitating for a moment, entered the laboratory." in res_en
    assert "F B I" in res_en
    assert "page 45" in res_en
    assert "A P I" in res_en


def test_hamiltonian_verbalization_varieties_en_and_es() -> None:
    """Verify Hamiltonians with hats, daggers, ladder signs, and indices speak fluently in EN and ES."""
    # Hats and indices in English
    res_en_0 = sanitize_hamiltonians(r"\hat{H}_0 + H_n + H_k", lang="en")
    assert "Hamiltonian H zero" in res_en_0
    assert "Hamiltonian H n" in res_en_0
    assert "Hamiltonian H k" in res_en_0

    # Spanish equivalent
    res_es_0 = sanitize_hamiltonians(r"\hat{H}_0 + H_n + H_k", lang="es")
    assert "hamiltoniano H cero" in res_es_0
    assert "hamiltoniano H n" in res_es_0
    assert "hamiltoniano H k" in res_es_0

    # Ladder signs (+, -, \pm)
    res_ladder_en = sanitize_hamiltonians(r"H_+ and H_- and H_\pm", lang="en")
    assert "Hamiltonian H plus" in res_ladder_en
    assert "Hamiltonian H minus" in res_ladder_en
    assert "Hamiltonian H plus or minus" in res_ladder_en

    res_ladder_es = sanitize_hamiltonians(r"H_+ y H_- y H_\pm", lang="es")
    assert "hamiltoniano H más" in res_ladder_es
    assert "hamiltoniano H menos" in res_ladder_es
    assert "hamiltoniano H más o menos" in res_ladder_es

    # Daggers on Hamiltonians
    res_dag_en = sanitize_hamiltonians(r"H^\dagger = H and \hat{H}_0^\dagger = H_0", lang="en")
    assert "Hamiltonian H dagger" in res_dag_en
    assert "Hamiltonian H zero dagger" in res_dag_en

    res_dag_es = sanitize_hamiltonians(r"H^\dagger = H y \hat{H}_0^\dagger = H_0", lang="es")
    assert "hamiltoniano H daga" in res_dag_es
    assert "hamiltoniano H cero daga" in res_dag_es

    # Named physics Hamiltonians (int, eff, sys, bath, SB, tot, JC, Rabi)
    named_en = sanitize_hamiltonians(r"H_int + H_eff + H_{sys} + H_B + H_{SB} + H_tot + H_JC + H_Rabi", lang="en")
    assert "interaction Hamiltonian" in named_en
    assert "effective Hamiltonian" in named_en
    assert "system Hamiltonian" in named_en
    assert "bath Hamiltonian" in named_en
    assert "system-bath Hamiltonian" in named_en
    assert "total Hamiltonian" in named_en
    assert "Jaynes-Cummings Hamiltonian" in named_en
    assert "Rabi Hamiltonian" in named_en

    named_es = sanitize_hamiltonians(r"H_int + H_eff + H_{sys} + H_B + H_{SB} + H_tot + H_JC + H_Rabi", lang="es")
    assert "hamiltoniano de interacción" in named_es
    assert "hamiltoniano efectivo" in named_es
    assert "hamiltoniano del sistema" in named_es
    assert "hamiltoniano del baño" in named_es
    assert "hamiltoniano sistema-baño" in named_es
    assert "hamiltoniano total" in named_es
    assert "hamiltoniano de Jaynes-Cummings" in named_es
    assert "hamiltoniano de Rabi" in named_es

    # Preceding 'Hamiltonian' guard: avoid stuttering 'the Hamiltonian Hamiltonian H'
    pref_en = sanitize_hamiltonians(r"The Hamiltonian \hat{H}_0 is diagonal", lang="en")
    assert "The Hamiltonian H zero is diagonal" in pref_en
    assert "Hamiltonian Hamiltonian" not in pref_en

    pref_es = sanitize_hamiltonians(r"El hamiltoniano \hat{H}_0 es diagonal", lang="es")
    assert "El hamiltoniano H cero es diagonal" in pref_es
    assert "hamiltoniano hamiltoniano" not in pref_es


def test_quantum_kets_and_dirac_macro_enhancements() -> None:
    r"""Verify LaTeX macros (\ket, \bra, \braket, \ketbra), escaped Greek letters, and Bell states."""
    # LaTeX macros: \ket and \bra
    macros_en = sanitize_quantum_notation(r"States \ket{\psi} and \bra{\phi} with \braket{\psi | \phi} and \ketbra{\psi}{\phi}.", lang="en")
    assert "ket psi" in macros_en
    assert "bra phi" in macros_en
    assert "braket psi phi" in macros_en
    assert "ket psi bra phi" in macros_en

    macros_es = sanitize_quantum_notation(r"Estados \ket{\psi} y \bra{\phi} con \braket{\psi | \phi} y \ketbra{\psi}{\phi}.", lang="es")
    assert "ket psi" in macros_es
    assert "bra fi" in macros_es
    assert "braket psi con fi" in macros_es

    # Backslashed Greek states inside standard kets: |\psi\rangle, |\alpha>
    states_en = sanitize_quantum_notation(r"Wavefunctions |\psi\rangle and |\alpha\rangle and |\uparrow\rangle and |\downarrow\rangle.", lang="en")
    assert "ket psi" in states_en
    assert "ket alpha" in states_en
    assert "ket up" in states_en
    assert "ket down" in states_en

    # Bell states with signs: |\Phi^+\rangle, |\Psi^-\rangle
    bell_en = sanitize_quantum_notation(r"Bell states |\Phi^+\rangle and |\Psi^-\rangle.", lang="en")
    assert "ket Phi plus" in bell_en
    assert "ket Psi minus" in bell_en

    bell_es = sanitize_quantum_notation(r"Estados de Bell |\Phi^+\rangle y |\Psi^-\rangle.", lang="es")
    assert "ket Fi más" in bell_es
    assert "ket Psi menos" in bell_es

    # Composite states and basis digits
    comp_en = sanitize_quantum_notation(r"State |g, 0\rangle and \ket{0} and \ket{1} and \ket{00}.", lang="en")
    assert "ket g, 0" in comp_en
    assert "ket 0" in comp_en
    assert "ket 1" in comp_en
    assert "ket 0 0" in comp_en


def test_medium_length_equations_verbalization() -> None:
    """Verify commutators, anticommutators, fractions, time derivatives, powers, and sums are read naturally."""
    # Commutators: [A, B] and Anticommutators: {A, B}
    comm_en = sanitize_medium_equations(r"Relation [a, a^\dagger] = 1 and [x, p] = i \hbar and [H, A] = 0.", lang="en")
    assert "commutator of a and a^\\dagger = 1" in comm_en
    assert "commutator of x and p = i \\hbar" in comm_en
    assert "commutator of H and A = 0" in comm_en

    comm_es = sanitize_medium_equations(r"Relación [a, a^\dagger] = 1 y [x, p] = i \hbar y [H, A] = 0.", lang="es")
    assert "conmutador de a y a^\\dagger = 1" in comm_es
    assert "conmutador de x y p = i \\hbar" in comm_es
    assert "conmutador de H y A = 0" in comm_es

    anticomm_es = sanitize_medium_equations(r"Para fermiones {c_i, c_j^\dagger} = \delta_{ij}.", lang="es")
    assert "anticonmutador de c_i y c_j^\\dagger = \\delta_{ij}" in anticomm_es

    # Fractions and time derivatives
    frac_en = sanitize_medium_equations(r"\frac{1}{2} \hbar \omega and \frac{d}{dt} |\psi\rangle and \frac{1}{\sqrt{2}}", lang="en")
    assert "one half" in frac_en
    assert "time derivative of" in frac_en
    assert "one over square root of 2" in frac_en

    frac_es = sanitize_medium_equations(r"\frac{1}{2} \hbar \omega y \frac{d}{dt} |\psi\rangle y \frac{1}{\sqrt{2}}", lang="es")
    assert "un medio" in frac_es
    assert "derivada temporal de" in frac_es
    assert "uno sobre raíz de 2" in frac_es

    # Powers and sums
    eq_en = sanitize_medium_equations(r"Formula E = m c^2 with sum \sum_{k} \hbar \omega_k.", lang="en")
    assert "c squared" in eq_en
    assert "sum over k of" in eq_en

    eq_es = sanitize_medium_equations(r"Fórmula E = m c^2 con suma \sum_{k} \hbar \omega_k.", lang="es")
    assert "c al cuadrado" in eq_es
    assert "suma sobre k de" in eq_es


def test_full_scientific_equations_not_suppressed_as_math_heavy() -> None:
    """Verify that short and medium equations are spoken through the full sanitize_for_tts pipeline."""
    # 1. Hamiltonian with hbar and Pauli matrix
    h0_en = sanitize_for_tts(r"\hat{H}_0 = \hbar \omega a^\dagger a + \frac{1}{2} \hbar \omega_0 \sigma_z", lang="en")
    assert "[equation]" not in h0_en
    assert "Hamiltonian H zero" in h0_en
    assert "h-bar omega a dagger a" in h0_en
    assert "one half" in h0_en
    assert "sigma" in h0_en

    h0_es = sanitize_for_tts(r"\hat{H}_0 = \hbar \omega a^\dagger a + \frac{1}{2} \hbar \omega_0 \sigma_z", lang="es")
    assert "[ecuación]" not in h0_es
    assert "hamiltoniano H cero" in h0_es
    assert "h barra omega a daga a" in h0_es
    assert "un medio" in h0_es
    assert "sigma" in h0_es

    # 2. Ladder Hamiltonians H+ and H- (previously triggered false positive [ecuación])
    ladder_en = sanitize_for_tts(r"H_+ = H_0 + V and H_- = H_0 - V", lang="en")
    assert "[equation]" not in ladder_en
    assert "Hamiltonian H plus" in ladder_en
    assert "Hamiltonian H minus" in ladder_en

    ladder_es = sanitize_for_tts(r"H_+ = H_0 + V y H_- = H_0 - V", lang="es")
    assert "[ecuación]" not in ladder_es
    assert "hamiltoniano H más" in ladder_es
    assert "hamiltoniano H menos" in ladder_es

    # 3. Schrödinger equation
    schrod_en = sanitize_for_tts(r"The Schrödinger equation is i \hbar \frac{d}{dt} |\psi\rangle = H |\psi\rangle.", lang="en")
    assert "[equation]" not in schrod_en
    assert "time derivative of ket psi" in schrod_en
    assert "Hamiltonian H ket psi" in schrod_en

    schrod_es = sanitize_for_tts(r"La ecuación de Schrödinger es i \hbar \frac{d}{dt} |\psi\rangle = H |\psi\rangle.", lang="es")
    assert "[ecuación]" not in schrod_es
    assert "derivada temporal de ket psi" in schrod_es
    assert "hamiltoniano H ket psi" in schrod_es

    # 4. Commutator
    comm_tts_en = sanitize_for_tts(r"The commutator satisfies [a, a^\dagger] = 1.", lang="en")
    assert "[equation]" not in comm_tts_en
    assert "commutator of a and a dagger = 1" in comm_tts_en

    comm_tts_es = sanitize_for_tts(r"El conmutador satisface [a, a^\dagger] = 1.", lang="es")
    assert "[ecuación]" not in comm_tts_es
    assert "conmutador de a y a daga = 1" in comm_tts_es


def test_hermitian_conjugate_and_honorific_safety() -> None:
    """Verify '+ h.c.' is verbalized as Hermitian conjugate while honorary titles (Dr. h.c.) remain safe."""
    # Physics expression in Spanish
    ham_es = sanitize_for_tts(r"H_{int} = g (a \sigma_+ + a^\dagger \sigma_-) + h.c.", lang="es")
    assert "más el conjugado hermítico" in ham_es
    assert "hamiltoniano de interacción" in ham_es
    assert "hamiltoniano H .c." not in ham_es

    # Physics expression in English
    ham_en = sanitize_for_tts(r"H_{int} = g (a \sigma_+ + a^\dagger \sigma_-) + h.c.", lang="en")
    assert "plus Hermitian conjugate" in ham_en
    assert "interaction Hamiltonian" in ham_en
    assert "Hamiltonian H .c." not in ham_en

    # Non-physics honorary title: must NOT be treated as a Hamiltonian!
    bio_es = sanitize_for_tts("El rector entregó el título (Dr. h.c.) al ilustre profesor.", lang="es")
    assert "hamiltoniano" not in bio_es
    assert "conjugado hermítico" not in bio_es

    bio_en = sanitize_for_tts("The fairy tales of H.C. Andersen are timeless classics.", lang="en")
    assert "Hamiltonian" not in bio_en
    assert "Hermitian conjugate" not in bio_en


def test_aps_revtex_font_artifacts_with_guard() -> None:
    """Verify APS/RevTeX font artifacts (¼, þ, ð, Þ) are translated in quantum equations but preserved in recipes/Icelandic."""
    # APS paper snippet with quantum operators
    aps_line = "ˆHint ¼ −ℏg0 ˆa† ˆað ˆb þ ˆb†Þ"
    repaired = sanitize_aps_revtex_artifacts(aps_line)
    assert "=" in repaired
    assert "+" in repaired
    assert "(" in repaired
    assert ")" in repaired
    res = sanitize_for_tts(aps_line, lang="es")
    assert "hamiltoniano H int" in res
    assert "a daga" in res
    assert "b daga" in res

    # Culinary recipe: vulgar fraction 1/4 must NEVER become equals '='!
    recipe_es = "Añadir ¼ de taza de azúcar y ½ cucharadita de sal."
    repaired_recipe = sanitize_aps_revtex_artifacts(recipe_es)
    assert repaired_recipe == recipe_es  # Guard prevented any modification
    tts_recipe = sanitize_for_tts(recipe_es, lang="es")
    assert "=" not in tts_recipe
    assert "es igual a" not in tts_recipe

    # Icelandic prose: letters eth (ð) and thorn (þ) must NOT become '(' or '+'!
    icelandic = "Hanna fór með þér og sagði að það væri gott."
    repaired_ice = sanitize_aps_revtex_artifacts(icelandic)
    assert repaired_ice == icelandic  # Guard prevented any modification


def test_projectors_and_expectation_values() -> None:
    """Verify outer products |e⟩⟨e| and expectation values ⟨a†a⟩ are spoken naturally."""
    # Projector
    proj_es = sanitize_quantum_notation(r"Operador de proyección |e⟩⟨e| y |g⟩⟨g|.", lang="es")
    assert "proyector ket e bra e" in proj_es
    assert "proyector ket g bra g" in proj_es

    proj_en = sanitize_quantum_notation(r"Projection operator |e><e|.", lang="en")
    assert "projector ket e bra e" in proj_en

    # Expectation value
    exp_es = sanitize_quantum_notation("El número promedio de fotones es ⟨ˆa† ˆa⟩.", lang="es")
    assert "valor esperado de a daga a" in exp_es

    exp_en = sanitize_quantum_notation("The mean phonon number is ⟨b†b⟩.", lang="en")
    assert "expectation value of b dagger b" in exp_en

    # Modulus squared
    mod_es = sanitize_quantum_notation(r"Con amplitud |\alpha|^2 y probabilidad |c_g|^2.", lang="es")
    assert "módulo de alfa al cuadrado" in mod_es or "modulo de alfa al cuadrado" in mod_es

    mod_en = sanitize_quantum_notation(r"With amplitude |\alpha|^2.", lang="en")
    assert "modulus of alpha squared" in mod_en


def test_newton_fluxions_and_lindblad() -> None:
    """Verify Newton fluxions (ẍ, ẋ) and Lindblad dissipation superoperators are verbalized."""
    # Second time derivative (Newton fluxion)
    flux_es = sanitize_medium_equations("Ecuación del oscilador: meff ̈x = −meff Ωm^2 x.", lang="es")
    assert "segunda derivada temporal de x" in flux_es

    flux_en = sanitize_medium_equations("Oscillator equation: m_{eff} \\ddot{x} = -m_{eff} \\Omega_m^2 x.", lang="en")
    assert "second time derivative of x" in flux_en

    # Lindblad superoperator
    lind_es = sanitize_medium_equations(r"Evolución disipativa \mathcal{D}[a]\rho.", lang="es")
    assert "disipador de Lindblad de a aplicado a rho" in lind_es

    lind_en = sanitize_medium_equations(r"Dissipative evolution \mathcal{D}[a]\rho.", lang="en")
    assert "Lindblad dissipator of a applied to rho" in lind_en


def test_annihilation_operator_and_french_safety() -> None:
    """Verify â is an annihilation operator only when isolated, never breaking French literature words."""
    # Quantum annihilation
    q_text = "[â, â†] = 1"
    res_q = sanitize_for_tts(q_text, lang="es")
    assert "conmutador de a y a daga = 1" in res_q

    # French literary words with circumflex: château, grâce, théâtre must remain untouched
    french = "Ils sont allés au château avec grâce et ont vu une pièce de théâtre."
    res_fr = sanitize_for_tts(french, lang="en")
    assert "château" in res_fr
    assert "grâce" in res_fr
    assert "théâtre" in res_fr
    assert "daga" not in res_fr
    assert "dagger" not in res_fr


def test_heavy_math_equation_number_preserved() -> None:
    """Verify that when a monstrous formula is summarized, its equation number tag is preserved."""
    heavy_es = r"\sum_{j,k} \sum_{p,q=0}^\infty \frac{(-i\eta)^p (-i\eta)^q}{p! q!} a^{\dagger p} a^q e^{i[2\omega_0 t]} (1.4)"
    res_es = sanitize_for_tts(heavy_es, lang="es")
    assert "Ecuación (1.4): [ecuación]" in res_es

    heavy_en = r"\sum_{j,k} \sum_{p,q=0}^\infty \frac{(-i\eta)^p (-i\eta)^q}{p! q!} a^{\dagger p} a^q e^{i[2\omega_0 t]} (22)"
    res_en = sanitize_for_tts(heavy_en, lang="en")
    assert "Equation (22): [equation]" in res_en


def test_latex_thesis_accents_and_subscript_reconnection() -> None:
    """Verify disconnected LaTeX accents and line-split operator subscripts from thesis PDFs are healed."""
    # Accents separated by spaces in Spanish LaTeX
    raw_accents = "Cap´ ıtulo 1. Simulaci´ on cu´ antica y energ´ etica."
    healed_accents = normalize_latex_accents(raw_accents)
    assert "Capítulo 1." in healed_accents
    assert "Simulación cuántica" in healed_accents
    assert "energética" in healed_accents

    # Dangling operator subscripts across line breaks
    raw_pdf_lines = "operadores de aniquilación ˆa†\n1ˆσ− + ˆa1ˆσ+"
    unwrapped = unwrap_pdf_text(raw_pdf_lines)
    assert "â† 1ˆσ−" in unwrapped or "â†1ˆσ−" in unwrapped or "ˆa† 1ˆσ−" in unwrapped or "ˆa†1ˆσ−" in unwrapped


