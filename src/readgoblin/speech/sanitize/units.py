"""SI units, ions and symbols for speech."""

from __future__ import annotations

import re



# --- Units, ions and symbols -------------------------------------------------------------------
_MICRO = "µμ"  # micro sign and Greek mu (NFKC turns the first into the second)
_PREFIXES_EN = {"k": "kilo", "M": "mega", "G": "giga", "m": "milli", "µ": "micro", "μ": "micro", "n": "nano", "p": "pico"}
_PREFIXES_ES = {"k": "kilo", "M": "mega", "G": "giga", "m": "mili", "µ": "micro", "μ": "micro", "n": "nano", "p": "pico"}
# symbol -> (EN singular, EN plural, ES singular, ES plural)
_BASE_UNITS = {
    "g": ("gram", "grams", "gramo", "gramos"),
    "L": ("liter", "liters", "litro", "litros"),
    "l": ("liter", "liters", "litro", "litros"),
    "mol": ("mole", "moles", "mol", "moles"),
}
_EXTRA_UNITS = {
    "nm": ("nanometer", "nanometers", "nanómetro", "nanómetros"),
    "mm": ("millimeter", "millimeters", "milímetro", "milímetros"),
    "cm": ("centimeter", "centimeters", "centímetro", "centímetros"),
    "km": ("kilometer", "kilometers", "kilómetro", "kilómetros"),
    "µm": ("micrometer", "micrometers", "micrómetro", "micrómetros"),
    "μm": ("micrometer", "micrometers", "micrómetro", "micrómetros"),
    "ms": ("millisecond", "milliseconds", "milisegundo", "milisegundos"),
    "µs": ("microsecond", "microseconds", "microsegundo", "microsegundos"),
    "μs": ("microsecond", "microseconds", "microsegundo", "microsegundos"),
    "ns": ("nanosecond", "nanoseconds", "nanosegundo", "nanosegundos"),
    "h": ("hour", "hours", "hora", "horas"),
    "min": ("minute", "minutes", "minuto", "minutos"),
    "s": ("second", "seconds", "segundo", "segundos"),
    "kDa": ("kilodalton", "kilodaltons", "kilodalton", "kilodaltons"),
    "bp": ("base pair", "base pairs", "par de bases", "pares de bases"),
    "kb": ("kilobase", "kilobases", "kilobase", "kilobases"),
    "Mb": ("megabase", "megabases", "megabase", "megabases"),
    "rpm": ("revolutions per minute", "revolutions per minute", "revoluciones por minuto", "revoluciones por minuto"),
    "meV": ("millielectronvolt", "millielectronvolts", "milielectronvoltio", "milielectronvoltios"),
    "eV": ("electronvolt", "electronvolts", "electronvoltio", "electronvoltios"),
    "keV": ("kiloelectronvolt", "kiloelectronvolts", "kiloelectronvoltio", "kiloelectronvoltios"),
    "MeV": ("megaelectronvolt", "megaelectronvolts", "megaelectronvoltio", "megaelectronvoltios"),
    "GeV": ("gigaelectronvolt", "gigaelectronvolts", "gigaelectronvoltio", "gigaelectronvoltios"),
    "TeV": ("teraelectronvolt", "teraelectronvolts", "teraelectronvoltio", "teraelectronvoltios"),
}


# SI units that may carry any prefix (a bare 'A' is left alone: it is usually a panel or label letter)
_SI_UNITS = {
    "W": ("watt", "watts", "vatio", "vatios"),
    "J": ("joule", "joules", "julio", "julios"),
    "V": ("volt", "volts", "voltio", "voltios"),
    "Pa": ("pascal", "pascals", "pascal", "pascales"),
}
_AMPERE_PREFIXES = "mµμn"


def _unit_table() -> dict[str, tuple[str, str, str, str]]:
    table = dict(_EXTRA_UNITS)
    for sym, (es_, ep_, ss_, sp_) in _SI_UNITS.items():
        table[sym] = (es_, ep_, ss_, sp_)
        for pre in "kMGmµμnp":
            en_pre, es_pre = _PREFIXES_EN[pre], _PREFIXES_ES[pre]
            table[f"{pre}{sym}"] = (en_pre + es_, en_pre + ep_, es_pre + ss_, es_pre + sp_)
    for pre in _AMPERE_PREFIXES:
        en_pre, es_pre = _PREFIXES_EN[pre], _PREFIXES_ES[pre]
        table[f"{pre}A"] = (en_pre + "ampere", en_pre + "amperes", es_pre + "amperio", es_pre + "amperios")
    table["m"] = ("meter", "meters", "metro", "metros")  # only used as a denominator or before '/'
    table["h"] = _EXTRA_UNITS["h"]
    for sym, (es_, ep_, ss_, sp_) in _BASE_UNITS.items():
        table[sym] = (es_, ep_, ss_, sp_)
        for pre in "kmµμnp":
            en_pre, es_pre = _PREFIXES_EN[pre], _PREFIXES_ES[pre]
            table[f"{pre}{sym}"] = (en_pre + es_, en_pre + ep_, es_pre + ss_, es_pre + sp_)
    return table


