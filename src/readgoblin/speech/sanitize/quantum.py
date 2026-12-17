"""File extensions, quantum notation, Hamiltonians and related artifacts."""

from __future__ import annotations

import re
from readgoblin.speech.sanitize.text_basics import (
    _COMMON_EXTENSIONS,
)



def sanitize_file_extensions(text: str, lang: str = "es") -> str:
    """
    Verbalize common file extensions in document prose with smooth prosodic pauses.

    Purpose:
        Transforms 'Paper.tex' -> 'Paper dot tex, ' (or 'Paper punto tex, ' in Spanish),
        preventing neural TTS duration predictor saturation when long unpunctuated clauses
        contain plosive alveolar clusters followed by sentence closures.

    Usage:
        spoken = sanitize_file_extensions("Checked Paper.tex before commit", lang="en")

    Args:
        text: Input string.
        lang: Target language code ("es" or "en").

    Returns:
        String with verbalized file extensions and natural speech pauses.
    """
    if not text:
        return text

    is_en = bool(lang and lang.lower().startswith("en"))
    dot_word = "dot" if is_en else "punto"

    def _ext_sub(m: re.Match) -> str:
        stem = m.group(1)
        ext = m.group(2)
        if ext.lower() not in _COMMON_EXTENSIONS:
            return m.group(0)
        trail = m.group(3)
        if trail and trail.isspace():
            return f"{stem} {dot_word} {ext}, "
        return f"{stem} {dot_word} {ext}{trail}"

    return re.sub(
        r"\b([a-zA-Z0-9_\-]{2,})\.([a-zA-Z0-9]{2,5})([,.;:!?]|\s+|$)",
        _ext_sub,
        text,
    )


def _verbalize_state_content(content: str, is_en: bool) -> str:
    """Verbalize inner content of bra or ket expressions (Greek letters, arrows, signs, numbers)."""
    content = content.strip()
    greek = {
        "psi": "psi", "phi": "phi" if is_en else "fi", "alpha": "alpha" if is_en else "alfa",
        "beta": "beta", "gamma": "gamma", "delta": "delta", "theta": "theta",
        "lambda": "lambda", "mu": "mu", "nu": "nu", "xi": "xi", "pi": "pi",
        "rho": "rho", "sigma": "sigma", "tau": "tau", "omega": "omega",
        "Phi": "Phi" if is_en else "Fi", "Psi": "Psi", "Delta": "Delta", "Omega": "Omega",
    }
    for g, spoken in greek.items():
        content = re.sub(rf"\\{g}\b", spoken, content)

    # Arrows
    content = re.sub(r"\\uparrow|↑|\bup\b", "up" if is_en else "arriba", content, flags=re.IGNORECASE)
    content = re.sub(r"\\downarrow|↓|\bdown\b", "down" if is_en else "abajo", content, flags=re.IGNORECASE)

    # Isolated state signs or superscripts: |+>, |->, |\Phi^+>, |\Psi^->
    plus_w = "plus" if is_en else "más"
    minus_w = "minus" if is_en else "menos"
    pm_w = "plus or minus" if is_en else "mas o menos"

    content = re.sub(r"(?<=[a-zA-Z\u0370-\u03ff])\s*\^\s*\+", f" {plus_w}", content)
    content = re.sub(r"(?<=[a-zA-Z\u0370-\u03ff])\s*\^\s*[\-−]", f" {minus_w}", content)
    content = re.sub(r"(?<=[a-zA-Z\u0370-\u03ff])\s*\^\s*(?:\\pm|±)", f" {pm_w}", content)

    if content in ("+",):
        return plus_w
    if content in ("-", "−"):
        return minus_w
    if content in ("±", r"\pm"):
        return pm_w

    # Two-digit Bell basis states: 00, 01, 10, 11
    bell_digits = {"00": "0 0", "01": "0 1", "10": "1 0", "11": "1 1"}
    if content in bell_digits:
        return bell_digits[content]

    # Operator daggers inside state or expectation content: a† -> a daga
    dag_w = "dagger" if is_en else "daga"
    content = re.sub(r"[\u02c6\u0302^]\s*([a-zA-Z\u0370-\u03FF])\s*[†‡]", rf"\1 {dag_w} ", content)
    content = re.sub(r"([a-zA-Z\u0370-\u03FF])\s*[†‡]", rf"\1 {dag_w} ", content)
    content = re.sub(r"[\u02c6\u0302^\^]", "", content)
    return re.sub(r"\s+", " ", content).strip()


