"""Tests for the language-neutral speech sanitizer used by languages without a dedicated one.

The Spanish and English paths are frozen separately by ``test_sanitize_language_golden.py``.
"""

import pytest

from readgoblin.speech.reading_options import ReadingOptions
from readgoblin.speech.sanitize import sanitize_for_tts
from readgoblin.text.languages import LANGUAGES, SupportedLanguage

KEEP_LINKS = ReadingOptions(skip_links=False, skip_emails=False, strip_footnote_marks=False, spell_dates=False)


@pytest.fixture(autouse=True)
def _fresh_cache():
    """The sanitizer caches by (text, lang, options); tests change what a language code means."""
    sanitize_for_tts.cache_clear()
    yield
    sanitize_for_tts.cache_clear()


def fr(text, options=None):
    return sanitize_for_tts(text, lang="fr", options=options or ReadingOptions())


def test_empty_text_is_returned_unchanged():
    assert fr("") == ""


def test_no_spanish_or_english_words_are_injected():
    out = fr("5 € et 10 ¥, 500 - 200, x - y, 2020-12-05, 1.º, Nº 7, 3 m/s2, a → b, E. coli.")
    for word in ("euros", "yen", "menos", "minus", "número", "number", "diciembre", "December", "primer", "to "):
        assert word not in out, word


def test_numbers_and_decimal_commas_are_left_alone():
    assert fr("3,14 et 1.234,56 et 1e-5") == "3,14 et 1.234,56 et 1e-5"
    assert fr("a,b") == "a, b"


def test_iso_dates_are_not_verbalized():
    assert fr("2020-12-05") == "2020-12-05"


def test_accented_latin_letters_survive():
    text = "Straße, çà, œuvre, naïve, Łódź, São Paulo, año"
    assert fr(text) == text


def test_spaced_dash_between_words_becomes_a_pause_but_not_between_digits():
    assert fr("le chat - noir - dort") == "le chat, noir, dort"
    assert fr("10 - 5") == "10 - 5"


def test_unicode_dashes_and_quotes_are_normalized():
    assert fr("«Oui» — dit-il “ok”") == '«Oui», dit-il "ok"'


def test_a_dash_pause_leaves_no_stray_space_before_the_comma():
    assert fr("Oui — non") == "Oui, non"
    assert fr("Oui—non") == "Oui, non"


def test_control_characters_and_emojis_are_removed():
    assert fr("a\x00b 😀 c") == "ab c"


def test_dieresis_is_recombined():
    assert fr("Schr¨odinger") == "Schrödinger"


def test_markdown_is_stripped_without_spoken_placeholders():
    out = fr("# Titre\n\n```py\nx = 1\n```\n\n> citation\n\n- [x] fait\n\n`code` et texte")
    assert "Titre" in out and "citation" in out and "fait" in out and "code et texte" in out
    assert "x = 1" not in out and "block" not in out.lower() and "bloque" not in out.lower()
    assert "```" not in out and "#" not in out and "`" not in out


def test_links_follow_the_skip_links_rule():
    text = "voir https://example.com/a?b=1 et www.site.org ici, doi:10.1234/abc.def fin"
    out = fr(text, ReadingOptions(skip_links=True))
    assert "example" not in out and "www" not in out and "10.1234" not in out
    assert "voir" in out and "ici" in out and "fin" in out
    assert "https://example.com/a?b=1" in fr(text, KEEP_LINKS)


def test_emails_follow_the_skip_emails_rule():
    text = "écrire à jean.dupont@exemple.fr maintenant"
    assert "@" not in fr(text, ReadingOptions(skip_emails=True))
    assert "jean.dupont@exemple.fr" in fr(text, ReadingOptions(skip_emails=False))


def test_footnote_marks_follow_the_strip_footnote_marks_rule():
    assert fr("regulated1,2 text", ReadingOptions(strip_footnote_marks=True)) == "regulated text"
    assert fr("regulated1,2 text", ReadingOptions(strip_footnote_marks=False)) == "regulated1,2 text"


def test_spaces_and_blank_lines_are_collapsed():
    assert fr("a   b\t\tc\n\n\n\nd") == "a b c\n\nd"


@pytest.mark.parametrize("lang", ["fr", "FR", "de", "pt-BR", "it"])
def test_any_unregistered_two_letter_code_takes_the_generic_path(lang):
    # A probe without language-specific symbols: since the symbol lexicons, the neutral path reads each
    # language with its own words, but a date is still left unverbalized on all of them.
    assert sanitize_for_tts("Version 5 - 2020-12-05", lang=lang, options=ReadingOptions()) == fr("Version 5 - 2020-12-05")


