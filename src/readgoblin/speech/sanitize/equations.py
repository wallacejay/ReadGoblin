"""Equation and Greek-letter verbalisation."""

from __future__ import annotations

import re
from readgoblin.speech.sanitize.tables import (
    _GREEK_REPLACEMENTS_EN,
    _GREEK_REPLACEMENTS_ES,
    _MATH_MODIFIER_STRIP,
    _MATH_PLACEHOLDER_EN,
    _MATH_PLACEHOLDER_ES,
    _MATH_REPLACEMENTS_EN,
    _MATH_REPLACEMENTS_ES,
)
from readgoblin.speech.sanitize.text_basics import (
    _is_citation_like,
    _is_math_heavy,
)



def sanitize_medium_equations(text: str, lang: str = "es") -> str:
    """
    Verbalize short-to-medium mathematical formulas (commutators, anticommutators,
    fractions, powers, sums, derivatives, square roots) into spoken words.
    """
    if not text:
        return text

    is_en = bool(lang and lang.lower().startswith("en"))

    # 1. Commutators: [A, B] and Anticommutators: {A, B}
    def _commutator_repl(m: re.Match) -> str:
        c1 = m.group(1).strip()
        c2 = m.group(2).strip()
        if (c1.isdigit() and c2.isdigit()) or not c1 or not c2 or _is_citation_like(f"{c1},{c2}"):
            return m.group(0)
        word = "commutator of" if is_en else "conmutador de"
        conn = "and" if is_en else "y"
        return f" {word} {c1} {conn} {c2} "

    def _anticommutator_repl(m: re.Match) -> str:
        c1 = m.group(1).strip()
        c2 = m.group(2).strip()
        if (c1.isdigit() and c2.isdigit()) or not c1 or not c2 or _is_citation_like(f"{c1},{c2}"):
            return m.group(0)
        word = "anticommutator of" if is_en else "anticonmutador de"
        conn = "and" if is_en else "y"
        return f" {word} {c1} {conn} {c2} "

    text = re.sub(
        r"\[\s*([a-zA-Z\u0370-\u03ff\\_0-9\+\-\^\s†‡]+?)\s*,\s*([a-zA-Z\u0370-\u03ff\\_0-9\+\-\^\s†‡]+?)\s*\]",
        _commutator_repl,
        text,
    )
    text = re.sub(
        r"(?:\\\{|\{)\s*([a-zA-Z\u0370-\u03ff\\_0-9\+\-\^\s†‡]+?)\s*,\s*([a-zA-Z\u0370-\u03ff\\_0-9\+\-\^\s†‡]+?)\s*(?:\\\}|\})",
        _anticommutator_repl,
        text,
    )

    # 2. Fractions: \frac{A}{B}
    text = re.sub(r"\\frac\{1\}\{2\}", " one half " if is_en else " un medio ", text)
    text = re.sub(r"\\frac\{1\}\{3\}", " one third " if is_en else " un tercio ", text)
    text = re.sub(r"\\frac\{2\}\{3\}", " two thirds " if is_en else " dos tercios ", text)
    text = re.sub(r"\\frac\{1\}\{4\}", " one fourth " if is_en else " un cuarto ", text)
    text = re.sub(r"\\frac\{3\}\{4\}", " three quarters " if is_en else " tres cuartos ", text)
    text = re.sub(r"\\frac\{1\}\{\\sqrt\{2\}\}", " one over square root of 2 " if is_en else " uno sobre raíz de 2 ", text)

    # Derivatives in fractions and differential equations
    sec_deriv = "second time derivative of" if is_en else "segunda derivada temporal de"
    time_deriv = "time derivative of" if is_en else "derivada temporal de"

    text = re.sub(r"\\frac\{d\}\{dt\}|(?<=\s)d/dt(?=\s|[a-zA-Z\\])", f" {time_deriv} ", text)
    text = re.sub(r"\\frac\{d\^2\}\{dt\^2\}", f" {sec_deriv} ", text)
    text = re.sub(r"\\frac\{d\}\{dx\}", " derivative with respect to x of " if is_en else " derivada respecto a x de ", text)
    text = re.sub(
        r"\\frac\{\\partial\}\{\\partial\s*([txyzr])\}",
        lambda m: f" partial with respect to {m.group(1)} of " if is_en else f" parcial respecto a {m.group(1)} de ",
        text,
    )

    # Newton fluxions: \ddot{x}, ẍ (U+0308), ̈x, ẍ
    text = re.sub(
        r"(?:\\ddot\{([xyzqr\u03b8\u03c6])\}|(?<![a-zA-Z0-9])([xyzqr\u03b8\u03c6])\u0308|\u0308([xyzqr\u03b8\u03c6]))",
        lambda m: f" {sec_deriv} {m.group(1) or m.group(2) or m.group(3)} ",
        text,
    )
    # First fluxion: \dot{x}, ẋ (U+0307), ˙x, \dot{\rho}, \dot{\psi}
    text = re.sub(
        r"(?:\\dot\{([xyzqr\u03b8\u03c6\u03c8\u03c1ab])\}|(?<![a-zA-Z0-9])([xyzqr\u03b8\u03c6\u03c8\u03c1ab])\u0307)",
        lambda m: f" {time_deriv} {m.group(1) or m.group(2)} ",
        text,
    )
    # Partial time derivatives in text/PDF extracts: \partial_t, ∂_t, ∂t
    text = re.sub(
        r"(?:\\partial_t|∂_t|(?<![/∂\\])(?<!/[ \t])∂t)\b",
        f" {time_deriv} ",
        text,
    )
    # Lindblad dissipation superoperator: \mathcal{D}[a]\rho, D[a]\rho
    lind_word = "Lindblad dissipator of" if is_en else "disipador de Lindblad de"
    app_word = "applied to" if is_en else "aplicado a"
    def _lind_sub(m: re.Match) -> str:
        op = m.group(1).strip()
        st = m.group(2).strip().lstrip("\\")
        return f" {lind_word} {op} {app_word} {st} "

    text = re.sub(
        r"(?:\\mathcal\{D\}|\bD)\s*\[\s*([a-zA-Z\u0370-\u03FF0-9\^†\+_\-]+)\s*\]\s*([ρ\u03c1]|\\rho)",
        _lind_sub,
        text,
    )

    # General \frac{A}{B}
    over_w = " over " if is_en else " sobre "
    text = re.sub(r"\\frac\{([^}]+)\}\{([^}]+)\}", rf" \1{over_w}\2 ", text)

    # Square roots
    sqrt_w = " square root of " if is_en else " raíz de "
    text = re.sub(r"\\sqrt\{([^}]+)\}", rf"{sqrt_w}\1 ", text)

    # 3. Sums & Products
    sum_w = "sum from" if is_en else "suma desde"
    eq_w = "equals" if is_en else "igual a"
    to_w = "to" if is_en else "hasta"
    of_w = "of" if is_en else "de"
    over_sub_w = "sum over" if is_en else "suma sobre"

    text = re.sub(
        r"\\sum_\{([a-zA-Z])\s*=\s*([0-9a-zA-Z]+)\}\^\{?\\?infty\}?",
        rf" {sum_w} \1 {eq_w} \2 {to_w} " + ("infinity" if is_en else "infinito") + f" {of_w} ",
        text,
    )
    text = re.sub(
        r"\\sum_\{?([a-zA-Z0-9,\s]+)\}?",
        rf" {over_sub_w} \1 {of_w} ",
        text,
    )

    # 4. Powers / Exponents
    minus_one_w = "minus 1" if is_en else "menos 1"
    to_the_w = "to the" if is_en else "a la"

    def _parity_power_repl(m: re.Match) -> str:
        exp = (m.group(1) or m.group(2) or "").strip()
        return f" {minus_one_w} {to_the_w} {exp} "

    text = re.sub(
        r"(?:\([−\-]1\)|[−\-]1)\s*(?:\^|\s+)\s*(?:\{\s*([nNkKmMa-zA-Z0-9\+\-−]+)\s*\}|([nNkKmMa-zA-Z])(?=[^0-9a-zA-Z]|$))",
        _parity_power_repl,
        text,
    )
    # Scientific notation whose superscript was flattened by PDF extraction: 1.0 × 10−21 -> 1.0 × 10^{-21}
    text = re.sub(r"(\d(?:[.,]\d+)?)\s*([×x\*])\s*10\s*[−\-]\s*(\d{1,3})(?![\d.,]*\d)", r"\1 \2 10^{-\3}", text)
    # Units with a negative exponent: fb−1, cm−3, s−1 -> fb^{-1}, cm^{-3}, s^{-1}
    text = re.sub(
        r"\b(fb|pb|nb|ab|mm|cm|km|m|s|Hz|K|mol|kg|g|eV|MeV|GeV|TeV|L|mL)\s*−\s*([1-9])\b",
        r"\1^{-\2}",
        text,
    )

    # Sums and integrals with limits: Σ_{n=1}^{∞}, ∫_0^1
    sum_w = "sum from" if is_en else "suma desde"
    int_w = "integral from" if is_en else "integral desde"
    eq_w = "equals" if is_en else "igual a"
    upto_w = "to" if is_en else "hasta"
    of_w2 = "of" if is_en else "de"
    inf_w = "infinity" if is_en else "infinito"

    def _limit(v: str) -> str:
        v = v.strip().replace("∞", inf_w)
        if v.startswith(("-", "−")):
            return ("minus " if is_en else "menos ") + v[1:]
        return v

    text = re.sub(
        r"[Σ∑]\s*_\s*\{?\s*([a-zA-Z])\s*=\s*([^\s{}^]{1,6})\s*\}?\s*\^\s*\{?\s*([^\s{}]{1,6})\s*\}?",
        lambda m: f" {sum_w} {m.group(1)} {eq_w} {_limit(m.group(2))} {upto_w} {_limit(m.group(3))} {of_w2} ",
        text,
    )
    text = re.sub(
        r"∫\s*_\s*\{?\s*([^\s{}^]{1,8})\s*\}?\s*\^\s*\{?\s*([^\s{}]{1,8})\s*\}?",
        lambda m: f" {int_w} {_limit(m.group(1))} {upto_w} {_limit(m.group(2))} {of_w2} ",
        text,
    )

    # Powers: x^2, x^{-3}, 10^5, e^{-x}, z^n
    sq_w = " squared " if is_en else " al cuadrado "
    cu_w = " cubed " if is_en else " al cubo "
    fo_w = " to the fourth " if is_en else " a la cuarta "
    exp_minus = "minus" if is_en else "menos"
    word_map = {"+": "plus" if is_en else "más", "-": exp_minus, "−": exp_minus}

    def _power(m: re.Match) -> str:
        raw = (m.group(1) or m.group(2) or "").strip()
        neg = raw[:1] in ("-", "−")
        body = raw[1:].strip() if neg else raw
        if not neg and body == "2":
            return sq_w
        if not neg and body == "3":
            return cu_w
        if not neg and body == "4":
            return fo_w
        spoken = re.sub(r"[+\-−]", lambda k: f" {word_map[k.group(0)]} ", body)
        spoken = re.sub(r"\s+", " ", spoken).strip()
        lead = f"{exp_minus} " if neg else ""
        tail = "" if m.string[m.end():m.end() + 1] in (".", ",", ";", ":", "!", "?", ")", "/") else " "
        return f" {to_the_w} {lead}{spoken}{tail}"

    text = re.sub(
        r"(?<=[a-zA-Z0-9\u0370-\u03ff\)])\s*\^\s*(?:\{\s*([^{}\s][^{}]{0,14}?)\s*\}|([\-−]?[a-zA-Z0-9]{1,3}))(?=[^0-9a-zA-Z]|$)",
        _power,
        text,
    )
    text = re.sub(r"(?<=[a-zA-Z0-9\)])\s*²(?=[^0-9a-zA-Z]|$)", sq_w, text)
    text = re.sub(r"(?<=[a-zA-Z0-9\)])\s*³(?=[^0-9a-zA-Z]|$)", cu_w, text)

    text = re.sub(r"(squared|cubed|al cuadrado|al cubo) +(?=[/.,;:!?)])", r"\1", text)

    return re.sub(r"[ \t]+", " ", text)


