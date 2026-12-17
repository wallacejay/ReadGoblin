"""Optional silence over bibliography and author affiliations (document text stays intact)."""
import pytest

from readgoblin.app.coordinator import SILENT_CHUNK, Coordinator
from readgoblin.speech.reading_options import ReadingOptions, get_reading_options, set_reading_options
from readgoblin.speech.sanitize import sanitize_for_tts
from readgoblin.text.skipping import find_affiliation_paragraphs, find_reference_paragraphs

REFS = [
    "A. Author, B. Writer, Phys. Rev. Lett. 99, 173601 (2007).",
    "C. Name and D. Other, J. Phys. A 54, 285202 (2021).",
    "E. Third, Nature 450, 393 (2007). F. Fourth, Phys. Rev. A 78, 051801 (2008).",
    "G. Fifth, Opt. Commun. 451, 13 (2019).",
]
BODY = "We study the model in detail and find that the spectrum is regular across the whole parameter range."
AFF = [
    "1 Department of Physics, Example University, Springfield 310027, P. R. China",
    "E-mail: someone@example.edu",
]


@pytest.fixture(autouse=True)
def _restore():
    previous = get_reading_options()
    yield
    set_reading_options(previous)


def test_reference_cluster_is_found_without_heading_and_body_is_kept():
    paragraphs = [BODY, BODY, *REFS, "Appendix text continues here without citations at all."]
    assert find_reference_paragraphs(paragraphs) == {2, 3, 4, 5}


def test_references_heading_runs_to_next_heading():
    paragraphs = ["Intro", BODY, "References", "Some unusual entry", "Another entry", "Appendix", BODY]
    assert find_reference_paragraphs(paragraphs, ["References", "Appendix"], [2, 5]) == {3, 4}


def test_isolated_citation_paragraph_in_body_is_not_a_bibliography():
    assert find_reference_paragraphs([BODY, REFS[0], BODY, BODY]) == set()


@pytest.mark.parametrize(
    "title",
    ["Références", "Bibliographie", "Literatur", "Literaturverzeichnis", "Riferimenti bibliografici", "Referências bibliográficas"],
)
def test_reference_headings_in_other_languages(title):
    paragraphs = ["Intro", BODY, title, "Some entry", "Another entry", "Anhang", BODY]
    assert find_reference_paragraphs(paragraphs, [title, "Anhang"], [2, 5]) == {3, 4}


def test_reference_heading_glued_to_its_first_entry():
    glued = "Literatur Muster, A.: Grundlagen der Optik, Berlin 1979; Beispiel, B.: Wellen und Felder, München 1985"
    assert find_reference_paragraphs(["Text", BODY, glued, BODY]) == {2}


def test_line_that_is_only_a_journal_reference_is_skipped_but_prose_is_kept():
    assert find_reference_paragraphs([BODY, "Opt. Lett. 26, 1891 (2001).", BODY]) == {1}
    assert find_reference_paragraphs([BODY, "In 2001 the value was 26, see Table 3 (2001).", BODY]) == set()


def test_humanities_style_reference_cluster():
    entries = [
        "Muster, A.: Grundlagen der Optik, Berlin 1979.",
        "Beispiel, B.: Wellen und Felder, München: Springer, 1985.",
        "Probe, C.: Licht, London/New York: Routledge, 1990.",
    ]
    assert find_reference_paragraphs([BODY, BODY, *entries, BODY, BODY]) == {2, 3, 4}


@pytest.mark.parametrize(
    "prose",
    [
        "Note: The value was measured in 1985, as shown.",
        "In Berlin 1979 was a cold year for the experiment.",
        "Example: First, we fix 2001 points, then repeat.",
        "As argued before (see Muster 1990, Beispiel 1963, Probe 1975 and Lang 2001), translation shapes power, Nida 1963.",
    ],
)
def test_prose_with_years_and_colons_is_not_a_reference(prose):
    assert find_reference_paragraphs([BODY, prose, prose, prose, BODY]) == set()


def test_affiliations_only_in_front_matter():
    paragraphs = ["A Study of Things", *AFF, BODY, "Abstract", BODY, "1 Department of Physics, X University, Y, Z"]
    assert find_affiliation_paragraphs(paragraphs, ["Abstract"], [4]) == {1, 2}


def test_coordinator_silences_chunks_only_when_enabled(monkeypatch):
    from types import SimpleNamespace

    paragraphs = ["Title", *AFF, BODY, "References", *REFS]
    coord = Coordinator.__new__(Coordinator)
    coord.extracted = SimpleNamespace(
        paragraphs=paragraphs,
        headings=["References"],
        heading_chunks=[4],
        translated_text="",
        cleaned_text="\n\n".join(paragraphs),
    )
    coord.translate_enabled = False

    set_reading_options(ReadingOptions())
    assert coord.get_chunks() == paragraphs

    set_reading_options(ReadingOptions(skip_references=True, skip_affiliations=True))
    chunks = coord.get_chunks()
    assert len(chunks) == len(paragraphs)
    assert chunks[1] == chunks[2] == SILENT_CHUNK
    assert chunks[0] == "Title" and chunks[3] == BODY and chunks[4] == "References"
    assert all(c == SILENT_CHUNK for c in chunks[5:])
    assert sanitize_for_tts(SILENT_CHUNK, lang="en") == ""