def test_registering_a_sanitizer_switches_the_language_to_the_specific_path(monkeypatch):
    assert fr("Nº 5") == "No 5"
    monkeypatch.setitem(LANGUAGES, "fr", SupportedLanguage("fr", "French", has_rules=True, has_sanitizer=True))
    sanitize_for_tts.cache_clear()
    assert fr("Nº 5") == "número 5"


def test_spanish_and_english_do_not_take_the_generic_path():
    opts = ReadingOptions()
    assert sanitize_for_tts("Nº 5", lang="es", options=opts) == "número 5"
    assert sanitize_for_tts("Nº 5", lang="en", options=opts) == "number 5"
    assert sanitize_for_tts("Nº 5", lang=None, options=opts) == "número 5"


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("Le modèle classique [1], bien connu.", "fr", "Le modèle classique, bien connu."),
        ("Siehe frühere Arbeiten [12][13] und mehr.", "de", "Siehe frühere Arbeiten und mehr."),
        ("Il risultato [4-7] è noto.", "it", "Il risultato è noto."),
        ("O método proposto [2, 5–8] funciona.", "pt", "O método proposto funciona."),
        ("Publicado em maio de 1923 [29], o texto.", "pt", "Publicado em maio de 1923, o texto."),
        ("[7] La suite du texte.", "fr", "La suite du texte."),
    ],
)
def test_bracketed_citation_numbers_are_dropped(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang, options=ReadingOptions()) == expected


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("Pour tout x dans l'intervalle [1, 2] on a f.", "fr"),
        ("Die Matrix [0, 1] bleibt.", "de"),
        ("Der Wert 3 [4] bleibt.", "de"),
        ("Auteur, Titre, 2020 [1934], Paris.", "fr"),
    ],
)
def test_intervals_and_brackets_after_numbers_are_kept(text, lang):
    assert sanitize_for_tts(text, lang=lang, options=ReadingOptions()) == text


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("|ψ⟩ = α|0⟩ + β|1⟩", "fr", "ket psi égale alpha ket 0 + bêta ket 1"),
        ("⟨φ|ψ⟩ ≤ 1 für alle x ∈ A.", "de", "Bra Phi Ket Psi kleiner oder gleich 1 für alle x Element von A."),
        ("Lo spessore è di 5 μm e Δt ≈ 2 s.", "it", "Lo spessore è di 5 micrometri e delta t circa uguale a 2 s."),
        ("O estado |Ψ⟩ ⊗ |0⟩ tem σ = 1.", "pt", "O estado ket psi produto tensorial ket 0 tem sigma igual a 1."),
        ("Avec ħω → ∞.", "fr", "Avec h barre oméga vers infini."),
        ("Si x < 3 et y > 2, alors a=b.", "fr", "Si x inférieur à 3 et y supérieur à 2, alors a égale b."),
    ],
)
def test_symbols_are_read_with_the_words_of_the_language(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang, options=ReadingOptions()) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Le cas x<y et <b>gras</b> ici.",  # no spaces or digits around: not clearly a relation
        "Cas |x| et a == b.",  # absolute value and '==' stay as they are
    ],
)
def test_ambiguous_ascii_signs_are_left_alone(text):
    assert fr(text) == text


def test_greek_words_are_not_spelled_letter_by_letter():
    out = fr("Le mot λόγος et la lettre λ.")
    assert "lambda" in out and out.count("lambda") == 1 and "omicron" not in out


def test_links_keep_their_symbols_when_they_are_spoken():
    assert "a?b=1" in fr("voir https://example.com/a?b=1 fin", KEEP_LINKS)