def sanitize_greek_and_units(text: str, lang: str = "es") -> str:
    """
    Phonetically verbalize Greek letters and micro-prefixed physical units.

    Purpose:
        Prevents TTS engines from silencing Greek variables (α, β, σ_z, ω, ψ) or
        pronouncing '10 μm' as 'diez mu eme'. Converts Greek alphabet into standard
        Latin phonemic words before reaching phonemizer filters.
    """
    if not text:
        return text

    is_en = bool(lang and lang.lower().startswith("en"))

    # 0. Resistance units (Ω, kΩ, MΩ)
    ohm_word = "ohms" if is_en else "ohmios"
    text = re.sub(r"(\b\d+(?:\.\d+)?)\s*M[Ω\u03a9]\b", rf"\1 mega-{ohm_word}", text)
    text = re.sub(r"(\b\d+(?:\.\d+)?)\s*k[Ω\u03a9]\b", rf"\1 kilo-{ohm_word}", text)
    text = re.sub(r"(\b\d+(?:\.\d+)?)\s*[Ω\u03a9]\b", rf"\1 {ohm_word}", text)

    # 1. Micro-unit verbalization
    if is_en:
        text = re.sub(r"(\d+)\s*μm\b", r"\1 micrometers", text)
        text = re.sub(r"(\d+)\s*μs\b", r"\1 microseconds", text)
        text = re.sub(r"(\d+)\s*μg\b", r"\1 micrograms", text)
        text = re.sub(r"(\d+)\s*μV\b", r"\1 microvolts", text)
        text = re.sub(r"(\d+)\s*μA\b", r"\1 microamperes", text)
        text = re.sub(r"(\d+)\s*μW\b", r"\1 microwatts", text)
        text = re.sub(r"(\d+)\s*μF\b", r"\1 microfarads", text)
        text = re.sub(r"(\d+)\s*μH\b", r"\1 microhenries", text)
        text = re.sub(r"(\d+)\s*μmol\b", r"\1 micromoles", text)
        text = re.sub(r"(\d+)\s*μ[lL]\b", r"\1 microliters", text)
    else:
        text = re.sub(r"(\d+)\s*μm\b", r"\1 micrómetros", text)
        text = re.sub(r"(\d+)\s*μs\b", r"\1 microsegundos", text)
        text = re.sub(r"(\d+)\s*μg\b", r"\1 microgramos", text)
        text = re.sub(r"(\d+)\s*μV\b", r"\1 microvoltios", text)
        text = re.sub(r"(\d+)\s*μA\b", r"\1 microamperios", text)
        text = re.sub(r"(\d+)\s*μW\b", r"\1 microvatios", text)
        text = re.sub(r"(\d+)\s*μF\b", r"\1 microfaradios", text)
        text = re.sub(r"(\d+)\s*μH\b", r"\1 microhenrios", text)
        text = re.sub(r"(\d+)\s*μmol\b", r"\1 micromoles", text)
        text = re.sub(r"(\d+)\s*μ[lL]\b", r"\1 microlitros", text)

    # 1b. Fractions and expressions with pi
    if is_en:
        text = re.sub(r"\b2\s*[π\u03c0]\b", "two pi", text)
        text = re.sub(r"\b[π\u03c0]\s*/\s*2\b", "pi over two", text)
        text = re.sub(r"\b[π\u03c0]\s*/\s*4\b", "pi over four", text)
        text = re.sub(r"\bh\s*/\s*2\s*[π\u03c0]\b", "h over two pi", text)
    else:
        text = re.sub(r"\b2\s*[π\u03c0]\b", "dos pi", text)
        text = re.sub(r"\b(?:[π\u03c0]|pi)\s*(?:/|sobre)\s*2\b", "pi medios", text)
        text = re.sub(r"\b(?:[π\u03c0]|pi)\s*(?:/|sobre)\s*4\b", "pi cuartos", text)
        text = re.sub(r"\bh\s*/\s*2\s*[π\u03c0]\b", "h sobre dos pi", text)

    # 1c. Temperatures and frequency scales
    mK_word = "millikelvin" if is_en else "milikelvin"
    text = re.sub(r"(\b\d+(?:\.\d+)?)\s*mK\b", rf"\1 {mK_word}", text)
    if is_en:
        text = re.sub(r"(\b\d+(?:\.\d+)?)\s*THz\b", r"\1 terahertz", text)
        text = re.sub(r"(\b\d+(?:\.\d+)?)\s*GHz\b", r"\1 gigahertz", text)
        text = re.sub(r"(\b\d+(?:\.\d+)?)\s*MHz\b", r"\1 megahertz", text)
        text = re.sub(r"(\b\d+(?:\.\d+)?)\s*kHz\b", r"\1 kilohertz", text)
    else:
        text = re.sub(r"(\b\d+(?:\.\d+)?)\s*THz\b", r"\1 terahertz", text)
        text = re.sub(r"(\b\d+(?:\.\d+)?)\s*GHz\b", r"\1 gigahertz", text)
        text = re.sub(r"(\b\d+(?:\.\d+)?)\s*MHz\b", r"\1 megahertz", text)
        text = re.sub(r"(\b\d+(?:\.\d+)?)\s*kHz\b", r"\1 kilohertz", text)

    # 2. LaTeX Greek macros (\alpha, \beta, \omega, \sigma, \psi, \phi, etc.)
    greek_macros_en: dict[str, str] = {
        "alpha": "alpha", "beta": "beta", "gamma": "gamma", "delta": "delta",
        "epsilon": "epsilon", "zeta": "zeta", "eta": "eta", "theta": "theta",
        "iota": "iota", "kappa": "kappa", "lambda": "lambda", "mu": "mu",
        "nu": "nu", "xi": "xi", "pi": "pi", "rho": "rho", "sigma": "sigma",
        "tau": "tau", "upsilon": "upsilon", "phi": "phi", "chi": "chi",
        "psi": "psi", "omega": "omega", "Gamma": "Gamma", "Delta": "Delta",
        "Theta": "Theta", "Lambda": "Lambda", "Xi": "Xi", "Pi": "Pi",
        "Sigma": "Sigma", "Upsilon": "Upsilon", "Phi": "Phi", "Psi": "Psi",
        "Omega": "Omega",
    }
    greek_macros_es: dict[str, str] = {
        "alpha": "alfa", "beta": "beta", "gamma": "gamma", "delta": "delta",
        "epsilon": "épsilon", "zeta": "zeta", "eta": "eta", "theta": "theta",
        "iota": "iota", "kappa": "kappa", "lambda": "lambda", "mu": "mu",
        "nu": "nu", "xi": "xi", "pi": "pi", "rho": "rho", "sigma": "sigma",
        "tau": "tau", "upsilon": "ípsilon", "phi": "fi", "chi": "ji",
        "psi": "psi", "omega": "omega", "Gamma": "Gamma", "Delta": "Delta",
        "Theta": "Theta", "Lambda": "Lambda", "Xi": "Xi", "Pi": "Pi",
        "Sigma": "Sigma", "Upsilon": "Ípsilon", "Phi": "Fi", "Psi": "Psi",
        "Omega": "Omega",
    }
    macro_table = greek_macros_en if is_en else greek_macros_es
    for macro, name in macro_table.items():
        text = re.sub(rf"\\{macro}(?=[^a-zA-Z]|$)", f" {name} ", text)

    # 3. Greek character replacement
    table = _GREEK_REPLACEMENTS_EN if is_en else _GREEK_REPLACEMENTS_ES
    for sym, name in table:
        text = text.replace(sym, f" {name} ")

    # 4. Variable numeric subscripts (e.g. \omega_0 -> omega zero)
    zero_word = "zero" if is_en else "cero"
    text = re.sub(r"(?<=[a-zA-Z\u0370-\u03ff])\s*_(?:0|\{0\})(?=[^0-9a-zA-Z]|$)", f" {zero_word} ", text)
    text = re.sub(r"(?<=[a-zA-Z\u0370-\u03ff])\s*_(?:1|\{1\})(?=[^0-9a-zA-Z]|$)", " 1 ", text)
    text = re.sub(r"(?<=[a-zA-Z\u0370-\u03ff])\s*_(?:2|\{2\})(?=[^0-9a-zA-Z]|$)", " 2 ", text)

    return text


