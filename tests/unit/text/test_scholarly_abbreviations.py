"""Abbreviations common in papers and books are expanded; Roman numerals after labels become numbers."""
import pytest

from readgoblin.speech.sanitize import sanitize_for_tts


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Cf. Fig. 2 and cf. Smith", "Compare figure 2 and compare Smith"),
        ("viz. the same, ca. 1900, c. 1850", "namely, the same, circa 1900, circa 1850"),
        ("Dept. of Physics, Univ. of Oxford, Inc., Ltd.", "Department of Physics, University of Oxford, Incorporated, Limited"),
        ("On Jan. 5, Sept. 12 and Dec. 15, 2020.", "On January 5, September 12 and December 15, 2020."),
        ("ed. by J. Smith (Eds.), trans. by Lee, 2nd ed.", "edited by J. Smith (editors), translated by Lee, 2nd edition"),
        ("U.S.A. and U.K. and Ph.D. and M.D.", "U S A and U K and P H D and M D"),
        ("N.B. this, ibid. and op. cit.", "note well this, ibidem and work cited"),
        ("Mt. Everest and tab. 4", "Mount Everest and table 4"),
        ("see App. A", "see Appendix A"),
    ],
)
def test_english_abbreviations(text, expected):
    assert sanitize_for_tts(text, lang="en") == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Cf. Fig. 2 y cf. García", "Compárese figura 2 y compárese García"),
        ("Ud. y Vd. y Uds. y Vds.", "usted y usted y ustedes y ustedes"),
        ("apdo. 2.3 del dpto. de Física", "apartado 2.3 del departamento de Física"),
        ("Univ. de México, S. A., Ltda.", "Universidad de México, sociedad anónima, limitada"),
        ("En el s. XIX y en los ss. XVI-XVII", "En el siglo diecinueve y en los siglos dieciséis a diecisiete"),
        ("siglos XVI y XVII", "siglos dieciséis y diecisiete"),
        ("el 5 de ene. y ene. 2020", "el 5 de enero y enero 2020"),
        ("Fr. Luis, Sta. María, Sto. Tomás", "Fray Luis, Santa María, Santo Tomás"),
        ("N. del T. y N. del E.", "nota del traductor y nota del editor"),
        ("S. M. el Rey", "Su Majestad el Rey"),
    ],
)
def test_spanish_abbreviations(text, expected):
    assert sanitize_for_tts(text, lang="es") == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("CHAPTER XII, Part II, Book III", "en", "CHAPTER 12, Part 2, Book 3"),
        ("Vol. IV and Table II", "en", "volume 4 and Table 2"),
        ("CAPÍTULO XII y Tomo IV, Libro V", "es", "CAPÍTULO 12 y Tomo 4, Libro 5"),
        ("vol. II, t. III, vols. I-III", "es", "volumen 2, tomo 3, volúmenes 1 a 3"),
    ],
)
def test_roman_numerals_after_labels_become_numbers(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


def test_pronoun_i_after_part_is_not_a_numeral():
    out = sanitize_for_tts("In part I played a role. Part I of the book.", lang="en")
    assert out == "In part I played a role. Part 1 of the book."


@pytest.mark.parametrize(
    ("raw", "lang", "expected"),
    [
        ("compárese nota al poema nº 119", "es", "compárese nota al poema número 119"),
        ("poema n.º 119 y N° 7", "es", "poema número 119 y número 7"),
        ("see item n° 4", "en", "see item number 4"),
        ("a 25 ºC y 30° de latitud", "es", "a 25 grados Celsius y 30 grados de latitud"),
    ],
)
def test_numero_abbreviation_with_ordinal_sign(raw, lang, expected):
    assert sanitize_for_tts(raw, lang=lang) == expected
