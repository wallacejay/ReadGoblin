from readgoblin.text.normalize import detect_headings
from readgoblin.ui.seekbar import chunk_to_slider, slider_to_chunk


def test_detect_headings_numbered_and_chapters():
    paras = [
        "Introduction",
        "Some body text that is long enough to not be a heading at all.",
        "1. Methods",
        "Body text here with enough length to avoid heading detection.",
        "CHAPTER 3",
        "More body text that keeps going and going and going.",
    ]
    found = detect_headings(paras)
    idx = [i for i, _ in found]
    assert 2 in idx
    assert 4 in idx


def test_detect_headings_ignores_sentences():
    paras = ["This is a normal sentence.", "Another one here."]
    assert detect_headings(paras) == []


def test_markdown_headings_exact(tmp_path):
    from readgoblin.document.markdown_reader import MarkdownReader

    p = tmp_path / "doc.md"
    p.write_text("# Title\n\nBody one.\n\n## Sub\n\nBody two.\n", encoding="utf-8")
    ex = MarkdownReader().read(p)
    assert ex.headings == ["Title", "Sub"]
    assert ex.heading_chunks == [0, 2]


def test_docx_headings_exact(tmp_path):
    import pytest

    try:
        import docx  # type: ignore
    except ImportError:
        pytest.skip("python-docx not installed")
    from readgoblin.document.docx_reader import DocxReader

    p = tmp_path / "doc.docx"
    d = docx.Document()
    d.add_heading("My Chapter", level=1)
    d.add_paragraph("Body text.")
    d.save(str(p))
    ex = DocxReader().read(p)
    assert ex.headings == ["My Chapter"]
    assert ex.heading_chunks == [0]


def test_slider_mapping_roundtrip():
    assert chunk_to_slider(0, 6) == 0
    assert chunk_to_slider(5, 6) == 1000
    assert slider_to_chunk(0, 6) == 0
    assert slider_to_chunk(1000, 6) == 5
    assert slider_to_chunk(chunk_to_slider(2, 6), 6) == 2
    assert chunk_to_slider(0, 1) == 0
    assert slider_to_chunk(500, 1) == 0


def test_coordinator_sections_from_md(tmp_path):
    from readgoblin.app.coordinator import Coordinator
    from readgoblin.document.markdown_reader import MarkdownReader

    p = tmp_path / "doc.md"
    p.write_text("# A\n\none\n\n# B\n\ntwo\n", encoding="utf-8")
    ex = MarkdownReader().read(p)
    c = Coordinator()
    c.extracted = ex
    sections = c.get_sections()
    assert [t for _, t in sections] == ["A", "B"]
    assert sections[0][0] == 0


def test_detect_headings_theatre_and_drama_divisions():
    """Verify that classical and modern theatrical divisions are detected as headings."""
    paras = [
        "DRAMATIS PERSONAE",
        "Breve relación de los personajes que intervienen en la comedia.",
        "JORNADA PRIMERA",
        "Sale Doña Leonor vestida de noche, y Doña Ana con capa.",
        "CUADRO PRIMERO",
        "El salón principal de la hacienda durante una noche de tormenta.",
        "JORNADA SEGUNDA",
        "Monólogo reflexivo sobre los sucesos acontecidos en palacio.",
        "REPARTO",
        "Lista general del elenco teatral para la puesta en escena.",
    ]
    found = detect_headings(paras)
    titles = [t for _, t in found]
    assert "DRAMATIS PERSONAE" in titles
    assert "JORNADA PRIMERA" in titles
    assert "CUADRO PRIMERO" in titles
    assert "JORNADA SEGUNDA" in titles
    assert "REPARTO" in titles


