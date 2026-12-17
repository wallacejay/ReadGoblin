"""Document profile: superscript citations glued to words are recognized across the whole document."""
from types import SimpleNamespace

import pytest

from readgoblin.app.coordinator import Coordinator
from readgoblin.speech.reading_options import ReadingOptions
from readgoblin.speech.sanitize import sanitize_for_tts
from readgoblin.speech.sanitize.document_profile import (
    NEUTRAL,
    DocumentProfile,
    get_document_profile,
    profile_text,
)

# Invented text: citation numbers glued to words, first appearing in increasing order.
CITING = " ".join(
    f"The {word} was studied{n} in detail and the {word} model{n + 1} agrees."
    for n, word in zip(range(1, 40, 2), ["cell", "tissue", "field", "laser", "probe", "beam", "wave", "atom",
                                         "chip", "lens", "fiber", "gate", "qubit", "spin", "mode", "pulse",
                                         "dot", "ring", "film", "layer"])
)
TECHNICAL = "Use log10 and log2, cos2 and cosh2, then python3 and sha256 with base64 again: log10, cos2, sha256."


def test_a_document_citing_with_glued_numbers_is_recognized():
    assert profile_text(CITING).glued_note_numbers


@pytest.mark.parametrize("text", [TECHNICAL, "Only measured3 twice4 here5.", "", "No numbers at all."])
def test_technical_or_short_documents_are_not(text):
    assert not profile_text(text).glued_note_numbers


def test_tokens_repeated_in_the_document_are_kept():
    profile = profile_text(CITING + " The tadp20 code and the tadp20 run.")
    assert "tadp20" in profile.keep_tokens


def test_with_a_citing_profile_a_single_glued_number_is_dropped():
    profile = DocumentProfile(glued_note_numbers=True, keep_tokens=frozenset({"tadp20"}))
    text = "The brain tissue32 was imaged with tadp20, log10, cosh2, python3 and sha256."
    assert sanitize_for_tts(text, lang="en", profile=profile) == (
        "The brain tissue was imaged with tadp20, log10, cosh2, python3 and sha256."
    )
    assert sanitize_for_tts("Il tessuto32 era visibile.", lang="it", profile=profile) == "Il tessuto era visibile."


def test_without_the_profile_a_single_glued_number_stays():
    assert "tissue32" in sanitize_for_tts("The brain tissue32 was imaged.", lang="en", profile=NEUTRAL)


def test_the_rule_follows_the_footnote_reading_option():
    profile = DocumentProfile(glued_note_numbers=True)
    options = ReadingOptions(strip_footnote_marks=False)
    assert "tissue32" in sanitize_for_tts("The tissue32 was imaged.", lang="en", options=options, profile=profile)


def test_the_coordinator_profiles_the_open_document_and_resets_on_close():
    coord = Coordinator()
    coord.extracted = SimpleNamespace(paragraphs=[CITING], cleaned_text=CITING)
    assert get_document_profile().glued_note_numbers
    coord.extracted = None
    assert get_document_profile() == NEUTRAL
