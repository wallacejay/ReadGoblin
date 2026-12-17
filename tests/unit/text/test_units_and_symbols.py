"""Units after numbers, ion charges and chi-squared are spoken as words."""
import pytest

from readgoblin.speech.sanitize import sanitize_for_tts


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("10 µM inhibitor, 5 mM EDTA, 20 nM siRNA", "en", "10 micromolar inhibitor, 5 millimolar EDTA, 20 nanomolar siRNA"),
        ("10 µM, 5 mM EDTA", "es", "10 micromolar, 5 milimolar EDTA"),
        ("50 ng/mL and 2 mg/kg", "en", "50 nanograms per milliliter and 2 milligrams per kilogram"),
        ("5 mg/mL de proteína", "es", "5 miligramos por mililitro de proteína"),
        ("1 μg/μL and 50 µL", "en", "1 microgram per microliter and 50 microliters"),
        ("1 µg", "en", "1 microgram"),
        ("1 µg", "es", "1 microgramo"),
        ("a 45 kDa protein, 200 bp", "en", "a 45 kilodaltons protein, 200 base pairs"),
        ("3000 rpm for 10 min", "en", "3000 revolutions per minute for 10 minutes"),
        ("in 2 h, 30 s", "en", "in 2 hours, 30 seconds"),
        ("13.6 eV and 7 TeV", "en", "13.6 electronvolts and 7 teraelectronvolts"),
        ("5 µm, 100 nm, 10 mm", "en", "5 micrometers, 100 nanometers, 10 millimeters"),
        ("3 M HCl", "en", "3 molar HCl"),
        ("T = 300 K and 4.2 K", "en", "T = 300 kelvin and 4.2 kelvin"),
    ],
)
def test_units_after_numbers(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("at 37 °C and 98.6 °F", "en", "at 37 degrees Celsius and 98.6 degrees Fahrenheit"),
        ("a 37 °C", "es", "a 37 grados Celsius"),
        ("at 25 ºC", "en", "at 25 degrees Celsius"),
        ("a 90° angle", "en", "a 90 degrees angle"),
    ],
)
def test_temperatures_and_degrees(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


def test_gravity_g_is_not_grams():
    assert sanitize_for_tts("centrifuged at 12,000 × g", lang="en") == "centrifuged at 12,000 times g"


def test_panel_labels_are_not_units():
    out = sanitize_for_tts("see Fig. 3h and Fig. 4g", lang="en")
    assert out == "see figure 3h and figure 4g"


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("Ca2+ and Na+ and K+ ions", "en", "Ca 2 plus and Na plus and K plus ions"),
        ("Ca2+ y Na+", "es", "Ca 2 más y Na más"),
        ("Ca²⁺ ions", "en", "Ca 2 plus ions"),
    ],
)
def test_ion_charges(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("χ2 = 8.4 and χ² test", "en", "chi squared = 8.4 and chi squared test"),
    ],
)
def test_chi_squared(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


def test_capital_letter_hyphen_number_is_a_name_not_a_subtraction():
    assert sanitize_for_tts("E. coli K-12 and vitamin B-12", lang="en") == "E. coli K 12 and vitamin B 12"
    assert "minus" in sanitize_for_tts("n-1 degrees", lang="en")


def test_plain_digit_exponent_units_read_as_area_or_volume():
    out = sanitize_for_tts("Power was 6.5 mW/cm2 over 10 mm2 and 10 cm3.", lang="en")
    assert "squared" in out and "cubed" in out
    assert "cm2" not in out and "mm2" not in out and "cm3" not in out
    assert "squared" in sanitize_for_tts("flux of 3 W/m2", lang="en")
    assert "squared" in sanitize_for_tts("fluence 20 mJ cm-2", lang="en")


def test_no_space_before_punctuation_after_degrees():
    assert sanitize_for_tts("The angle was 18°. Next.", lang="en") == "The angle was 18 degrees. Next."
    assert "grados." in sanitize_for_tts("Un ángulo de 18°.", lang="es")


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("a 5 V supply", "en", "a 5 volts supply"),
        ("10 kV and 50 mA", "en", "10 kilovolts and 50 milliamperes"),
        ("1 W and 3 W", "en", "1 watt and 3 watts"),
        ("6.5 mW/cm2", "en", "6.5 milliwatts per centimeter squared"),
        ("100 mW/cm^2", "es", "100 milivatios por centímetro al cuadrado"),
        ("a 5 m/s speed", "en", "a 5 meters per second speed"),
        ("at 3 m/s2", "en", "at 3 meters per second squared"),
        ("3 MPa", "es", "3 megapascales"),
        ("1 µA current", "en", "1 microampere current"),
    ],
)
def test_si_units_after_numbers(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


def test_panel_letters_and_plain_lengths_are_left_alone():
    assert sanitize_for_tts("Fig. 5 A shows it", lang="en") == "figure 5 A shows it"
    assert sanitize_for_tts("a 5 m long rod", lang="en") == "a 5 m long rod"


def test_author_initials_after_page_numbers_are_not_units():
    assert sanitize_for_tts("Procedia 36 (2018) 404-410. V.D. Bhavsar, D. Vaghela", lang="en").count("volt") == 0
    assert "joule" not in sanitize_for_tts("pages 834-849. J. Krause, H. Jin", lang="en")
    assert "watt" not in sanitize_for_tts("Sons, 2009. W. Chang and Y. Araki", lang="en")
    assert sanitize_for_tts("a 5 J pulse and 3 V supply", lang="en") == "a 5 joules pulse and 3 volts supply"