def test_detect_headings_suppresses_drama_character_cues():
    """Verify that character speech cues and honorific names are excluded from seek-bar headings."""
    paras = [
        "JORNADA PRIMERA",
        "DOÑA ANA",
        "Señor don Juan, ¿qué hacéis aquí a estas deshoras de la noche?",
        "DOÑA LEONOR",
        "Escuchad mi quebranto, que no puedo sufrir mayor desconsuelo.",
        "GENERAL DIÉGUEZ",
        "La orden superior es proceder al consejo de guerra inmediatamente.",
        "CORONEL BAUTISTA",
        "Las tropas permanecen acuarteladas en la guarnición.",
        "SOLDADO SANDOVAL",
        "Mi general, el convoy ha llegado sin novedad.",
        "GENERAL ACOSTA: FISCAL",
        "El Ministerio Público solicita la pena capital para el acusado.",
        "EL DIRECTOR",
        "Comencemos con el ensayo general de la pieza dramática.",
        "EL POETA",
        "Los versos han de conmover el alma del espectador.",
        "FAUSTO",
        "¡Ay de mí! Filosofía, jurisprudencia y medicina he estudiado a fondo.",
        "MEFISTÓFELES",
        "Soy el espíritu que siempre niega, y con justa razón.",
        "FAUSTO",
        "¿Quién eres tú entonces?",
        "MEFISTÓFELES",
        "Una parte de aquella fuerza que siempre quiere el mal y siempre obra el bien.",
        "FAUSTO",
        "¡Qué enigma tan profundo encierran tus palabras!",
        "MEFISTÓFELES",
        "Acéptame como tu servidor y pronto lo comprobarás.",
    ]
    found = detect_headings(paras)
    titles = [t for _, t in found]
    assert "JORNADA PRIMERA" in titles
    # None of the character cues should appear as headings
    assert "DOÑA ANA" not in titles
    assert "DOÑA LEONOR" not in titles
    assert "GENERAL DIÉGUEZ" not in titles
    assert "CORONEL BAUTISTA" not in titles
    assert "SOLDADO SANDOVAL" not in titles
    assert "GENERAL ACOSTA: FISCAL" not in titles
    assert "EL DIRECTOR" not in titles
    assert "EL POETA" not in titles
    assert "FAUSTO" not in titles
    assert "MEFISTÓFELES" not in titles


def test_detect_headings_suppresses_book_running_page_headers():
    """Verify that running page headers in printed books (e.g. '24 LA PROMESA') are filtered."""
    paras = [
        "LA IMAGINACIÓN SOCIOLÓGICA",
        "Texto introductorio sobre la ciencia social y sus alcances metodológicos.",
        "24 LA PROMESA",
        "Primer párrafo sobre las inquietudes personales y los problemas públicos.",
        "26 LA PROMESA",
        "Segundo párrafo con reflexiones de Auguste Comte y Émile Durkheim.",
        "28 LA PROMESA",
        "Tercer párrafo sobre las soluciones estructurales frente a la crisis.",
        "1602 ANTONIO MUXÁN FUELLES",
        "Tratado filosófico sobre la existencia en matemáticas puras.",
        "1. Corrupción",
        "Diagnóstico estructural sobre los desvíos de fondos públicos.",
        "2. Crecimiento económico",
        "Proyecciones macroeconómicas para el próximo quinquenio.",
    ]
    found = detect_headings(paras)
    titles = [t for _, t in found]
    assert "24 LA PROMESA" not in titles
    assert "26 LA PROMESA" not in titles
    assert "28 LA PROMESA" not in titles
    assert "1602 ANTONIO MUXÁN FUELLES" not in titles
    # Genuine section headings must remain
    assert "1. Corrupción" in titles
    assert "2. Crecimiento económico" in titles


def test_detect_headings_suppresses_numbered_footnote_citations():
    """Verify that numbered citations, archival references, and explanatory notes are filtered."""
    paras = [
        "1. Introducción",
        "Texto general de la investigación sociohistórica.",
        "2. Stuart McCook, States of Nature: Science, Agriculture and Environment in the",
        "3. Warren Dean, Brazil and the struggle for rubber (Cambridge: Cambridge",
        "5. Chris J. Sheperd, “Imperial Science: The Rockefeller Foundation",
        "11. Respecto al tema “cienciaimperio” existen muchas",
        "14. Marcos Cueto, ed., Missionaries of Science. The",
        "2 Pring, C (2017). Las personas y la",
        "4 Comisión Nacional de Evaluación de la Política",
        "5 Que corresponde a un ingreso de 2,894.6 pesos",
        "22. NACP, Records of the Office of",
        "29. National Agriculture Library",
        "33. New York Botanical Garden",
        "2. Metodología",
        "Descripción detallada del diseño experimental y las fuentes documentales.",
        "3. Pobreza y Desigualdad",
        "Análisis cuantitativo de los deciles de ingreso.",
    ]
    found = detect_headings(paras)
    titles = [t for _, t in found]
    assert "1. Introducción" in titles
    assert "2. Metodología" in titles
    assert "3. Pobreza y Desigualdad" in titles
    # Footnotes and citations must be completely filtered out
    assert not any("Stuart McCook" in t for t in titles)
    assert not any("Warren Dean" in t for t in titles)
    assert not any("Chris J. Sheperd" in t for t in titles)
    assert not any("Respecto al tema" in t for t in titles)
    assert not any("Marcos Cueto" in t for t in titles)
    assert not any("Pring, C" in t for t in titles)
    assert not any("Comisión Nacional" in t for t in titles)
    assert not any("2,894.6 pesos" in t for t in titles)
    assert not any("NACP" in t for t in titles)
    assert not any("Agriculture Library" in t for t in titles)
    assert not any("Botanical Garden" in t for t in titles)


