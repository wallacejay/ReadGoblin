"""Replacement tables and constants used by the speech sanitizer."""

from __future__ import annotations

import re

from readgoblin.speech.sanitize.lexicon import (  # noqa: F401 - re-exported under their historical names
    _GREEK_REPLACEMENTS_EN,
    _GREEK_REPLACEMENTS_ES,
    _MATH_REPLACEMENTS_EN,
    _MATH_REPLACEMENTS_ES,
)

# Characters that are pure typographical modifiers used as math hats/accents
_MATH_MODIFIER_STRIP = re.compile(r"[\u02b0-\u02ff]+")

# Emojis, pictographs, dingbats, box-drawing, and presentation selector characters to strip
_EMOJI_PATTERN = re.compile(
    r"[\U0001F000-\U0001FAFF\u2300-\u23FF\u2B50-\u2B55\u2600-\u27BF\uFE00-\uFE0F\u200D\u20E3"
    r"\u2500-\u257F\u2580-\u259F\u25A0-\u25FF]+",
    re.UNICODE,
)

# Unambiguous technical, institutional, and organizational initialisms
# Spelled with spaces so speech engines synthesize letter-by-letter without subtraction confusion.
_INITIALISMS_EN: dict[str, str] = {
    # Tech & Computing
    "API": "A P I", "UI": "U I", "UX": "U X", "CLI": "C L I", "GUI": "G U I",
    "CPU": "C P U", "GPU": "G P U", "RAM": "R A M", "ROM": "R O M",
    "SSD": "S S D", "HDD": "H D D", "OS": "O S", "IP": "I P",
    "PDF": "P D F", "HTML": "H T M L", "CSS": "C S S", "JS": "J S",
    "URL": "U R L", "HTTP": "H T T P", "HTTPS": "H T T P S",
    "TTS": "T T S", "LLM": "L L M", "NLP": "N L P", "ML": "M L", "AI": "A I",
    # Organizations & Government
    "FBI": "F B I", "CIA": "C I A", "NSA": "N S A", "MIT": "M I T",
    "USA": "U S A", "UK": "U K", "EU": "E U", "UN": "U N",
    # Business & Roles
    "CEO": "C E O", "CTO": "C T O", "CFO": "C F O", "COO": "C O O",
    "HR": "H R", "PR": "P R",
    # Everyday
    "DIY": "D I Y", "FAQ": "F A Q", "ASAP": "A S A P", "ETA": "E T A",
    "ID": "I D", "VIP": "V I P", "IQ": "I Q",
}

