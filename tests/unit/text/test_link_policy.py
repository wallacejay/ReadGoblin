"""Web links and DOIs are skipped by default and spoken only on request."""
import pytest

from readgoblin.speech.sanitize import sanitize_for_tts


@pytest.mark.parametrize(
    ("raw", "lang", "expected"),
    [
        ("Los datos están en https://github.com/grupo/proyecto y más.", "es", "Los datos están en y más."),
        ("Visit www.example.org/page?id=3, then continue.", "en", "Visit, then continue."),
        ("See the paper (https://doi.org/10.5555/PhysRevA.999.000001) for details.", "en", "See the paper for details."),
        ("Phys. Lett. B 101 (2020). doi:10.5555/PhysRevA.999.000001", "en", "Phys. Lett. B 101 (2020)."),
    ],
)
def test_links_are_skipped_by_default(raw, lang, expected):
    assert sanitize_for_tts(raw, lang=lang) == expected


def test_links_can_be_spoken_on_request():
    assert sanitize_for_tts("Visit https://python.org/downloads now.", lang="en", speak_links=True) == (
        "Visit link to python dot org now."
    )
    assert "DOI reference" in sanitize_for_tts("doi:10.5555/PhysRevA.999.000001", lang="en", speak_links=True)


def test_emails_are_still_spoken():
    assert "at uni dot edu" in sanitize_for_tts("Write to a.b@uni.edu now.", lang="en")


@pytest.mark.parametrize(
    ("raw", "lang", "expected"),
    [
        ("10.5555/PhysRevA.999.000001.", "en", ""),
        ("Phys. Lett. B 101, p. 12, DOI:", "en", "Phys. Lett. B 101, page 12"),
        ("Datos en 10.5555/abcd.2020.01 y más.", "es", "Datos en y más."),
        ("Revue 12, tome 3, DOI:", "fr", "Revue 12, tome 3"),
        ("10.5555/ s0000-1111(20)12345-6.", "fr", ""),
        ("Revista 23, doi: 10.5555/ Abc.23.880.", "es", "Revista 23."),
    ],
)
def test_a_doi_split_from_its_label_is_skipped(raw, lang, expected):
    assert sanitize_for_tts(raw, lang=lang) == expected


@pytest.mark.parametrize("raw", ["A ratio of 10.5/2 holds.", "Ratio 10.1234/5 here.", "Each DOI: is unique."])
def test_numbers_with_slashes_and_prose_about_dois_stay(raw):
    assert sanitize_for_tts(raw, lang="en") == raw


def test_a_formula_without_letters_is_still_spoken():
    """Only a sentence that lost a DOI may become silent; a bare symbol is still verbalized."""
    assert sanitize_for_tts("∑ .", lang="en") == sanitize_for_tts("∑ .", lang="en", speak_links=True) != ""


def test_a_bare_doi_is_kept_when_links_are_spoken():
    assert "10.5555" in sanitize_for_tts("10.5555/PhysRevA.999.000001.", lang="en", speak_links=True)