def test_detect_headings_suppresses_title_case_running_headers():
    """Verify that mixed-case/Title Case running headers with page numbers are filtered."""
    paras = [
        "1. Introduction",
        "Discussion of Hamiltonian and Lagrangian formulations in classical mechanics.",
        "2 Foundations of Mechanics",
        "First section discussing symplectic manifolds and cotangent bundles.",
        "4 Foundations of Mechanics",
        "Second section discussing Poisson brackets and canonical transformations.",
        "6 Foundations of Mechanics",
        "Third section discussing Noether's theorem and symmetries.",
        "2. Symplectic Geometry",
        "Details on differential forms and phase spaces.",
    ]
    found = detect_headings(paras)
    titles = [t for _, t in found]
    assert "1. Introduction" in titles
    assert "2. Symplectic Geometry" in titles
    assert not any("Foundations of Mechanics" in t for t in titles)


def test_detect_headings_suppresses_science_book_toc_lines():
    """Verify that printed Table of Contents lines ending with page numbers are suppressed."""
    paras = [
        "CHAPTER 1 Systems of Linear Equations 1",
        "CHAPTER 2 Matrix Algebra 34",
        "Acknowledgments xi",
        "PREFACIO VII",
        "8.8 Neutrino types and masses 164 vi Contents",
        "14.2 The Ampere-Maxwell Law 456",
        "CHAPTER 1",
        "Linear systems and Gaussian elimination theory in vector spaces.",
        "1. Introduction",
        "Overview of electromagnetic fields and Maxwell equations.",
    ]
    found = detect_headings(paras)
    titles = [t for _, t in found]
    assert "CHAPTER 1" in titles
    assert "1. Introduction" in titles
    assert "CHAPTER 1 Systems of Linear Equations 1" not in titles
    assert "CHAPTER 2 Matrix Algebra 34" not in titles
    assert "Acknowledgments xi" not in titles
    assert "PREFACIO VII" not in titles
    assert not any("vi Contents" in t for t in titles)
    assert "14.2 The Ampere-Maxwell Law 456" not in titles


def test_detect_headings_suppresses_scientific_formulas_and_indices():
    """Verify that equations with scientific notation, physics indices, or stray primes are not headings."""
    paras = [
        "0 V Ceff v 1.584 x 10~12",
        "1.1 Ecuaciones de movimiento. 3 m i f i j",
        "2 V e' 2 V 4 eo",
        "1 V",
        "1. Classical Mechanics",
        "Detailed exposition of Newton equations of motion.",
    ]
    found = detect_headings(paras)
    titles = [t for _, t in found]
    assert "1. Classical Mechanics" in titles
    assert not any("1.584" in t for t in titles)
    assert not any("m i f i j" in t for t in titles)
    assert not any("eo" in t for t in titles)
    assert "1 V" not in titles