def sanitize_quantum_notation(text: str, lang: str = "es") -> str:
    r"""
    Verbalize quantum mechanical notations (bras, kets, brakets, creation/annihilation daggers)
    while gracefully distinguishing author footnote daggers from mathematical adjoint operators.
    Also repairs TeX font CMMI/OML encoding artifacts where \langle is 'h' and \rangle is 'i'.
    """
    if not text:
        return text

    is_en = bool(lang and lang.lower().startswith("en"))
    dag_word = "dagger" if is_en else "daga"
    ket_word = "ket"
    bra_word = "bra"
    plus_word = "plus" if is_en else "más"
    minus_word = "minus" if is_en else "menos"

    def _inner_sub(m: re.Match) -> str:
        c1 = (m.group(1) or m.group(3) or "").strip()
        c2 = (m.group(2) or m.group(4) or "").strip()
        stopwords = ("and", "or", "if", "where", "with", "the", "para", "donde", "que")
        if any(w in c1.lower().split() or w in c2.lower().split() for w in stopwords):
            return m.group(0)
        connector = " " if is_en else " con "
        sp1 = _verbalize_state_content(c1, is_en)
        sp2 = _verbalize_state_content(c2, is_en)
        return f" braket {sp1}{connector}{sp2} "

    # -1. LaTeX explicit macros: \hat{a}^\dagger, \hat{a}_k^\dagger, \hat{a}, \hat{\sigma}^\dagger, \hat{U}, etc.
    text = re.sub(r"\\hat\{(\\?[a-zA-Z\u0370-\u03ff]+)\}(?:_\{?([a-zA-Z0-9]+)\}?)?\s*\^\s*\{?\\dagger\}?", rf" \1 \2 {dag_word} ", text)
    text = re.sub(r"\\hat\{(\\?[a-zA-Z\u0370-\u03ff]+)\}\s*\^\s*\{?\\dagger\}?(?:_\{?([a-zA-Z0-9]+)\}?)?", rf" \1 {dag_word} \2 ", text)
    text = re.sub(r"([a-zA-Z\u0370-\u03ff])\s*\^\s*\{?\\dagger\}?(?:_\{?([a-zA-Z0-9]+)\}?)?", rf" \1 {dag_word} \2 ", text)
    text = re.sub(r"\\hat\{(\\?[a-zA-Z\u0370-\u03ff]+)\}", r" \1 ", text)
    plus_or_minus_word = "plus or minus" if is_en else "mas o menos"

    # LaTeX explicit macros: \ketbra, \braket, \ket, \bra
    connector = " " if is_en else " con "
    text = re.sub(
        r"\\ketbra\{([^}]+)\}\{([^}]+)\}",
        lambda m: f" {ket_word} {_verbalize_state_content(m.group(1), is_en)} {bra_word} {_verbalize_state_content(m.group(2), is_en)} ",
        text,
    )
    text = re.sub(
        r"\\braket\{([^}|]+)\s*\|\s*([^}]+)\}|\\braket\{([^}]+)\}\{([^}]+)\}",
        lambda m: f" braket {_verbalize_state_content(m.group(1) or m.group(3), is_en)}{connector}{_verbalize_state_content(m.group(2) or m.group(4), is_en)} ",
        text,
    )
    text = re.sub(
        r"\\ket\{([^}]+)\}",
        lambda m: f" {ket_word} {_verbalize_state_content(m.group(1), is_en)} ",
        text,
    )
    text = re.sub(
        r"\\bra\{([^}]+)\}",
        lambda m: f" {bra_word} {_verbalize_state_content(m.group(1), is_en)} ",
        text,
    )

    # Projectors / outer products: |a⟩⟨b| or |a><b| or |a\rangle\langle b|
    proj_word = "projector" if is_en else "proyector"
    text = re.sub(
        r"(?:\\vert|\|)\s*([a-zA-Z0-9_\u0370-\u03ff\s\+\-\u2212±∓,↑↓⇑⇓\(\)\\\^]{1,35})\s*(?:\\rangle|[⟩\u27e9]|>)\s*(?:\\langle|[⟨\u27e8]|<(?!\s))\s*([a-zA-Z0-9_\u0370-\u03ff\s\+\-\u2212±∓,↑↓⇑⇓\(\)\\\^]{1,35})\s*(?:\\vert|\|)",
        lambda m: f" {proj_word} {ket_word} {_verbalize_state_content(m.group(1), is_en)} {bra_word} {_verbalize_state_content(m.group(2), is_en)} ",
        text,
    )

    # 0. TeX font CMMI/OML encoding artifacts: he| -> bra e, hg| -> bra g, |ψi -> ket ψ, |0i -> ket 0
    text = re.sub(r"\bh([a-zA-Z0-9_\u0370-\u03ff]+)\|", rf" {bra_word} \1 ", text)
    text = re.sub(r"\|(?!\s)([a-zA-Z0-9_\u0370-\u03ff\s\+\-\u2212±∓,↑↓⇑⇓\(\)]{1,30})i\b", rf" {ket_word} \1 ", text)

    # 1. Inner products / matrix elements: ⟨A|B⟩ or <A|B> or \langle A | B \rangle
    text = re.sub(
        r"(?:\\langle|[⟨\u27e8]|<(?!\s+and\b|\s+or\b))\s*([a-zA-Z0-9_\u0370-\u03ff\s\+\-\u2212±∓,↑↓⇑⇓\(\)\\\^]{1,35})\s*\|\s*([a-zA-Z0-9_\u0370-\u03ff\s\+\-\u2212±∓,↑↓⇑⇓\(\)\\\^]{1,35})\s*(?:\\rangle|[⟩\u27e9]|>)",
        _inner_sub,
        text,
    )

    # 1b. Expectation values without pipe: ⟨A⟩ or \langle A \rangle (e.g. ⟨a†a⟩, ⟨x^2⟩, ⟨n⟩, ⟨σz⟩)
    exp_word = "expectation value of" if is_en else "valor esperado de"
    def _exp_sub(m: re.Match) -> str:
        content = m.group(1).strip()
        if re.match(r"^[0-9\s,\.]+$", content) or not content:
            return m.group(0)
        stopwords = ("and", "or", "if", "where", "with", "the", "para", "donde", "que")
        if any(w in content.lower().split() for w in stopwords):
            return m.group(0)
        return f" {exp_word} {_verbalize_state_content(content, is_en)} "

    text = re.sub(
        r"(?:\\langle|[⟨\u27e8]|<(?!\s+and\b|\s+or\b|\s*\d))\s*([a-zA-Z0-9_\u02b0-\u02ff\u0370-\u03ff\s\+\-\u2212±∓\^†‡/]{1,25})\s*(?:\\rangle|[⟩\u27e9]|>)",
        _exp_sub,
        text,
    )

    # 1c. Modulus squared: |\alpha|^2, |c_g|^2, |\psi|^2, |g|^2
    mod_word = "modulus of" if is_en else "módulo de"
    sq_word = "squared" if is_en else "al cuadrado"
    def _mod_sub(m: re.Match) -> str:
        var = _verbalize_state_content(m.group(1), is_en)
        return f" {mod_word} {var} {sq_word} "

    text = re.sub(
        r"(?:\\vert|\|)\s*(\\?[a-zA-Z\u0370-\u03FF][a-zA-Z0-9_\u0370-\u03FF]{0,6})\s*(?:\\vert|\|)\s*(?:\^2|²)",
        _mod_sub,
        text,
    )

    # 2. Ket: |...⟩ or |...> (supports Greek letters, arrows, parentheses, commas, signs, \rangle)
    text = re.sub(
        r"(?:\\vert|\|)\s*([a-zA-Z0-9_\u0370-\u03ff\s\+\-\u2212±∓,↑↓⇑⇓\(\)\\\^]{1,35})\s*(?:\\rangle|[⟩\u27e9]|>)",
        lambda m: f" {ket_word} {_verbalize_state_content(m.group(1), is_en)} ",
        text,
    )

    # 3. Bra: ⟨...| or <...| or \langle ... |
    text = re.sub(
        r"(?:\\langle|[⟨\u27e8]|<(?!\s))\s*([a-zA-Z0-9_\u0370-\u03ff\s\+\-\u2212±∓,↑↓⇑⇓\(\)\\\^]{1,35})\s*(?:\\vert|\|)",
        lambda m: f" {bra_word} {_verbalize_state_content(m.group(1), is_en)} ",
        text,
    )

    # 4. Author footnote daggers/asterisks: attached to capitalized human names with possible accents
    text = re.sub(r"\b([A-ZÁÉÍÓÚÜÑ][a-zA-ZáéíóúüñÁÉÍÓÚÜÑ]+)[†‡*\u2217]+", r"\1", text)
    text = re.sub(r"^[†‡*\u2217]+\s*", "", text, flags=re.MULTILINE)

    # 5. Operator dagger: e.g. ˆa†, a†, â†, aˆ†, a^†, a †, b†, c†, S†, U†, σ†, (A+B)†
    text = re.sub(r"[\u02c6\u0302^]\s*([a-zA-Z\u0370-\u03FF])\s*[†‡]", rf" \1 {dag_word} ", text)
    text = re.sub(r"(?<=[\s\[\(\=+\-])â\s*[†‡]", rf" a {dag_word} ", text)
    text = re.sub(r"([a-zA-Z\u00C0-\u024F\u0370-\u03FF\)])\s*[\u02c6\u0302^]?\s*[†‡]", rf" \1 {dag_word} ", text)
    # Standalone dagger in math
    text = re.sub(r"\s+[†‡]\s+", f" {dag_word} ", text)

    # 6. Pauli and spin ladder operators: σ+, σ-, s+, s-, s±, S+, S-, S±, j+, j-
    text = re.sub(r"(?:[σ\u03c3]|sigma)\s*[\u02c6\u0302^]?\s*\+", rf" sigma {plus_word} ", text)
    text = re.sub(r"(?:[σ\u03c3]|sigma)\s*[\u02c6\u0302^]?\s*[\-−]", rf" sigma {minus_word} ", text)
    text = re.sub(r"(?:[σ\u03c3]|sigma|\\sigma)\s*[\u02c6\u0302^]?(?:_|\s*)\s*\{?([xyzXYZ0])\}?\b", r" sigma \1 ", text)
    text = re.sub(r"\b([sSjJ])\s*_\s*([±∓])(?=[^0-9a-zA-Z]|$)", rf" \1 {plus_or_minus_word} ", text)
    text = re.sub(r"\b([sSjJ])\s*_\s*\+", rf" \1 {plus_word} ", text)
    text = re.sub(r"\b([sSjJ])\s*_\s*[\-−]", rf" \1 {minus_word} ", text)
    text = re.sub(r"\b([sSjJ])\s*\^\s*([±∓])(?=[^0-9a-zA-Z]|$)", rf" \1 {plus_or_minus_word} ", text)
    text = re.sub(r"\b([sSjJ])\s*\^\s*\+", rf" \1 {plus_word} ", text)
    text = re.sub(r"\b([sSjJ])\s*\^\s*[\-−]", rf" \1 {minus_word} ", text)
    text = re.sub(r"\b([sjSJ])\s+([±∓])(?=\s*[,.;)\]]|$)", rf" \1 {plus_or_minus_word} ", text)
    text = re.sub(r"\b([sj])\s*([±∓])(?=[^0-9a-zA-Z]|$)", rf" \1 {plus_or_minus_word} ", text)
    text = re.sub(r"\b([sj])\+(?=[^0-9a-zA-Z]|$)", rf" \1 {plus_word} ", text)
    text = re.sub(r"\b([sj])[\-−](?=[^0-9a-zA-Z]|$)", rf" \1 {minus_word} ", text)

    # 7. Common operator hats: ˆa, ˆb, ˆc, ˆσ, ˆU, n^
    text = re.sub(r"(?<![a-zA-Z0-9\)])[\u02c6\u0302^]\s*([a-zA-Z\u0370-\u03ff])\b", r" \1 ", text)
    text = re.sub(r"\b([a-zA-Z\u0370-\u03ff])[\u02c6\u0302]\b", r" \1 ", text)
    text = re.sub(r"\b([a-zA-Z\u0370-\u03ff])[\u02c6\u0302](?=\s|[=+\-*/,\)\]]|$)", r"\1", text)
    # An ASCII caret is an operator hat only when it trails the letter ("n^ "), never before an exponent
    text = re.sub(r"\b([a-zA-Z\u0370-\u03ff])\^(?=\s|[=+*/,\)\]]|$)", r"\1", text)
    text = re.sub(r"(?<![a-zA-Z0-9\)])[\u02c6\u0302^]\s*([UunUUN])\b", r" \1 ", text)

    # 8. Isolated â (annihilation operator): verbalize cleanly as 'a' only when isolated
    text = re.sub(r"(?<=[\s\[\(\=+\-])â(?=[\s\)\],;=+\-†_0-9.:?!]|$)", "a", text)

    # 9. Any residual unattached footnote marker and isolated angle brackets
    text = re.sub(r"[†‡∗\u2217⟨⟩⟪⟫\u27e8\u27e9]", " ", text)

    return text