_INITIALISMS_ES: dict[str, str] = {
    # Doble letra y plurales
    "EE.UU.": "Estados Unidos",
    "EE. UU.": "Estados Unidos",
    "EEUU": "Estados Unidos",
    "CC.AA.": "Comunidades Autónomas",
    "CC. AA.": "Comunidades Autónomas",
    "CCAA": "Comunidades Autónomas",
    "FF.AA.": "Fuerzas Armadas",
    "FF. AA.": "Fuerzas Armadas",
    "FFAA": "Fuerzas Armadas",
    "RR.HH.": "Recursos Humanos",
    "RR. HH.": "Recursos Humanos",
    "RRHH": "Recursos Humanos",
    "JJ.OO.": "Juegos Olímpicos",
    "JJ. OO.": "Juegos Olímpicos",
    "JJOO": "Juegos Olímpicos",
    # Instituciones y Gobierno
    "ONU": "O N U",
    "UE": "U E",
    "OMS": "O M S",
    "OEA": "O E A",
    "FMI": "F M I",
    "BCE": "B C E",
    "CSIC": "C S I C",
    "BOE": "B O E",
    "INE": "I N E",
    "SAT": "S A T",
    "IMSS": "I M S S",
    "ISSSTE": "I S S S T E",
    "CFE": "C F E",
    "SEP": "S E P",
    "SRE": "S R E",
    "INDEC": "I N D E C",
    "CONICET": "C O N I C E T",
    "RAE": "R A E",
    "INEGI": "I N E G I",
    "SEDENA": "S E D E N A",
    "DNI": "D N I",
    "NIE": "N I E",
    "NIF": "N I F",
    "CIF": "C I F",
    "CURP": "C U R P",
    "RFC": "R F C",
    # Economía y Finanzas
    "PIB": "P I B",
    "IVA": "I V A",
    "IRPF": "I R P F",
    "IPC": "I P C",
    # Biología y Medicina
    "ADN": "A D N",
    "ARN": "A R N",
    "VIH": "V I H",
    "ONG": "O N G",
    # Tecnología y Telecomunicaciones
    "TIC": "T I C",
    "TDT": "T D T",
    "ITV": "I T V",
    "BBDD": "B B D D",
    "BD": "B D",
    # Física Cuántica, Circuitos y Óptica
    "QED": "Q E D",
    "cQED": "C Q E D",
    "CQED": "C Q E D",
    "RWA": "R W A",
    "GRWA": "G R W A",
    "QRM": "Q R M",
    "AQRM": "A Q R M",
    "JC": "J C",
    "TC": "T C",
    "USC": "U S C",
    "DSC": "D S C",
    "CPB": "C P B",
    "EIT": "E I T",
    "BEC": "B E C",
    "QND": "Q N D",
    "EPR": "E P R",
    "GHZ": "G H Z",
    "FWHM": "F W H M",
    "SNR": "S N R",
    "AOM": "A O M",
    "EOM": "E O M",
    "AWG": "A W G",
    "FPGA": "F P G A",
    "MW": "M W",
    "RF": "R F",
    "CW": "C W",
    "WKB": "W K B",
    "BCS": "B C S",
    "DFT": "D F T",
    "FFT": "F F T",
    "ODE": "O D E",
    "PDE": "P D E",
    # Acrónimos Léxicos (pronunciados como palabras completas)
    "SQUID": "Skuid",
    "SQUIDs": "Skuids",
    "PYME": "pyme",
    "PYMES": "pymes",
    "pymes": "pymes",
    "SIDA": "sida",
    "UNAM": "Unam",
    "UBA": "Uba",
    "CONACYT": "Conacyt",
    "MERCOSUR": "Mercosur",
    "UNESCO": "Unesco",
    "UNICEF": "Unicef",
    "OVNI": "ovni",
    "OVNIs": "ovnis",
    "MOF": "M O F",
    # Shared technical initialisms
    "API": "A P I", "UI": "U I", "UX": "U X", "CPU": "C P U", "GPU": "G P U",
    "PDF": "P D F", "HTML": "H T M L", "CSS": "C S S", "URL": "U R L",
    "RAM": "R A M", "ROM": "R O M", "SSD": "S S D", "HDD": "H D D",
    "TTS": "T T S", "LLM": "L L M", "IA": "I A", "FAQ": "F A Q",
    "VIP": "V I P", "DIY": "D I Y",
}

