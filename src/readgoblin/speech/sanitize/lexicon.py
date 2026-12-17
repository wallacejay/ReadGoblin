"""Per-language spoken vocabulary for symbols: Greek letters and mathematical operators.

Purpose:
    One ``Lexicon`` per language holds the words a voice says for a symbol. The en/es tables were
    moved here unchanged from ``tables.py`` (which re-exports them under their old names), so the
    language-specific sanitizer reads exactly as before. French, German, Italian and Portuguese
    lexicons are used by the language-neutral sanitizer. Languages without a lexicon keep the
    language-neutral behavior: a symbol with no word in that language is dropped, never read with
    another language's word.

This module must stay free of Qt and of the other sanitizer modules.
"""

from __future__ import annotations

from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Math symbol tables
# ---------------------------------------------------------------------------

# Operators / relations that have a natural spoken form in Spanish
_MATH_REPLACEMENTS_ES: list[tuple[str, str]] = [
    # Arrows
    ("→", " implica "), ("←", " desde "), ("↔", " si y solo si "),
    ("⇒", " implica "), ("⇔", " equivale a "),
    ("↑", " arriba "), ("↓", " abajo "), ("⇑", " arriba "), ("⇓", " abajo "),
    # Set / logic
    ("∈", " pertenece a "), ("∉", " no pertenece a "),
    ("⊂", " subconjunto de "), ("⊃", " superconjunto de "),
    ("∪", " union "), ("∩", " interseccion "),
    ("∅", " conjunto vacío "),
    ("∀", " para todo "), ("∃", " existe "),
    ("¬", " no "), ("∧", " y "), ("∨", " o "),
    # Comparison
    ("≥", " mayor o igual que "), ("≤", " menor o igual que "),
    ("≠", " distinto de "), ("≈", " aproximadamente "),
    ("≡", " equivalente a "), ("∝", " proporcional a "),
    ("≪", " mucho menor que "), ("≫", " mucho mayor que "),
    ("≃", " aproximadamente igual a "), ("∼", " del orden de "),
    # Arithmetic / algebra
    ("±", " mas o menos "), ("∓", " menos o mas "),
    ("×", " por "), ("÷", " dividido "),
    ("√", " raiz de "), ("∞", " infinito "),
    ("∑", " suma de "), ("∏", " producto de "),
    ("∫", " integral de "), ("∂", " parcial de "),
    ("∇", " gradiente "), ("△", " delta "),
    ("⊗", " producto tensorial "), ("\\otimes", " producto tensorial "), ("⊕", " suma directa "),
    ("−", "-"),                          # Unicode minus \u2212 → ASCII hyphen-minus
    # Superscript / subscript digits (common in pypdf extraction)
    ("⁰", "0"), ("¹", "1"), ("²", "2"), ("³", "3"), ("⁴", "4"),
    ("⁵", "5"), ("⁶", "6"), ("⁷", "7"), ("⁸", "8"), ("⁹", "9"),
    ("₀", "0"), ("₁", "1"), ("₂", "2"), ("₃", "3"), ("₄", "4"),
    ("₅", "5"), ("₆", "6"), ("₇", "7"), ("₈", "8"), ("₉", "9"),
]

# Operators / relations that have a natural spoken form in English
_MATH_REPLACEMENTS_EN: list[tuple[str, str]] = [
    # Arrows
    ("→", " implies "), ("←", " from "), ("↔", " if and only if "),
    ("⇒", " implies "), ("⇔", " is equivalent to "),
    ("↑", " up "), ("↓", " down "), ("⇑", " up "), ("⇓", " down "),
    # Set / logic
    ("∈", " in "), ("∉", " not in "),
    ("⊂", " subset of "), ("⊃", " superset of "),
    ("∪", " union "), ("∩", " intersection "),
    ("∅", " empty set "),
    ("∀", " for all "), ("∃", " there exists "),
    ("¬", " not "), ("∧", " and "), ("∨", " or "),
    # Comparison
    ("≥", " greater than or equal to "), ("≤", " less than or equal to "),
    ("≠", " not equal to "), ("≈", " approximately "),
    ("≡", " equivalent to "), ("∝", " proportional to "),
    ("≪", " much less than "), ("≫", " much greater than "),
    ("≃", " approximately equal to "), ("∼", " of the order of "),
    # Arithmetic / algebra
    ("±", " plus or minus "), ("∓", " minus or plus "),
    ("×", " times "), ("÷", " divided by "),
    ("√", " square root of "), ("∞", " infinity "),
    ("∑", " sum of "), ("∏", " product of "),
    ("∫", " integral of "), ("∂", " partial of "),
    ("∇", " gradient of "), ("△", " delta "),
    ("⊗", " tensor product "), ("\\otimes", " tensor product "), ("⊕", " direct sum "),
    ("−", "-"),                          # Unicode minus \u2212 → ASCII hyphen-minus
    # Superscript / subscript digits
    ("⁰", "0"), ("¹", "1"), ("²", "2"), ("³", "3"), ("⁴", "4"),
    ("⁵", "5"), ("⁶", "6"), ("⁷", "7"), ("⁸", "8"), ("⁹", "9"),
    ("₀", "0"), ("₁", "1"), ("₂", "2"), ("₃", "3"), ("₄", "4"),
    ("₅", "5"), ("₆", "6"), ("₇", "7"), ("₈", "8"), ("₉", "9"),
]