_APS_QUANTUM_INDICATORS = re.compile(
    r"(?:[\u02c6\u0302^]?[abcdf]\s*[†‡]|\\dagger|[\u210F\u0127]|\b(?:Hint|H0|HJC|ncav|meff)\b|[σ\u03c3][\+\-xyz0]|\\omega|\\hbar|\\sigma)",
    re.IGNORECASE,
)
_APS_CORRUPT_CHARS = re.compile(r"[¼þðÞ]")


def sanitize_aps_revtex_artifacts(text: str) -> str:
    """
    Repair proprietary math font encoding artifacts found in APS / RevTeX PDFs
    (Physical Review, Rev. Mod. Phys.) where:
        - '¼' represents the equals sign '='
        - 'þ' represents the plus sign '+'
        - 'ð' represents open parenthesis '('
        - 'Þ' represents close parenthesis ')'
        - 'h ˆa† ˆai' represents expectation value '⟨ˆa† ˆa⟩'
        - 'j ¯α j2' represents modulus squared '|α|^2'

    CRITICAL GUARD:
        This translation ONLY executes on lines that contain unambiguous quantum physics
        operators (ˆa†, ℏ, \\sigma, ncav, etc.), ensuring culinary recipes ('1/4 cup', '¼ taza')
        or Icelandic documents (with eth 'ð' and thorn 'þ') are NEVER modified.
    """
    if not text or not _APS_CORRUPT_CHARS.search(text):
        return text

    lines = text.split("\n")
    out_lines: list[str] = []
    for line in lines:
        if _APS_CORRUPT_CHARS.search(line) and _APS_QUANTUM_INDICATORS.search(line):
            # Repair APS expectation values: h ˆa† ˆai -> ⟨ˆa† ˆa⟩
            line = re.sub(r"\bh\s+([ˆ\u02c6\u0302^]?[abcdf]\s*[†‡][^i]+?)\s*i\b", r"⟨\1⟩", line)
            # Repair APS modulus squared: j ¯α j2 -> |α|^2
            line = re.sub(r"\bj\s*([¯\\]?[a-zA-Z\u0370-\u03FF0-9]+)\s*j\s*2\b", r"|\1|^2", line)
            # Repair APS operators
            line = line.replace("¼", " = ").replace("þ", " + ").replace("ð", " (").replace("Þ", ") ")
        out_lines.append(line)
    return "\n".join(out_lines)


