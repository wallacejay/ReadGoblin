"""ISO dates are spoken as dates; glued footnote numbers are dropped without touching identifiers."""
import pytest

from readgoblin.speech.sanitize import sanitize_for_tts


@pytest.mark.parametrize(
    ("raw", "lang", "expected"),
    [
        ("Published 2020-12-05 in Nature.", "en", "Published December 5, 2020 in Nature."),
        ("Publicado el 2020-12-05 en Nature.", "es", "Publicado el 5 de diciembre de 2020 en Nature."),
        ("Range 2020-2021 kept.", "en", "Range 2020 to 2021 kept."),
    ],
)
def test_iso_dates(raw, lang, expected):
    assert sanitize_for_tts(raw, lang=lang) == expected


@pytest.mark.parametrize(
    ("raw", "lang", "expected"),
    [
        ("The gene is tightly regulated1,2 in cells.", "en", "The gene is tightly regulated in cells."),
        ("as noted by the editor.1 Next sentence.", "en", "as noted by the editor. Next sentence."),
        ("Sobre la regulación1,2 y la acción3.", "es", "Sobre la regulación y la acción."),
    ],
)
def test_footnote_markers_removed(raw, lang, expected):
    assert sanitize_for_tts(raw, lang=lang) == expected


@pytest.mark.parametrize(
    "raw",
    ["Use base64 and html5 with python3 and sha256 on il2.", "pH 7.4 and x2 and 3D.", "CO2 and H2O at B12."],
)
def test_identifiers_and_chemistry_untouched(raw):
    assert sanitize_for_tts(raw, lang="en") == raw


@pytest.mark.parametrize(
    ("raw", "lang", "expected"),
    [
        ("These dyes are bright,25,26 and photostable.", "en", "These dyes are bright, and photostable."),
        ("as shown in early studies;7 later work disagreed.", "en", "as shown in early studies; later work disagreed."),
        (
            "This holds for every sample.11–16 Further tests confirm it.",
            "en",
            "This holds for every sample. Further tests confirm it.",
        ),
        ("Smith et al.83 measured the decay.", "en", "Smith and others measured the decay."),
        ("Les protéines,12 et les lipides.", "fr", "Les protéines, et les lipides."),
        ("Die Proteine,4 und Lipide.", "de", "Die Proteine, und Lipide."),
    ],
)
def test_note_numbers_after_punctuation_ranges_and_et_al_are_removed(raw, lang, expected):
    assert sanitize_for_tts(raw, lang=lang) == expected


@pytest.mark.parametrize("raw", ["Values 2,3 and x,4 stay.", "The ratio,1:2 holds.", "in 2020,3 cases were seen."])
def test_numbers_that_are_not_note_markers_stay(raw):
    assert sanitize_for_tts(raw, lang="en") == raw


def test_footnote_range_marker_removed():
    assert sanitize_for_tts("noise propagates3-5 and more.", lang="en") == "noise propagates and more."


def test_footnote_marker_at_end_of_paragraph_removed():
    assert sanitize_for_tts("provide good performance for photon pair generation.60", lang="en") == (
        "provide good performance for photon pair generation."
    )
    assert sanitize_for_tts("See Eq.12 and version 3.10 now.", lang="en") == "See equation 12 and version 3.10 now."


def test_plural_word_with_glued_note_number():
    assert sanitize_for_tts("measured by integrated interferometers29 and chips25.", lang="en") == (
        "measured by integrated interferometers and chips."
    )


@pytest.mark.parametrize(
    ("raw", "lang", "expected"),
    [
        ("Signals in the cortex143-147 were weak.", "en", "Signals in the cortex were weak."),
        ("As shown by Miller12,15 the field grows.", "en", "As shown by Miller the field grows."),
        ("Il campo magnetico11,12 cresce.", "it", "Il campo magnetico cresce."),
    ],
)
def test_note_number_lists_glued_to_any_word_are_removed(raw, lang, expected):
    assert sanitize_for_tts(raw, lang=lang) == expected


@pytest.mark.parametrize("raw", ["Use log10 for scale.", "It costs about1,000 units.", "The order was step5,3 here."])
def test_single_glued_numbers_and_non_note_lists_stay(raw):
    assert sanitize_for_tts(raw, lang="en") == raw


def test_verse_lines_get_a_pause_but_prose_and_punctuated_lines_do_not():
    verse = "Cruzando el portico de mi casa, entras majestuoso,\nCon tus furias\nY los laudes y pavones\nDe todo el decoro."
    out = sanitize_for_tts(verse, lang="es")
    assert "furias," in out and "pavones," in out and "majestuoso,," not in out
    prose = "Una linea normal\nque continua en minuscula\ny sigue asi\nhasta el final."
    assert "," not in sanitize_for_tts(prose, lang="es")