# ---------------------------------------------------------------------------
# Multidisciplinary Scientific Names and Technical Loanwords (Spanish TTS)
# ---------------------------------------------------------------------------
_LOANWORDS_AND_NAMES_ES: dict[str, str] = {
    # Física Cuántica, Óptica y Modelos Teóricos
    "Jaynes-Cummings": "Yéins Cámings",
    "Tavis-Cummings": "Távis Cámings",
    "Bloch-Siegert": "Bloj-Síguert",
    "Josephson": "Yósefson",
    "Rayleigh": "Réili",
    "Feynman": "Fáinman",
    "Hawking": "Jóquin",
    "Haroche": "Arósh",
    "Wineland": "Wáinland",
    "Kippenberg": "Kípenberg",
    "Schoelkopf": "Shélkopf",
    "Devoret": "Devoré",
    "Girvin": "Guírvin",
    "Schrieffer-Wolff": "Shrífer-Wolf",
    "Bogoliubov": "Bogoliúbov",
    "Purcell": "Pérsel",
    "Dicke": "Díke",
    "Glauber": "Gláuber",
    "Wigner": "Víguener",
    "Poynting": "Póinting",
    "Rabi": "Rábi",
    "Braak": "Brák",
    # Científicos Clásicos y Matemáticos
    "Euler": "Óiler",
    "Fourier": "Furié",
    "Laplace": "Laplás",
    "Cauchy": "Coshí",
    "Noether": "Néter",
    "Riemann": "Ríman",
    "Gauss": "Gaus",
    "Poincaré": "Puancaré",
    "Boltzmann": "Bóltsman",
    "Planck": "Plank",
    "Hubble": "Jabl",
    "Gödel": "Guédel",
    "Turing": "Tiúring",
    "Pasteur": "Pastér",
    "Darwin": "Dárwin",
    "Curie": "Kiu-rí",
    # Literatura
    "Edgar Allan Poe": "Édgar Állan Pou",
    "Poe": "Pou",
    "Shakespeare": "Shékspir",
    # Hardware y Dispositivos Cuánticos
    "two-level–bosonic-mode": "tu-lévl-bosónic-móud",
    "two-level-bosonic-mode": "tu-lévl-bosónic-móud",
    "two-level system": "tu-lévl sístem",
    "two-level": "tu-lévl",
    "qubit-cavity": "kiúbit-cáviti",
    "qubit": "kiúbit",
    "qubits": "kiúbits",
    "single-mode spin-boson model": "síngl-móud spin-boson módel",
    "single-mode": "síngl-móud",
    "spin-boson model": "modelo espín-bosón",
    "spin-boson": "espín-bosón",
    "bosonic mode": "bosónic móud",
    "bosonic-mode": "bosónic-móud",
    "bosonic": "bosónico",
    "cavity QED": "cáviti kiú-i-di",
    "circuit QED": "sérkit kiú-i-di",
    "cavity": "cáviti",
    "circuit": "sérkit",
    "driving": "dráiving",
    "trapped ions": "trapt áions",
    "trapped ion": "trapt áion",
    "Josephson junctions": "Yósefson dzyonkshons",
    "Josephson junction": "Yósefson dzyonkshon",
    "Cooper-pair box": "caja de pares de Cúper",
    "Cooper pairs": "pares de Cúper",
    "Cooper pair": "par de Cúper",
    "Cooper": "Cúper",
    "electromechanics": "electromecánica",
    "CQED": "se-kiú-i-di",
    "Wallace": "Uálas",
    "Pirkkalainen": "Pírkaláinen",
    "Paper.tex": "péiper punto tec",
    "transmon": "tránsmon",
    "transmons": "tránsmons",
    "fluxonium": "fluxónium",
    "stripline": "stríplain",
    "back-action": "bak-ákshon",
    "trade-off": "tréid-of",
    "sideband": "sáidband",
    "blue sideband": "banda lateral azul",
    "red sideband": "banda lateral roja",
    "squeezing": "skuízing",
    "squeezed": "comprimido",
    "dressed states": "estados vestidos",
    "ground state": "estado fundamental",
    "dark state": "estado oscuro",
    "bright state": "estado brillante",
    "dephasing": "defasaje",
    "ansatz": "ánsats",
    "Fock states": "estados de Fók",
    # Computación, IA y Metodología
    "machine learning": "machín lérning",
    "deep learning": "dip lérning",
    "dataset": "dátaset",
    "datasets": "dátasets",
    "overfitting": "overfíting",
    "underfitting": "anderfíting",
    "backpropagation": "bakpropagáishon",
    "embedding": "embéding",
    "embeddings": "embédings",
    "fine-tuning": "fain-tiúning",
    "prompt": "prompt",
    "prompts": "prompts",
    "transformer": "transfórmer",
    "pipeline": "páipláin",
    "framework": "fréimwork",
    "benchmark": "bénchmark",
    "benchmarks": "bénchmarks",
    "clustering": "clústering",
    "manifold": "mánifold",
    "online": "onláin",
    "peer-to-peer": "píer tu píer",
    "open source": "código abierto",
    "paper": "péiper",
    # Biología y Medicina
    "CRISPR": "Crísper",
    "CRISPR-Cas9": "Crísper Cas 9",
    "primer de PCR": "práimer de P-C-R",
    "primers": "práimers",
    "Western blot": "Wéstern blot",
    "wild type": "wáild taip",
    "knockout": "nókaut",
    "pathway": "vía",
    "screening": "escríning",
    # Química y Materiales
    "bandgap": "bándgap",
    "graphene": "grafeno",
    "spin-coating": "espín cóating",
    "quenching": "cuénching",
    "annealing": "aníling",
    "doping": "dopaje",
    "cross-linking": "crós-línking",
    "buffer": "búfer",
    "chiral": "quiral",
    "chirality": "quiralidad",
    # Astrofísica
    "redshift": "corrimiento al rojo",
    "blueshift": "corrimiento al azul",
    "pulsar": "púlsar",
    "quasar": "cuásar",
    "Big Bang": "Big Bang",
    "dark matter": "materia oscura",
}


