from readgoblin.text.language import HeuristicDetector


def test_detect_english():
    d = HeuristicDetector()
    assert d.detect("Hello world, this is a test document in English.") in ("en", None)


def test_detect_spanish_with_accents():
    d = HeuristicDetector()
    assert d.detect("Hola mundo, esto es una prueba con café y piñata y el niño.") == "es"


def test_detect_empty():
    d = HeuristicDetector()
    assert d.detect("   ") is None


def test_override_respected_via_extracted():
    from pathlib import Path
    from readgoblin.document.txt_reader import TxtReader

    p = Path("tests/fixtures/sample.txt")
    if not p.exists():
        return
    ex = TxtReader().read(p)
    assert ex.selected_language is not None  # language was detected, not left as None
    assert ex.selected_language in ("en", "es", "fr", "de", "pt")  # recognised language code


def test_detect_english_paper_with_spanish_affiliation():
    d = HeuristicDetector()
    paper_text = (
        "Quantum state dynamics and uncertainty in coupled bosonic systems\n\n"
        "J. A. Doe, M. Q. Smith, and R. Physicist\n\n"
        "Departamento de Física Teórica, Instituto de Investigaciones Científicas, Universidad Nacional Autónoma de México, "
        "Apartado Postal 100, 01000 Ciudad de México, Mexico\n\n"
        "We apply a recently developed linear-response perturbation theory for the local quantum uncertainty (LQU) "
        "to the quantum Rabi model (QRM), treating the two-level-bosonic bipartition in the ultrastrong- and "
        "deep-strong-coupling regimes. We prove an exact parity theorem: whenever the equilibrium Hamiltonian "
        "commutes with the parity operator and the driving is parity-odd, the first-order correction to the LQU "
        "correlation matrix vanishes on the diagonal, forcing the driven LQU to remain bounded by its equilibrium value."
    )
    assert d.detect(paper_text) == "en"


def test_coordinator_set_translated_dynamic_language():
    from readgoblin.app.coordinator import Coordinator
    from readgoblin.document.base import Document, ExtractedDocument

    coord = Coordinator()
    doc = Document(path="paper.pdf", name="paper.pdf", format="pdf", size_bytes=100)
    coord.extracted = ExtractedDocument(
        document=doc,
        original_text="Texto original",
        cleaned_text="Texto original",
        paragraphs=["Texto original"],
        headings=[],
        heading_chunks=[],
        reading_order=[],
        warnings=[],
        detected_language="es",
        selected_language="es",
    )

    coord.set_translated("Translated English text", target_lang="en")
    assert coord.extracted.selected_language == "en"
    assert coord.extracted.translated_text == "Translated English text"

    coord.set_translated("Texto traducido de nuevo")  # default 'es'
    assert coord.extracted.selected_language == "es"