def test_a_language_without_a_lexicon_still_drops_the_symbols():
    out = sanitize_for_tts("x ∈ A et α.", lang="nl", options=ReadingOptions())
    assert "∈" not in out and "α" not in out and "alpha" not in out


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("Ω Non verrà proposta.", "it", "Non verrà proposta."),
        ("Due casi: Ω 1) Se la MQ.", "it", "Due casi: 1) Se la MQ."),
        ("Il valore Ω è noto.", "it", "Il valore omega è noto."),
        ("Soit α la constante.", "fr", "Soit alpha la constante."),
    ],
)
def test_a_greek_letter_used_as_a_bullet_is_dropped(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang, options=ReadingOptions()) == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("A 3ª edição e o nº 5.", "pt", "A 3ª edição e o nº 5."),
        ("O n.º 7 e o 1.º lugar.", "pt", "O nº 7 e o 1º lugar."),
        ("Il 2º capitolo.", "it", "Il 2º capitolo."),
    ],
)
def test_ordinal_indicators_reach_the_voice(text, lang, expected):
    """espeak-ng reads '1º'/'2ª'/'nº' as ordinals and 'número'; they must not become a plain 'o'/'a'."""
    assert sanitize_for_tts(text, lang=lang, options=ReadingOptions()) == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("Voir les pages 12-15 et 1990–2000.", "fr", "Voir les pages 12 à 15 et 1990 à 2000."),
        ("O estudo (1997-98) e as páginas 225-27.", "pt", "O estudo (1997 a 1998) e as páginas 225 a 227."),
        ("Die Seiten 12–15 im Band.", "de", "Die Seiten 12 bis 15 im Band."),
        ("p < 0.01 e 2.3±0.6 com 2.3 %.", "pt", "p menor que 0,01 e 2,3 mais ou menos 0,6 com 2,3 %."),
        ("Il fait 20°C, angle de 45°.", "fr", "Il fait 20 degrés Celsius, angle de 45 degrés."),
        ("Es gilt 10^5.", "de", "Es gilt 10 hoch 5."),
        ("Due condizioni: 1° deve, 2° può; ruotato di 45° e a 20°C; 2°ed.", "it",
         "Due condizioni: 1º deve, 2º può; ruotato di 45 gradi e a 20 gradi Celsius; 2º ed."),
        ("Angles de 2° et 30° ici.", "fr", "Angles de 2 degrés et 30 degrés ici."),
    ],
)
def test_ranges_decimals_degrees_and_powers_are_read_with_the_words_of_the_language(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang, options=ReadingOptions()) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Le facteur 2-1 ici.",  # a subtraction, not a range
        "Date 2020-12-05 et ISBN 978-3-16.",  # chains of numbers
        "La figure 1.6 et l'équation (6.40).",  # section, figure and equation numbers keep their point
        "COVID-19 et H2-3.",
    ],
)
def test_numbers_that_are_not_ranges_or_decimals_stay(text):
    assert fr(text) == text


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("Vgl. S. 12 ff. und Bd. 3 usw.", "de", "vergleiche Seite 12 fortfolgende und Band 3 und so weiter."),
        ("Das ist z.B. bzw. d. h. Nr. 5.", "de", "Das ist zum Beispiel beziehungsweise das heißt Nummer 5."),
        ("Cf. p. 12, pp. 3-5, Fig. 2 et le n° 4.", "fr", "voir page 12, pages 3 à 5, figure 2 et le numéro 4."),
        ("Cfr. p. 12, op. cit., ecc.", "it", "confronta pagina 12, opera citata, eccetera."),
        ("Cap. 2, p. 12.", "pt", "capítulo 2, página 12."),
        ("Vedi (cap.6) e (fig.1).", "it", "Vedi (capitolo 6) e (figura 1)."),
    ],
)
def test_common_abbreviations_are_expanded(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang, options=ReadingOptions()) == expected


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("Wie S. Freud schrieb.", "de"),  # 'S.' is a page only before a number
        ("Le seuil p < 5 reste.", "fr"),  # 'p' without a full stop is not a page
    ],
)
def test_abbreviation_lookalikes_stay(text, lang):
    out = sanitize_for_tts(text, lang=lang, options=ReadingOptions())
    assert "Seite" not in out and "page" not in out


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("La 4e Année et la 2e édition.", "La 4ème Année et la 2ème édition."),
        ("Au XIXème siècle, à la fin du XXe, puis le Ve siècle.", "Au 19ème siècle, à la fin du 20ème, puis le 5ème siècle."),
        ("Ce texte et Le Monde.", "Ce texte et Le Monde."),
        ("Une charge 2e⇤ et (F.10e).", "Une charge 2e et (F.10e)."),
    ],
)
def test_french_ordinals_with_a_suffix(text, expected):
    assert fr(text) == expected


def test_stephanus_pages_are_not_ordinals():
    assert "245e" in sanitize_for_tts("Platon, Sophistes, 245e.", lang="de", options=ReadingOptions())