# Greek letter phonetic verbalization tables for scientific and engineering prose
_GREEK_REPLACEMENTS_ES: list[tuple[str, str]] = [
    ("α", "alfa"), ("β", "beta"), ("γ", "gamma"), ("δ", "delta"),
    ("ε", "épsilon"), ("ϵ", "épsilon"), ("ζ", "zeta"), ("η", "eta"),
    ("θ", "theta"), ("ϑ", "theta"), ("ι", "iota"), ("κ", "kappa"),
    ("λ", "lambda"), ("μ", "mu"), ("ν", "nu"), ("ξ", "xi"),
    ("π", "pi"), ("ϖ", "pi"), ("ρ", "rho"), ("ϱ", "rho"),
    ("σ", "sigma"), ("ς", "sigma"), ("τ", "tau"), ("υ", "ípsilon"),
    ("φ", "fi"), ("ϕ", "fi"), ("χ", "ji"), ("ψ", "psi"), ("ω", "omega"),
    ("Γ", "Gamma"), ("Δ", "Delta"), ("Θ", "Theta"), ("Λ", "Lambda"),
    ("Ξ", "Xi"), ("Π", "Pi"), ("Σ", "Sigma"), ("Υ", "Ípsilon"),
    ("Φ", "Fi"), ("Ψ", "Psi"), ("Ω", "Omega"),
    ("ħ", "h barra"), ("ℏ", "h barra"),
]

_GREEK_REPLACEMENTS_EN: list[tuple[str, str]] = [
    ("α", "alpha"), ("β", "beta"), ("γ", "gamma"), ("δ", "delta"),
    ("ε", "epsilon"), ("ϵ", "epsilon"), ("ζ", "zeta"), ("η", "eta"),
    ("θ", "theta"), ("ϑ", "theta"), ("ι", "iota"), ("κ", "kappa"),
    ("λ", "lambda"), ("μ", "mu"), ("ν", "nu"), ("ξ", "xi"),
    ("π", "pi"), ("ϖ", "pi"), ("ρ", "rho"), ("ϱ", "rho"),
    ("σ", "sigma"), ("ς", "sigma"), ("τ", "tau"), ("υ", "upsilon"),
    ("φ", "phi"), ("ϕ", "phi"), ("χ", "chi"), ("ψ", "psi"), ("ω", "omega"),
    ("Γ", "Gamma"), ("Δ", "Delta"), ("Θ", "Theta"), ("Λ", "Lambda"),
    ("Ξ", "Xi"), ("Π", "Pi"), ("Σ", "Sigma"), ("Υ", "Upsilon"),
    ("Φ", "Phi"), ("Ψ", "Psi"), ("Ω", "Omega"),
    ("ħ", "h-bar"), ("ℏ", "h-bar"),
]


@dataclass(frozen=True)
class Lexicon:
    """Spoken words for symbols in one language: ``(symbol, words)`` pairs, applied in order.

    ``ket``/``bra``, ``micro_units`` and ``ordinal_indicators`` are used by the language-neutral sanitizer only; the en/es
    sanitizer has its own quantum-notation and unit rules.
    """

    greek: tuple[tuple[str, str], ...]
    math: tuple[tuple[str, str], ...]
    ket: str = "ket"
    bra: str = "bra"
    micro_units: tuple[tuple[str, str], ...] = ()
    # espeak-ng reads '1º', '2ª' (and 'nº' in Portuguese) as ordinals in this language, so keep them.
    ordinal_indicators: bool = False
    # Number reading: the word between the ends of a range ('12-15'), and the words for '°' and '°C'.
    range_word: str = ""
    degrees: tuple[str, str] = ("", "")
    # Abbreviations as (regular expression, words): only unambiguous ones, in safe contexts ('S.' only before a
    # page number, 'f.'/'ff.' only after one). Applied in order.
    abbreviations: tuple[tuple[str, str], ...] = ()
    # Suffix espeak-ng reads as an ordinal after digits ('19ème'): French '2e année', 'XIXe siècle' use it.
    ordinal_suffix: str = ""