def sanitize_hermitian_conjugate(text: str, lang: str = "es") -> str:
    """
    Verbalize Hermitian conjugate notation (+ h.c., - h.c., + H.c.) in physics expressions,
    while leaving non-algebraic abbreviations like 'Dr. h.c.' (honoris causa) and 'H.C. Andersen' untouched.
    """
    if not text:
        return text
    is_en = bool(lang and lang.lower().startswith("en"))
    hc_word = "plus Hermitian conjugate" if is_en else "más el conjugado hermítico"
    hc_minus_word = "minus Hermitian conjugate" if is_en else "menos el conjugado hermítico"

    # Preceded by + or plus / más
    text = re.sub(
        r"(?:[+\u002b\uFF0B]|\b(?:plus|más|mas)\b)\s*(?:h\.c\.|H\.c\.|h\. c\.|H\. C\.)(?=[,.;\)\]\s]|$)",
        f" {hc_word} ",
        text,
        flags=re.IGNORECASE,
    )
    # Preceded by - or minus / menos
    text = re.sub(
        r"(?:[-\u2212]|\b(?:minus|menos)\b)\s*(?:h\.c\.|H\.c\.|h\. c\.|H\. C\.)(?=[,.;\)\]\s]|$)",
        f" {hc_minus_word} ",
        text,
        flags=re.IGNORECASE,
    )
    return text