# ---------------------------------------------------------------------------
# Typographic character replacements (Base + Language Specific)
# ---------------------------------------------------------------------------
_TYPOGRAPHIC_BASE: list[tuple[str, str]] = [
    # Smart / curly quotes → straight quotes
    ("\u201c", '"'), ("\u201d", '"'),    # " "
    ("\u201e", '"'), ("\u201f", '"'),    # „ ‟
    ("\u2018", "'"), ("\u2019", "'"),    # ' '
    ("\u201a", "'"), ("\u201b", "'"),    # ‚ ‛
    ("\u2039", "'"), ("\u203a", "'"),    # ‹ ›
    # Dashes → comma pause (handle both spaced and unspaced variants)
    ("\u2014", ", "),   # — em-dash
    ("\u2013", ", "),   # – en-dash
    ("\u2012", ", "),   # ‒ figure dash
    ("\u2015", ", "),   # ― horizontal bar
    ("\u2010", "-"),    # ‐ hyphen
    ("\u2011", "-"),    # ‑ non-breaking hyphen
    # Ellipsis
    ("\u2026", "..."),  # …
    # Bullets and list markers
    ("\u2022", " "),    # • bullet
    ("\u2023", " "),    # ‣ triangular bullet
    ("\u2043", " "),    # ⁃ hyphen bullet
    ("\u00b7", " "),    # · middle dot
    ("\u25cf", " "),    # ● black circle
    ("\u25e6", " "),    # ◦ white bullet
    # Typographic / editorial symbols
    ("\u00a9", " "),            # © copyright
    ("\u00ae", " "),            # ® registered
    ("\u2122", " "),            # ™ trademark
    ("\u00b6", " "),            # ¶ pilcrow
    # Currency
    ("\u20ac", " euros "),      # €
    ("\u00a5", " yen "),        # ¥
    ("\u00a2", " cents "),      # ¢
    # Whitespace variants → regular space
    ("\u00a0", " "),    # non-breaking space
    ("\u202f", " "),    # narrow NBSP
    ("\u2009", " "),    # thin space
    ("\u2008", " "),    # punctuation space
    ("\u2007", " "),    # figure space
    ("\u2006", " "),    # six-per-em space
    # Zero-width characters → remove entirely
    ("\u200b", ""),     # zero-width space
    ("\u200c", ""),     # zero-width non-joiner
    ("\u200d", ""),     # zero-width joiner
    ("\ufeff", ""),     # BOM / zero-width no-break space
]

_TYPOGRAPHIC_LANG_EN: list[tuple[str, str]] = [
    ("\u00a7", " section "),    # § section sign
    ("\u2116", " number "),     # № numero sign
    ("\u2030", " per mil "),    # ‰ per mille
    ("\u00a3", " pounds "),     # £
    ("\u00b0", " degrees "),    # °
]

_TYPOGRAPHIC_LANG_ES: list[tuple[str, str]] = [
    ("\u00a7", " sección "),    # § section sign
    ("\u2116", " número "),     # № numero sign
    ("\u2030", " por mil "),    # ‰ per mille
    ("\u00a3", " libras "),     # £
    ("\u00b0", " grados "),     # °
]

# Final safety net: strip any character that cannot be safely processed by the
# TTS phonemizer. Keeps printable ASCII (0x20–0x7E), newlines, the common
# Latin Extended range (U+00C0–U+024F), and explicitly preserves Spanish inverted
# punctuation and angle quotes (¿, ¡, «, », º, ª).
_TTS_SAFE_CHARS = re.compile(r"[^\x20-\x7E\n\r\u00A1\u00BF\u00AB\u00BB\u00BA\u00AA\u00C0-\u024F]+")


# A run of text is considered "math-heavy" if more than this fraction of
# non-space characters are mathematical Unicode symbols.
_MATH_DENSITY_THRESHOLD = 0.35

# Symbol categories that count as "math" for density estimation
_MATH_UNICODE_CATEGORIES = frozenset({"Sm", "So"})  # Math symbol, Other symbol

# Extra characters that count toward math density
_MATH_EXTRA_CHARS = frozenset("=+-*/^_<>|\\{}[]|δξχψφΨΦωΩαβγΓΔΘλΛμνπΠρστΥΦΧΩ")

# The placeholder the TTS will read for dense math blocks
_MATH_PLACEHOLDER_ES = "[ecuación]"
_MATH_PLACEHOLDER_EN = "[equation]"
_MATH_PLACEHOLDER = _MATH_PLACEHOLDER_ES