def _greek(*names: str, hbar: str) -> tuple[tuple[str, str], ...]:
    """Pair the 24 lower-case letters (and their variant forms) and the capitals with ``names``.

    ``names`` follows the alphabet order: alpha, beta, gamma, delta, epsilon, zeta, eta, theta, iota,
    kappa, lambda, mu, nu, xi, omicron, pi, rho, sigma, tau, upsilon, phi, chi, psi, omega.
    """
    lower = "αβγδεζηθικλμνξοπρστυφχψω"
    upper = "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ"
    assert len(names) == len(lower) == len(upper)
    variants = {"ε": "ϵ", "θ": "ϑ", "π": "ϖ", "ρ": "ϱ", "σ": "ς", "φ": "ϕ"}
    pairs: list[tuple[str, str]] = []
    for low, up, name in zip(lower, upper, names):
        pairs.append((low, name))
        if low in variants:
            pairs.append((variants[low], name))
        # Capitals that look like Latin letters (Α, Β, Ε, ...) are left to the Latin reading.
        if up not in "ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ":
            pairs.append((up, name))
    pairs += [("ħ", hbar), ("ℏ", hbar)]
    return tuple(pairs)


# Sources for the letter names: the Wikipedia articles on the Greek alphabet in each language
# ("Alphabet grec", "Griechisches Alphabet", "Alfabeto greco", "Alfabeto grego"). Every word below was
# checked with the espeak-ng voice of its language (the phonemizer Piper uses): no word switches to
# another language's pronunciation. Where the usual spelling is read as English, a phonetic spelling of the
# same name is used: French 'théta', 'ksi', 'ypsilon'; German 'Mü', 'Nü' (for My, Ny).
_FR = Lexicon(
    greek=_greek(
        "alpha", "bêta", "gamma", "delta", "epsilon", "zêta", "êta", "théta", "iota", "kappa", "lambda", "mu",
        "nu", "ksi", "omicron", "pi", "rhô", "sigma", "tau", "ypsilon", "phi", "khi", "psi", "oméga",
        hbar="h barre",
    ),
    math=(
        ("=", "égale"), ("−", "moins"), ("±", "plus ou moins"), ("×", "fois"), ("÷", "divisé par"),
        ("≤", "inférieur ou égal à"), ("≥", "supérieur ou égal à"), ("<", "inférieur à"), (">", "supérieur à"),
        ("≠", "différent de"), ("≈", "approximativement égal à"), ("≃", "approximativement égal à"),
        ("≡", "équivalent à"), ("∝", "proportionnel à"), ("≪", "très inférieur à"), ("≫", "très supérieur à"),
        ("∼", "de l'ordre de"), ("∈", "appartient à"), ("∉", "n'appartient pas à"), ("⊂", "inclus dans"),
        ("⊆", "inclus dans"), ("∪", "union"), ("∩", "intersection"), ("∀", "pour tout"), ("∃", "il existe"),
        ("∅", "ensemble vide"), ("→", "vers"), ("⇒", "implique"), ("⇔", "équivaut à"), ("↔", "équivaut à"),
        ("∞", "infini"), ("√", "racine de"), ("∑", "somme de"), ("∏", "produit de"), ("∫", "intégrale de"),
        ("∂", "d rond"), ("∇", "nabla"), ("⊗", "produit tensoriel"), ("⊕", "somme directe"),
        ("^", "puissance"),
    ),
    micro_units=(("m", "micromètres"), ("s", "microsecondes"), ("g", "microgrammes"), ("W", "microwatts")),
    range_word="à",
    degrees=("degrés", "degrés Celsius"),
    abbreviations=(
        (r"\bc\.-à-d\.", "c'est-à-dire"), (r"\b[nN]°(?=\s?\d)", "numéro "), (r"\b[Ff]ig\.", "figure"),
        (r"\bpp\.(?=\s?\d)", "pages "), (r"\bp\.(?=\s?\d)", "page "), (r"\bt\.(?=\s?\d)", "tome "),
        (r"\b[Vv]ol\.", "volume"), (r"\b[Cc]hap\.", "chapitre"), (r"\béq\.", "équation"), (r"\b[Cc]f\.", "voir"),
        (r"\bpar ex\.", "par exemple"),
    ),
    ordinal_suffix="ème",
)
_DE = Lexicon(
    greek=_greek(
        "Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta", "Iota", "Kappa", "Lambda", "Mü",
        "Nü", "Xi", "Omikron", "Pi", "Rho", "Sigma", "Tau", "Ypsilon", "Phi", "Chi", "Psi", "Omega",
        hbar="h quer",
    ),
    math=(
        ("=", "gleich"), ("−", "minus"), ("±", "plus minus"), ("×", "mal"), ("÷", "geteilt durch"),
        ("≤", "kleiner oder gleich"), ("≥", "größer oder gleich"), ("<", "kleiner als"), (">", "größer als"),
        ("≠", "ungleich"), ("≈", "ungefähr gleich"), ("≃", "ungefähr gleich"), ("≡", "äquivalent zu"),
        ("∝", "proportional zu"), ("≪", "sehr viel kleiner als"), ("≫", "sehr viel größer als"),
        ("∼", "in der Größenordnung von"), ("∈", "Element von"), ("∉", "nicht Element von"),
        ("⊂", "Teilmenge von"), ("⊆", "Teilmenge von"), ("∪", "vereinigt mit"), ("∩", "geschnitten mit"),
        ("∀", "für alle"), ("∃", "es existiert"), ("∅", "leere Menge"), ("→", "nach"), ("⇒", "daraus folgt"),
        ("⇔", "genau dann, wenn"), ("↔", "genau dann, wenn"), ("∞", "unendlich"), ("√", "Wurzel aus"),
        ("∑", "Summe von"), ("∏", "Produkt von"), ("∫", "Integral von"), ("∂", "partiell d"), ("∇", "Nabla"),
        ("⊗", "Tensorprodukt"), ("⊕", "direkte Summe"),
        ("^", "hoch"),
    ),
    ket="Ket",
    bra="Bra",
    micro_units=(("m", "Mikrometer"), ("s", "Mikrosekunden"), ("g", "Mikrogramm"), ("W", "Mikrowatt")),
    range_word="bis",
    degrees=("Grad", "Grad Celsius"),
    abbreviations=(
        (r"\b[Zz]\.\s?B\.", "zum Beispiel"), (r"\b[Dd]\.\s?h\.", "das heißt"), (r"\b[Uu]\.\s?a\.", "unter anderem"),
        (r"\b[Zz]\.\s?T\.", "zum Teil"), (r"\b[Bb]zw\.", "beziehungsweise"), (r"\b[Uu]sw\.", "und so weiter"),
        (r"\b[Vv]gl\.", "vergleiche"), (r"\b[Ss]og\.", "sogenannt"), (r"\b[Ee]bd\.", "ebenda"), (r"\b[Ee]tc\.", "et cetera"),
        (r"\b[Cc]a\.", "circa"), (r"\b[Ee]vtl\.", "eventuell"), (r"\b[Ii]nsb\.", "insbesondere"), (r"\bHrsg\.", "Herausgeber"),
        (r"\bhrsg\.", "herausgegeben"), (r"\bAufl\.", "Auflage"), (r"\bAnm\.", "Anmerkung"), (r"\bAbb\.", "Abbildung"),
        (r"\bTab\.", "Tabelle"), (r"\bKap\.", "Kapitel"), (r"\bBd\.", "Band"), (r"\bJh\.", "Jahrhundert"),
        (r"\bNr\.", "Nummer"), (r"\bS\.(?=\s?\d)", "Seite "), (r"(?<=\d)\s?ff\.", " fortfolgende"),
        (r"(?<=\d)\s?f\.(?=\s|$)", " folgende"),
    ),
)
_IT = Lexicon(
    greek=_greek(
        "alfa", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa", "lambda", "mi",
        "ni", "csi", "omicron", "pi", "rho", "sigma", "tau", "ipsilon", "fi", "chi", "psi", "omega",
        hbar="acca tagliato",
    ),
    math=(
        ("=", "uguale a"), ("−", "meno"), ("±", "più o meno"), ("×", "per"), ("÷", "diviso"),
        ("≤", "minore o uguale a"), ("≥", "maggiore o uguale a"), ("<", "minore di"), (">", "maggiore di"),
        ("≠", "diverso da"), ("≈", "circa uguale a"), ("≃", "circa uguale a"), ("≡", "equivalente a"),
        ("∝", "proporzionale a"), ("≪", "molto minore di"), ("≫", "molto maggiore di"),
        ("∼", "dell'ordine di"), ("∈", "appartiene a"), ("∉", "non appartiene a"), ("⊂", "contenuto in"),
        ("⊆", "contenuto in"), ("∪", "unione"), ("∩", "intersezione"), ("∀", "per ogni"), ("∃", "esiste"),
        ("∅", "insieme vuoto"), ("→", "verso"), ("⇒", "implica"), ("⇔", "se e solo se"), ("↔", "se e solo se"),
        ("∞", "infinito"), ("√", "radice di"), ("∑", "somma di"), ("∏", "prodotto di"), ("∫", "integrale di"),
        ("∂", "d parziale"), ("∇", "nabla"), ("⊗", "prodotto tensoriale"), ("⊕", "somma diretta"),
        ("^", "elevato a"),
    ),
    micro_units=(("m", "micrometri"), ("s", "microsecondi"), ("g", "microgrammi"), ("W", "microwatt")),
    range_word="a",
    degrees=("gradi", "gradi Celsius"),
    abbreviations=(
        (r"\b[Oo]p\.\s?cit\.", "opera citata"), (r"\bcit\.", "citato"), (r"\b[Cc]fr\.", "confronta"),
        (r"\btrad\.", "traduzione"), (r"\becc\.", "eccetera"), (r"\bpp\.(?=\s?\d)", "pagine "),
        (r"\bpagg?\.(?=\s?\d)", "pagina "), (r"\bp\.(?=\s?\d)", "pagina "), (r"\bn[º°]?\.?(?=\s?\d)", "numero "),
        (r"(?<=\d)\s?ss\.", " seguenti"), (r"\b[Vv]ol\.", "volume"), (r"\b[Cc]ap\.", "capitolo"), (r"\b[Ff]ig\.", "figura"),
    ),
    ordinal_indicators=True,
)
_PT = Lexicon(
    greek=_greek(
        "alfa", "beta", "gama", "delta", "épsilon", "zeta", "eta", "teta", "iota", "capa", "lambda", "mi",
        "ni", "csi", "ômicron", "pi", "rô", "sigma", "tau", "úpsilon", "fi", "qui", "psi", "ômega",
        hbar="h cortado",
    ),
    math=(
        ("=", "igual a"), ("−", "menos"), ("±", "mais ou menos"), ("×", "vezes"), ("÷", "dividido por"),
        ("≤", "menor ou igual a"), ("≥", "maior ou igual a"), ("<", "menor que"), (">", "maior que"),
        ("≠", "diferente de"), ("≈", "aproximadamente igual a"), ("≃", "aproximadamente igual a"),
        ("≡", "equivalente a"), ("∝", "proporcional a"), ("≪", "muito menor que"), ("≫", "muito maior que"),
        ("∼", "da ordem de"), ("∈", "pertence a"), ("∉", "não pertence a"), ("⊂", "contido em"),
        ("⊆", "contido em"), ("∪", "união"), ("∩", "interseção"), ("∀", "para todo"), ("∃", "existe"),
        ("∅", "conjunto vazio"), ("→", "para"), ("⇒", "implica"), ("⇔", "se e somente se"),
        ("↔", "se e somente se"), ("∞", "infinito"), ("√", "raiz de"), ("∑", "soma de"), ("∏", "produto de"),
        ("∫", "integral de"), ("∂", "d parcial"), ("∇", "nabla"), ("⊗", "produto tensorial"),
        ("⊕", "soma direta"),
        ("^", "elevado a"),
    ),
    micro_units=(("m", "micrômetros"), ("s", "microssegundos"), ("g", "microgramas"), ("W", "microwatts")),
    range_word="a",
    degrees=("graus", "graus Celsius"),
    abbreviations=(
        (r"\bpp\.(?=\s?\d)", "páginas "), (r"\bpág\.(?=\s?\d)", "página "), (r"\bp\.(?=\s?\d)", "página "),
        (r"\bn\.(?=\s?\d)", "número "), (r"\b[Vv]ol\.", "volume"), (r"\b[Cc]ap\.", "capítulo"), (r"\b[Ff]ig\.", "figura"),
    ),
    ordinal_indicators=True,
)


LEXICONS: dict[str, Lexicon] = {
    "en": Lexicon(greek=tuple(_GREEK_REPLACEMENTS_EN), math=tuple(_MATH_REPLACEMENTS_EN)),
    "es": Lexicon(greek=tuple(_GREEK_REPLACEMENTS_ES), math=tuple(_MATH_REPLACEMENTS_ES)),
    "fr": _FR,
    "de": _DE,
    "it": _IT,
    "pt": _PT,
}


def lexicon_for(lang: str | None) -> Lexicon | None:
    """Return the lexicon for ``lang`` (region suffixes ignored), or None when the language has none."""
    return LEXICONS.get((lang or "").split("-")[0].split("_")[0].lower())