def sanitize_hamiltonians(text: str, lang: str = "es") -> str:
    """
    Verbalize Hamiltonians with hats, daggers, and standard physics subscripts.

    Supports:
        - Hat notations: \\hat{H}, \\hat{\\mathcal{H}}, \\mathcal{H}, \\mathbf{H}, ℋ, ˆH, H^, \\hat{h}, ˆh, h^
        - Standard subscripts: H_0, H_1, H_2, H_n, H_k, H_i, H_j, H_m
        - Operator ladder signs: H_+, H_-, H_±, H_\\pm
        - Named physics Hamiltonians: H_int, H_eff, H_sys, H_B, H_bath, H_SB, H_tot, H_JC, H_Rabi
        - Daggers: H^\\dagger, \\hat{H}^\\dagger, H_0^\\dagger, H†, H_0†, ˆH†
        - Avoids repeating 'Hamiltonian' if preceded by 'Hamiltonian' or 'hamiltoniano'.
        - Verbalizes bare H in equations (e.g. H = \\hbar \\omega ... or H |\\psi>).
    """
    if not text:
        return text

    # Normalize font macros inside subscripts like H_{\rm drive} or H_{\text{eff}} -> H_drive, H_eff
    text = re.sub(r"_\{?\\?(?:rm|mathrm|text)\s*\{?([a-zA-Z0-9_-]+)\}?\}", r"_\1", text)

    is_en = bool(lang and lang.lower().startswith("en"))
    h_word = "Hamiltonian" if is_en else "hamiltoniano"
    dag_word = "dagger" if is_en else "daga"
    plus_word = "plus" if is_en else "más"
    minus_word = "minus" if is_en else "menos"
    pm_word = "plus or minus" if is_en else "más o menos"

    named_subs: dict[str, tuple[str, str]] = {
        "int": ("interaction Hamiltonian", "hamiltoniano de interacción"),
        "int.": ("interaction Hamiltonian", "hamiltoniano de interacción"),
        "eff": ("effective Hamiltonian", "hamiltoniano efectivo"),
        "sys": ("system Hamiltonian", "hamiltoniano del sistema"),
        "s": ("system Hamiltonian", "hamiltoniano del sistema"),
        "bath": ("bath Hamiltonian", "hamiltoniano del baño"),
        "b": ("bath Hamiltonian", "hamiltoniano del baño"),
        "sb": ("system-bath Hamiltonian", "hamiltoniano sistema-baño"),
        "tot": ("total Hamiltonian", "hamiltoniano total"),
        "jc": ("Jaynes-Cummings Hamiltonian", "hamiltoniano de Jaynes-Cummings"),
        "rabi": ("Rabi Hamiltonian", "hamiltoniano de Rabi"),
        "r": ("Rabi Hamiltonian", "hamiltoniano de Rabi"),
    }

    sub_words: dict[str, tuple[str, str]] = {
        "0": ("zero", "cero"),
        "1": ("one", "uno"),
        "2": ("two", "dos"),
        "+": (plus_word, plus_word),
        "-": (minus_word, minus_word),
        "−": (minus_word, minus_word),
        "±": (pm_word, pm_word),
        r"\pm": (pm_word, pm_word),
    }

    pat = re.compile(
        r"(?P<prefix>(?:\b(?:the|el|del|un|a)\s+)?(?:[a-zA-Z-]+\s+)?(?:hamiltonian(?:s|[oa]s?)?|Hamiltonian(?:s|[oa]s?)?)\s+)?"
        r"(?P<base>\\hat\{[H\u210B]\}|\\hat\{\\mathcal\{H\}\}|\\mathcal\{H\}|\\mathbf\{H\}|[\u02c6\u0302]H|H[\u02c6\u0302]|[\u210b]|(?<![a-zA-Z0-9_])H(?![a-zA-Z0-9]))"
        r"(?:"
        r"(?:\s*\^\s*\{?\\dagger\}?|\s*[†‡])\s*_\{?([a-zA-Z0-9\+\-−±∓\\]+)\}?|"
        r"\s*_\{?([a-zA-Z0-9\+\-−±∓\\]+)\}?\s*(?:\^\s*\{?\\dagger\}?|[†‡])|"
        r"\s*_\{?([a-zA-Z0-9\+\-−±∓\\]+)\}?|"
        r"(?:\s*\^\s*\{?\\dagger\}?|\s*[†‡])|"
        r"\^"
        r")?"
    )

    def _repl(m: re.Match) -> str:
        prefix = m.group("prefix")
        base = m.group("base")
        sub = m.group(3) or m.group(4) or m.group(5)
        has_dag = bool(re.search(r"\\dagger|[†‡]", m.group(0)))
        has_hat = bool(re.search(r"\\hat|[\u02c6\u0302]", base)) or (m.group(0).endswith("^") and not has_dag)

        # Check if bare H with no prefix, no hat, no sub, no dagger
        if base == "H" and not prefix and not sub and not has_dag and not has_hat:
            endpos = m.end()
            after = text[endpos:endpos + 12]
            if not re.match(r"\s*(?:=|\||<|[⟨\u27e8]|ket\b|bra\b|\\ket\b|\\bra\b)", after):
                return m.group(0)

        sub_clean = sub.lower() if sub else ""
        out_dag = f" {dag_word}" if has_dag else ""
        pref_str = f"{prefix.strip()} " if prefix else ""

        if sub_clean in named_subs:
            named_en, named_es = named_subs[sub_clean]
            phrase = named_en if is_en else named_es
            if prefix:
                return f" {pref_str}{phrase}{out_dag} "
            return f" {phrase}{out_dag} "

        if sub:
            sw = sub_words.get(sub_clean)
            sub_spoken = (sw[0] if is_en else sw[1]) if sw else sub
            if prefix:
                return f" {pref_str}H {sub_spoken}{out_dag} "
            return f" {h_word} H {sub_spoken}{out_dag} "

        if has_dag:
            if prefix:
                return f" {pref_str}H {dag_word} "
            return f" {h_word} H {dag_word} "

        if prefix:
            return f" {pref_str}H "
        return f" {h_word} H "

    res = pat.sub(_repl, text)
    return re.sub(r"[ \t]+", " ", res)