def sanitize_math_for_tts(text: str, lang: str = "es") -> str:
    """
    Translate mathematical Unicode operators into spoken words or replace dense formulas.

    Purpose:
        Makes scientific papers listenable by:
        1. Translating standard operators ('≤', '≥', '→', '±', '*') into natural spoken phrases.
        2. Stripping decorator accents like hats or tildes glued to variable names ('ˆH' -> 'H').
        3. Replacing dense multi-variable formulas with a friendly '[ecuación]' / '[equation]' placeholder.

    Usage:
        spoken = sanitize_math_for_tts("H_0 |a> = E |a>, with E >= 0", lang="es")

    Args:
        text: Input paragraph or sentence.
        lang: Target language code ("es" or "en").

    Returns:
        Processed string suitable for TTS voice synthesis.
    """
    if not text:
        return text

    is_en = bool(lang and lang.lower().startswith("en"))

    # Strip decorative horizontal rules before math evaluation so dividers (===, ---, ___) don't trigger math density
    text = re.sub(r"[=\-_*~]{3,}", " ", text)

    # Currency ($100, $50.00) vs LaTeX math dollar delimiters ($...$)
    curr_word = " dollars " if is_en else " dólares "
    text = re.sub(r"\$\s*(\d+(?:[.,]\d+)?)", rf"\1{curr_word}", text)
    text = re.sub(r"\$([^\$\n]+)\$", r" \1 ", text)
    text = text.replace("$", " ")

    # LaTeX relation, ordering, and typography macros: \propto, \sim, \rm
    text = re.sub(r"\\propto\b", " proportional to " if is_en else " proporcional a ", text)
    text = re.sub(r"\\sim\b", " of the order of " if is_en else " del orden de ", text)
    text = re.sub(r"\\rm\b", " ", text)

    # Raw LaTeX hbar and macron h variations (¯h, h¯, \hbar, \hslash, \bar{h})
    text = re.sub(r"[¯\u00af]\s*h|h\s*[¯\u00af]|\\(?:hbar|hslash|bar\{h\})\b", " ħ ", text)

    # Vertical fraction artifacts e.g. "1 2 ω" -> "1/2 ω", "(n + 1 2)ω" -> "(n + 1/2)ω"
    half_word = " one half " if is_en else " un medio "
    text = re.sub(r"(?<=[(+\-–—=,\s])1\s+2\s*(?=[a-zA-Z\u0370-\u03ff\\])", rf"{half_word}", text)
    text = re.sub(r"\b([a-zA-Z0-9_\u0370-\u03ff]+)\s*([+\-–—])\s*1\s+2\b", rf"\1 \2 {half_word}", text)
    # Verbalize variable/2 fractions: e.g. "ω / 2" -> "omega sobre 2" / "omega over 2"
    over_word = " over " if is_en else " sobre "
    text = re.sub(r"\b([a-zA-Z\u0370-\u03ff]+[0-9_]*)\s*/\s*2\b", rf" \1 {over_word} 2 ", text)

    # 0. Verbalize multiplication asterisk when between numbers or spaced between variables
    mul_word = " times " if is_en else " por "
    text = re.sub(r"(?<=\d)\s*\*\s*(?=\d)", mul_word, text)
    text = re.sub(r"(?<=[a-zA-Z])\s+\*\s+(?=[a-zA-Z0-9])", mul_word, text)

    # Vector calculus in electrodynamics, field theory, and mechanics: Laplacian, Curl, Divergence, Partials
    div_word = " divergence of " if is_en else " divergencia de "
    curl_word = " curl of " if is_en else " rotacional de "
    lapl_word = " Laplacian of " if is_en else " laplaciano de "

    # 1. Laplacian: ∇², ∇^2, or ∇2 (post-NFKC)
    text = re.sub(r"∇\s*(?:\^2|²|2)\s*", rf"{lapl_word}", text)

    # 2. Curl: ∇ × or ∇ x (when followed by vector letter or Greek letter)
    text = re.sub(r"∇\s*[×x]\s*(?=[a-zA-Z\u0370-\u03ff\\])", rf"{curl_word}", text)

    # 3. Divergence: ∇ · or ∇ • or ∇ . (when followed by vector letter or Greek letter)
    text = re.sub(r"∇\s*[·•\.]\s*(?=[a-zA-Z\u0370-\u03ff\\])", rf"{div_word}", text)

    # 4. Coordinate/time partial derivatives: ∂/∂t, ∂/∂x, ∂/∂r, ∂/∂z, ∂/∂y, ∂/∂θ, ∂/∂ϕ, ∂/∂φ
    part_word = "partial with respect to " if is_en else "parcial respecto a "
    text = re.sub(r"∂\s*/\s*∂\s*([txyzrθϕφ])\b", rf" {part_word}\1 ", text)

    # 5. Verbalize parenthetical negative numbers or variables so eSpeak doesn't drop the minus sign: e.g. "(-1)" -> "(minus 1)"
    neg_word = "minus " if is_en else "menos "
    text = re.sub(r"\(-(\d+|[a-zA-Z])\)", rf"({neg_word}\1)", text)

    # 1. Known replacements by language
    replacements = _MATH_REPLACEMENTS_EN if is_en else _MATH_REPLACEMENTS_ES
    for symbol, replacement in replacements:
        text = text.replace(symbol, replacement)

    # 2. Separate hat operators or modifiers glued to following words: e.g. "ˆnand" -> "n and", "ˆxwith" -> "x with"
    text = re.sub(r"[\u02c6\u0302^ˆ]([a-zA-Z])([a-z]{2,})\b", r"\1 \2", text)

    # 3. Strip math modifier letters (ˆ, ˜, etc.) used as decorators
    text = _MATH_MODIFIER_STRIP.sub("", text)

    # 3. Collapse repeated spaces introduced by replacements
    text = re.sub(r"[ \t]{2,}", " ", text)

    # 4. Detect and replace math-heavy fragments
    placeholder = _MATH_PLACEHOLDER_EN if is_en else _MATH_PLACEHOLDER_ES
    parts = re.split(r"(\n\n+)", text)
    cleaned_parts: list[str] = []
    for part in parts:
        if re.match(r"\n\n+", part):
            cleaned_parts.append(part)
            continue
        # Split on sentence boundaries while preserving mathematical factorials (e.g. p!, n!, 10!, (n+1)!)
        sentences = re.split(r"(?<=[.?]|(?<!\b\w)(?<!\d)(?<!\))!)\s+", part)
        cleaned_sentences: list[str] = []
        for s in sentences:
            if _is_math_heavy(s):
                m_eq = re.search(r"\(([0-9]+(?:\.[0-9]+)?|[a-zA-Z]\.[0-9]+)\)\s*$", s)
                if m_eq:
                    eq_label = f"Equation ({m_eq.group(1)}):" if is_en else f"Ecuación ({m_eq.group(1)}):"
                    cleaned_sentences.append(f"{eq_label} {placeholder}")
                else:
                    cleaned_sentences.append(placeholder)
            else:
                cleaned_sentences.append(s)
        cleaned_parts.append(" ".join(cleaned_sentences))
    return "".join(cleaned_parts)