def test_collaboration_author_list_and_wrapped_affiliations_are_front_matter():
    names = ", ".join(f"{c}. {n},{i}" for i, (c, n) in enumerate(
        zip("ABCDEFGHIJKLMNOP", ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India",
                                 "Juliet", "Kilo", "Lima", "Mike", "November", "Oscar", "Papa"], strict=True), 1))
    paragraphs = [
        "Title of the Letter",
        names + ", " + names,
        "18Department of Astronomy, Example State University, Springfield, Ohio 43210, USA 21Department of Physics, "
        "Example Technical University, D-44221 Exampletown, Germany",
        "Korea",
        "29Example Institute of Technology, Institut fuer Kernphysik, D-76021 Exampletown, Germany",
        "(Received 18 October 2019; revised 13 December 2019)",
        "This Letter reports a search for point-like sources using ten years of detector data.",
    ]
    assert find_affiliation_paragraphs(paragraphs) == {1, 2, 3, 4, 5}


def test_prose_starting_with_contact_or_correspondence_is_not_an_affiliation():
    paragraphs = ["Correspondence between the two systems is established in this section of the paper.",
                  "Contact lenses are a common application of the optics discussed below in some detail."]
    assert find_affiliation_paragraphs(paragraphs) == set()
    assert find_affiliation_paragraphs(["Correspondence: j.doe@lab.edu"]) == {0}


def test_captions_and_numeric_tables_are_found_but_prose_and_equations_are_kept():
    from readgoblin.text.skipping import find_caption_paragraphs, find_data_table_paragraphs

    paragraphs = [
        "Figure 3. Schematic of the setup used in the experiment.",
        "Tabla 2: Parámetros del sistema.",
        BODY,
        "5.42 0.12 120.5 0.8 14.2 0.3 15.0 0.1 22.7 1.4 3.3 0.2",
        "Parámetro Valor\nFrecuencia 5.42 GHz\nAcoplamiento 120.5 MHz\nDisipación 14.2 kHz\nTemperatura 15.0 mK",
        "In Figure 3 we show the result of the simulation described above in considerable detail.",
        "x = 2 y + 3 z and the derivative with respect to t of the function f is equal to 4 at the origin of time",
    ]
    assert find_caption_paragraphs(paragraphs) == {0, 1}
    assert find_data_table_paragraphs(paragraphs) == {3, 4}


def test_coordinator_silences_captions_and_tables_when_enabled():
    from types import SimpleNamespace

    paragraphs = [BODY, "Figure 1. A caption.", BODY, "1 2 3 4 5 6 7 8 9 10 11 12"]
    coord = Coordinator.__new__(Coordinator)
    coord.extracted = SimpleNamespace(paragraphs=paragraphs, headings=[], heading_chunks=[], translated_text="",
                                      cleaned_text="")
    coord.translate_enabled = False
    set_reading_options(ReadingOptions(skip_captions=True))
    assert coord.get_chunks() == [BODY, SILENT_CHUNK, BODY, "1 2 3 4 5 6 7 8 9 10 11 12"]
    set_reading_options(ReadingOptions(skip_captions=True, skip_tables=True))
    assert coord.get_chunks() == [BODY, SILENT_CHUNK, BODY, SILENT_CHUNK]


def test_coordinator_silences_translated_chunks_with_matching_structure():
    from types import SimpleNamespace

    paragraphs = [BODY, "Figure 1. A caption.", BODY]
    translated = "\n\n".join(["Cuerpo uno.", "Figura 1. Una leyenda.", "Cuerpo dos."])
    coord = Coordinator.__new__(Coordinator)
    coord.extracted = SimpleNamespace(paragraphs=paragraphs, headings=[], heading_chunks=[],
                                      translated_text=translated, cleaned_text="")
    coord.translate_enabled = True
    set_reading_options(ReadingOptions(skip_captions=True))
    assert coord.get_chunks() == ["Cuerpo uno.", SILENT_CHUNK, "Cuerpo dos."]
    # A different paragraph count means the mapping is unknown: nothing is silenced.
    coord.extracted = SimpleNamespace(paragraphs=paragraphs, headings=[], heading_chunks=[],
                                      translated_text="Uno.\n\nDos.", cleaned_text="")
    assert coord.get_chunks() == ["Uno.", "Dos."]
    set_reading_options(ReadingOptions())


def test_silenced_chunk_does_not_move_the_highlight():
    """A silenced paragraph must not highlight the whole document when playback passes over it."""
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from readgoblin.ui.controllers.playback_controller import PlaybackController

    ctl = PlaybackController.__new__(PlaybackController)
    ctl.worker = None
    ctl.active_phrase_idx = 0
    ctl.window = SimpleNamespace(coord=SimpleNamespace(position=0, speed=1.0), preview=MagicMock(),
                                 _refresh_seek=MagicMock())
    ctl.on_chunk_started(3, SILENT_CHUNK)
    assert ctl.window.coord.position == 3  # position still advances
    ctl.window.preview.highlight_chunk.assert_not_called()
    ctl.on_chunk_started(4, "A real paragraph.")
    ctl.window.preview.highlight_chunk.assert_called_once()


def test_resume_without_a_voice_stays_paused():
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from readgoblin.ui.controllers.playback_controller import PlaybackController

    ctl = PlaybackController.__new__(PlaybackController)
    ctl.worker = None
    coord = MagicMock()
    ctl.window = SimpleNamespace(
        paste_ctl=None, coord=coord, lang_combo=SimpleNamespace(currentText=lambda: "en"),
        _current_voice=lambda: None, _pick_available=lambda lang: None, lbl_status=MagicMock(),
    )
    coord.extracted = object()
    ctl.on_resume()
    coord.resume.assert_not_called()
