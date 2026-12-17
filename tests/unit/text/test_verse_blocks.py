"""Verse with longer lines (Plath-style) stays as lines instead of flowing into one prose paragraph."""
from readgoblin.text.normalize import unwrap_pdf_text

STANZA = """Cruzando el pórtico de mi elegante casa, entras majestuoso,
Con tus salvajes furias, desordenando las guirnaldas de fruta
Y los fabulosos laúdes y pavones, rasgando la red
De todo el decoro que refrena el torbellino.
Ahora, el lujoso orden de los muros se ha desmoronado; los grajos graznan
Sobre la espantosa ruina; bajo la luz desoladora"""

PROSE = """The experiment was repeated several times under identical conditions and
the results were consistent across all runs. We then varied the temperature
and observed a monotonic increase in the signal amplitude over the whole
range that was accessible with our apparatus."""


def test_longer_verse_lines_are_preserved():
    out = unwrap_pdf_text(STANZA, metadata={"preserve_verse": True})
    assert out.count("\n") >= 4


def test_wrapped_prose_is_still_joined():
    out = unwrap_pdf_text(PROSE, metadata={"preserve_verse": True})
    assert "\n" not in out.strip()


def test_unmistakable_verse_is_kept_even_without_the_verse_flag():
    assert unwrap_pdf_text(STANZA).count("\n") >= 4
    assert "\n" not in unwrap_pdf_text(PROSE).strip()


def test_title_author_affiliation_block_is_not_verse():
    front = (
        "arXiv:0101.0001v1  [physics.optics]  10 Dec 2007\nOptomechanical Cavities\nA.B. Author ∗\n"
        "Max Planck Institut für Quantenoptik\nGarching Germany"
    )
    assert "\n" not in unwrap_pdf_text(front).strip().split("\n\n")[0] or "arXiv" not in unwrap_pdf_text(front)


def test_captions_and_table_cells_are_not_verse():
    table = "Table 1. Evaluation of different kinds of gates.\nLogic\nOperation\nWavelength\n(nm)\nLattice"
    assert "Logic Operation" in unwrap_pdf_text(table) or "\n" not in unwrap_pdf_text(table).strip()
    caption = ("Figure 7. Sketch of the filters built on the chip. Adapted from [146], (a) low-pass filter, (b)\n"
               "high-pass filter, (c) band and notch filters. The inputs are shown at the left of each device and the\n"
               "outputs at the right side of the structure drawn here.\nSecond line also starts upper")
    assert "\n" not in unwrap_pdf_text(caption).strip().split("\n\n")[0]