def test_detect_headings_roman_numerals_and_author_and_not_suppressed():
    """Verify single-letter Roman numerals (I., V., X.) and titles containing 'AND' are not suppressed."""
    paras = [
        "I. INTRODUCTION",
        "The Jaynes-Cummings Hamiltonian describes the interaction of light with atoms.",
        "II. EIGENSTATES AND EIGENENERGIES OF THE JAYNES-CUMMINGS SYSTEM",
        "We diagonalize the Hamiltonian in the dressed-state basis.",
        "III. THE DRIVEN JAYNES-CUMMINGS SYSTEM",
        "External laser drive modifies the energy landscape.",
        "V. DISCUSSION",
        "Comparison with previous perturbative results.",
        "VI. SUMMARY",
        "Concluding remarks.",
    ]
    found = detect_headings(paras)
    titles = [t for _, t in found]
    assert "I. INTRODUCTION" in titles
    assert "II. EIGENSTATES AND EIGENENERGIES OF THE JAYNES-CUMMINGS SYSTEM" in titles
    assert "III. THE DRIVEN JAYNES-CUMMINGS SYSTEM" in titles
    assert "V. DISCUSSION" in titles
    assert "VI. SUMMARY" in titles


def test_detect_headings_paper_with_appendices_not_suppressed():
    """Verify that supplementary appendices at the end of a paper do not suppress the paper's primary sections."""
    paras = [
        "I. INTRODUCTION",
        "Opening overview of circuit QED architectures.",
        "II. CIRCUIT IMPLEMENTATION OF CAVITY QED",
        "Detailed superconducting transmission line model.",
        "III. ZERO DETUNING",
        "Resonant vacuum Rabi mode splitting dynamics.",
        "APPENDIX A: QUANTIZATION OF THE 1D CAVITY",
        "Derivation of the Hamiltonian field modes.",
        "APPENDIX B: TREATMENT OF DISSIPATION",
        "Lindblad master equation formulation.",
    ]
    found = detect_headings(paras)
    titles = [t for _, t in found]
    assert "I. INTRODUCTION" in titles
    assert "II. CIRCUIT IMPLEMENTATION OF CAVITY QED" in titles
    assert "III. ZERO DETUNING" in titles
    assert "APPENDIX A: QUANTIZATION OF THE 1D CAVITY" in titles
    assert "APPENDIX B: TREATMENT OF DISSIPATION" in titles


def test_detect_headings_undotted_numbered_sections():
    """Verify that un-dotted section titles in LaTeX/thesis protocols (e.g. 1 Objetivo General) are detected."""
    paras = [
        "1 Objetivo General",
        "El objetivo principal es modelar la dinámica cuántica en regímenes ultrarresonantes.",
        "2 Introducción",
        "Contextualización del modelo de Rabi y Jaynes-Cummings.",
        "3 Antecedentes",
        "Trabajos previos de Haroche, Wineland y Braak.",
        "4 Objetivos específicos",
        "Derivar aproximaciones adiabáticas y simetrías discretas.",
    ]
    found = detect_headings(paras)
    titles = [t for _, t in found]
    assert "1 Objetivo General" in titles
    assert "2 Introducción" in titles
    assert "3 Antecedentes" in titles
    assert "4 Objetivos específicos" in titles

def test_coordinator_sections_with_translation():
    """Verify that get_sections uses original heading_chunks when not translated, and detects on translated chunks when translated."""
    from readgoblin.app.coordinator import Coordinator
    from readgoblin.document.base import Document, ExtractedDocument, DocumentFormat

    doc = Document(path="test.txt", name="test.txt", format=DocumentFormat.TXT, size_bytes=100)
    original_paragraphs = [
        "1. Introduction",
        "Body paragraph for introduction in English.",
        "2. Methods",
        "Body paragraph for methods in English.",
    ]
    extracted = ExtractedDocument(
        document=doc,
        original_text="\n\n".join(original_paragraphs),
        cleaned_text="\n\n".join(original_paragraphs),
        paragraphs=original_paragraphs,
        headings=["1. Introduction", "2. Methods"],
        heading_chunks=[0, 2],
        selected_language="en",
    )

    coord = Coordinator()
    coord.extracted = extracted

    # Untranslated: uses precalculated heading_chunks [0, 2]
    coord.translate_enabled = False
    sections_orig = coord.get_sections()
    assert sections_orig == [(0, "1. Introduction"), (2, "2. Methods")]

    # Translated with an extra preface paragraph that shifts indices by 1
    translated_text = (
        "Prólogo adicional del traductor explicando el contexto.\n\n"
        "1. Introducción\n\n"
        "Párrafo de cuerpo para la introducción en español.\n\n"
        "2. Métodos\n\n"
        "Párrafo de cuerpo para la metodología en español."
    )
    coord.set_translated(translated_text, target_lang="es")
    coord.translate_enabled = True

    # Translated: dynamically detects headings over translated chunks (Introduction shifted to index 1, Methods to index 3)
    sections_trans = coord.get_sections()
    assert len(sections_trans) == 2
    assert sections_trans[0][0] == 1
    assert "Introducción" in sections_trans[0][1]
    assert sections_trans[1][0] == 3
    assert "Métodos" in sections_trans[1][1]

    # Verify memoization: repeated calls during playback return cached object with zero CPU overhead
    assert coord.get_sections() is sections_trans

    # Verify cache invalidation when setting new translation
    assert coord._sections_cache is not None
    assert coord._sections_cache[0] is coord.extracted
    coord.set_translated("Nuevo texto traducido...", target_lang="es")
    # Setting translation directly resets cache
    assert coord._sections_cache is None

    # Verify dataclasses.replace preserved original document metadata
    assert coord.extracted.document == doc
    assert coord.extracted.selected_language == "es"
    assert coord.extracted.original_text == extracted.original_text