_UNIT_TABLE = _unit_table()
_UNIT_SYMS = "|".join(sorted((re.escape(k) for k in _UNIT_TABLE if k != "m"), key=len, reverse=True))
_DENOM_SYMS = _UNIT_SYMS + "|m"
_NUMBER = r"\d[\d.,]*"
_UNIT_RE = re.compile(
    rf"(?<![\w.,])({_NUMBER})(\s*)({_UNIT_SYMS}|m(?=\s*/))(?:\s*/\s*({_DENOM_SYMS}))?(?![\w°²³/-])"
)
_MOLAR_RE = re.compile(rf"(?<![\w.,])({_NUMBER})\s*([µμmnp]?)M(?![A-Za-z0-9/-])")


def _is_one(number: str, is_en: bool) -> bool:
    try:
        return float(number.replace(",", "") if is_en else number.replace(",", ".")) == 1.0
    except ValueError:
        return False


def _spoken_units(text: str, lang: str = "es") -> str:
    """
    Say units after a number as words: "10 µM" -> "10 micromolar", "50 ng/mL" ->
    "50 nanograms per milliliter", "37 °C" -> "37 degrees Celsius", "4.2 K" -> "4.2 kelvin".

    Only a unit glued to a number is touched, so "g" (gravity) in "12,000 × g" is left alone.
    """
    is_en = bool(lang and lang.lower().startswith("en"))
    per_w = "per" if is_en else "por"
    col = (0, 1) if is_en else (2, 3)
    molar = {"": "molar", "m": "millimolar", "µ": "micromolar", "μ": "micromolar", "n": "nanomolar", "p": "picomolar"}
    molar_es = {"": "molar", "m": "milimolar", "µ": "micromolar", "μ": "micromolar", "n": "nanomolar", "p": "picomolar"}

    def _unit(m: re.Match) -> str:
        num, sp, u1, u2 = m.group(1), m.group(2), m.group(3), m.group(4)
        if not sp and u1 in ("g", "L", "l", "s", "h"):
            return m.group(0)  # "Fig. 3h" is a panel label, not three hours
        if num[-1] in ".," and u1 in ("V", "J", "W"):
            return m.group(0)  # '258. V. Smith': the number ended a sentence and the letter is an initial
        if u1 in ("V", "J", "W") and re.match(r"\.(?:\s*[A-Z]|[A-Z]\.|\d)", m.string[m.end():m.end() + 3]):
            return m.group(0)  # '5 J. Smith' / 'pp. 12 V.D. Kim': an author's initial, not joules or volts
        if m.string[max(0, m.start(1) - 2):m.start(1)].endswith(("∇", "∇^", "∂", "∂ ", "∂^")):
            return m.group(0)  # the Laplacian '∇² V' applies an operator to a potential; it is not '2 volts'
        names = _UNIT_TABLE[u1]
        spoken = names[col[0]] if _is_one(num, is_en) else names[col[1]]
        out = f"{num} {spoken}"
        if u2:
            out += f" {per_w} {_UNIT_TABLE[u2][col[0]]}"
        return out

    text = _UNIT_RE.sub(_unit, text)

    def _molar(m: re.Match) -> str:
        pre = m.group(2)
        if not pre:
            rest = m.string[m.end():m.end() + 40]
            if not re.match(r"\s+[A-Z]|\s*[,.;:)]|\s*$|\s+(?:and|y|of|de|in|en)\b", rest):
                return m.group(0)
        return f"{m.group(1)} {(molar if is_en else molar_es)[pre]}"

    text = _MOLAR_RE.sub(_molar, text)
    celsius = "degrees Celsius" if is_en else "grados Celsius"
    fahrenheit = "degrees Fahrenheit" if is_en else "grados Fahrenheit"
    text = re.sub(rf"({_NUMBER})\s*[°º]\s*C\b", rf"\1 {celsius}", text)
    text = re.sub(rf"({_NUMBER})\s*[°º]\s*F\b", rf"\1 {fahrenheit}", text)
    text = re.sub(rf"(?<![\w.,])({_NUMBER})\s+K(?![A-Za-z0-9/-])", r"\1 kelvin", text)
    text = re.sub(r"(?<![A-Za-z])χ\s*(?:\^\s*2|²|2(?!\d))", "χ squared" if is_en else "χ al cuadrado", text)
    return text


_ION_RE = re.compile(r"\b(Na|K|Ca|Mg|Fe|Zn|Cu|Mn|Li|Cl|Al|Ag|Co|Ni|Cd|Pb|Hg|Cs|Rb|Sr|Ba|Br)(\d?)([+−-])(?![\w+])")


def _spoken_ions(text: str, lang: str = "es") -> str:
    """Charged ions: "Na+" -> "Na plus", "Ca2+" -> "Ca 2 plus", "Cl-" -> "Cl minus"."""
    is_en = bool(lang and lang.lower().startswith("en"))
    plus, minus = ("plus", "minus") if is_en else ("más", "menos")

    def _sub(m: re.Match) -> str:
        charge = plus if m.group(3) == "+" else minus
        digit = f" {m.group(2)}" if m.group(2) else ""
        return f"{m.group(1)}{digit} {charge}"

    return _ION_RE.sub(_sub, text)