def test_coordinator_untranslated_document_with_hash_does_not_shortcircuit_atx():
    """Verify that in untranslated text, a stray markdown hash does not trigger ATX shortcircuit."""
    from readgoblin.app.coordinator import Coordinator
    from readgoblin.document.base import Document, ExtractedDocument, DocumentFormat

    doc = Document(path="notes.txt", name="notes.txt", format=DocumentFormat.TXT, size_bytes=100)
    paragraphs = [
        "1. Introduction",
        "Detailed background information.",
        "# Hash note in text",
        "2. Methods",
        "Experimental methodology.",
    ]
    extracted = ExtractedDocument(
        document=doc,
        original_text="\n\n".join(paragraphs),
        cleaned_text="\n\n".join(paragraphs),
        paragraphs=paragraphs,
        selected_language="en",
    )
    coord = Coordinator()
    coord.extracted = extracted
    coord.translate_enabled = False

    sections = coord.get_sections()
    titles = [t for _, t in sections]
    # detect_headings ran and detected the numbered sections without ATX aborting early
    assert any("Introduction" in t for t in titles)
    assert any("Methods" in t for t in titles)



def test_coordinator_sections_cache_cross_document_isolation():
    """
    Verify Bug 1 fix: Sections cache never returns stale sections from another document,
    even if memory addresses are recycled.
    """
    from readgoblin.app.coordinator import Coordinator
    from readgoblin.document.base import Document, ExtractedDocument, DocumentFormat

    doc_a = Document(path="doc_a.txt", name="doc_a.txt", format=DocumentFormat.TXT, size_bytes=50)
    ext_a = ExtractedDocument(
        document=doc_a,
        original_text="1. Doc A Heading\n\nContent A",
        cleaned_text="1. Doc A Heading\n\nContent A",
        paragraphs=["1. Doc A Heading", "Content A"],
        headings=["Doc A Heading"],
        heading_chunks=[0],
    )
    doc_b = Document(path="doc_b.txt", name="doc_b.txt", format=DocumentFormat.TXT, size_bytes=50)
    ext_b = ExtractedDocument(
        document=doc_b,
        original_text="1. Doc B Heading\n\nContent B",
        cleaned_text="1. Doc B Heading\n\nContent B",
        paragraphs=["1. Doc B Heading", "Content B"],
        headings=["Doc B Heading"],
        heading_chunks=[0],
    )

    coord = Coordinator()
    coord.apply_extracted(ext_a)
    sec_a = coord.get_sections()
    assert sec_a == [(0, "Doc A Heading")]
    assert coord._sections_cache is not None
    assert coord._sections_cache[0] is ext_a

    # Applying doc_b resets cache
    coord.apply_extracted(ext_b)
    assert coord._sections_cache is None
    sec_b = coord.get_sections()
    assert sec_b == [(0, "Doc B Heading")]
    assert coord._sections_cache[0] is ext_b

    # Even if cache artificially points to ext_a, identity check prevents returning stale sections
    coord._sections_cache = (ext_a, False, [(0, "Stale A Heading")])
    sec_b_fresh = coord.get_sections()
    assert sec_b_fresh == [(0, "Doc B Heading")]
    assert sec_b_fresh != [(0, "Stale A Heading")]
