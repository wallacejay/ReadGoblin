"""Journal headers, copyright footers, submission metadata and Gutenberg wrappers are not read aloud."""
from readgoblin.text.pipeline import LayoutStage


def clean(text: str) -> str:
    return LayoutStage().process(text)


def test_nature_running_header_and_footer_lines_are_removed():
    raw = (
        "Nature | Vol 521 | 28 May 2015 | 436\n"
        "Deep learning allows models to learn representations.\n"
        "© 2015 Macmillan Publishers Limited. All rights reserved\n"
        "436 | Nature | Vol 521 | 28 May 2015\n"
        "Back-propagation computes the gradient.\n"
    )
    assert clean(raw) == (
        "Deep learning allows models to learn representations.\n"
        "Back-propagation computes the gradient.\n"
    )


def test_aps_header_issn_and_doi_lines_are_removed():
    raw = (
        "PHYSICAL REVIEW LETTERS  week ending\n"
        "PRL 116, 061102 (2016)  12 FEBRUARY 2016\n"
        "Observation of Gravitational Waves\n"
        "DOI: 10.5555/PhysRevLett.999.000001\n"
        "Introduction. In 1916 Einstein predicted waves.\n"
        "0031-9007=16=116(6)=061102(16) 061102-1 © 2016 American Physical Society\n"
    )
    assert clean(raw) == (
        "Observation of Gravitational Waves\n"
        "Introduction. In 1916 Einstein predicted waves.\n"
    )


def test_spanish_journal_header_line_is_removed():
    raw = "Revista Mexicana de Física 61 (2015) 123–130\nResumen\nSe estudió la dinámica.\n"
    assert clean(raw) == "Resumen\nSe estudió la dinámica.\n"


def test_article_type_labels_are_removed():
    raw = "RESEARCH LETTER\nLETTER\nThe study begins here.\n"
    assert clean(raw) == "The study begins here.\n"


def test_gutenberg_wrapper_and_illustration_tags_are_removed():
    raw = (
        "The Project Gutenberg eBook of Pride and Prejudice\n"
        "Title: Pride and Prejudice\n"
        "*** START OF THE PROJECT GUTENBERG EBOOK PRIDE AND PREJUDICE ***\n"
        "CHAPTER I.\n"
        "It is a truth universally acknowledged.\n"
        "[Illustration: Chapter heading]\n"
        "*** END OF THE PROJECT GUTENBERG EBOOK PRIDE AND PREJUDICE ***\n"
        "License text that must not be read.\n"
    )
    assert clean(raw) == "CHAPTER I.\nIt is a truth universally acknowledged.\n"


def test_gutenberg_title_line_is_removed_even_without_markers():
    raw = "The Project Gutenberg eBook of Emma\n\nCHAPTER I.\nEmma Woodhouse, handsome, clever, and rich.\n"
    assert clean(raw) == "\nCHAPTER I.\nEmma Woodhouse, handsome, clever, and rich.\n"


def test_normal_prose_with_pipes_or_copyright_words_is_kept():
    raw = (
        "Figure 1 | Multilayer neural networks. a, A network.\n"
        "The press reported that the society met in 2015.\n"
        "Use the | operator in the shell.\n"
    )
    assert clean(raw) == raw


def test_repeated_page_headers_with_changing_page_numbers_are_removed():
    pages = []
    for n in (1, 2, 3, 4):
        pages.append(
            f"DOE, ROE, AND POE PHYSICAL REVIEW A 999, 04383{n} (2020)\n"
            f"Body sentence number {n} stays in the text.\n"
            f"04383{n}-{n}"
        )
    cleaned = clean("\n".join(pages) + "\n")
    assert "PHYSICAL REVIEW" not in cleaned
    assert "04383" not in cleaned
    assert cleaned.count("stays in the text") == 4


def test_short_repeated_non_header_lines_are_kept():
    raw = "Result A\nThe value is large.\nResult A\nThe value is small.\nResult A\nEnd of text here.\n"
    assert clean(raw).count("Result A") == 3


def test_hyphenation_is_reconciled_with_the_document_vocabulary():
    from readgoblin.text.normalize import unwrap_pdf_text

    raw = (
        "The ex-citation of the rotatingwave term and the excitation number are discussed here.\n\n"
        "Another excitation appears. The rotating-wave approximation and the rotating-wave term hold.\n\n"
        "The Landau-Zener model and the Landau-Zener formula are used, unlike LandauZener once.\n"
    )
    out = unwrap_pdf_text(raw)
    assert "ex-citation" not in out and "rotatingwave" not in out and "LandauZener" not in out
    assert out.count("excitation") == 3
    assert out.count("rotating-wave") == 3


def test_table_of_contents_dot_leaders_are_removed():
    raw = "3.1 Hamiltoniano de Rabi . . . . . . . . 4\n\n3.2 Modelo desacoplado ........ 5\n\nUna frase con puntos suspensivos... y sigue.\n"
    cleaned = clean(raw)
    assert ". . ." not in cleaned and "......" not in cleaned
    assert "3.1 Hamiltoniano de Rabi 4" in cleaned
    assert "puntos suspensivos... y sigue." in cleaned


def test_repeated_mixed_case_and_numeric_journal_lines_are_removed():
    pages = []
    for n in range(1, 7):
        pages.append(f"Review Article NaTuRe PhoTonics\nMicromachines 2023, 14, {n} {n} of 22\nBody text number {n} remains here.")
    cleaned = clean("\n".join(pages) + "\n")
    assert "NaTuRe" not in cleaned and "Micromachines" not in cleaned
    assert cleaned.count("remains here") == 6


def test_repeated_section_headings_are_kept():
    raw = "Acknowledgments\nThanks one.\nAcknowledgments\nThanks two.\nAcknowledgments\nThanks three.\n"
    assert clean(raw).count("Acknowledgments") == 3


def test_publisher_link_labels_in_reference_lists_are_removed():
    raw = "12. Smith, J. Title of paper. Nature 2020, 5, 1-9. [CrossRef] [PubMed]\n13. Doe, A. Another. Science 2019. [Google Scholar]\n"
    cleaned = clean(raw)
    assert "CrossRef" not in cleaned and "PubMed" not in cleaned and "Google Scholar" not in cleaned
    assert "Smith, J. Title of paper." in cleaned


def test_author_contact_footnotes_are_removed():
    raw = "Body of the page ends mid-\n*Contact author: author@univ-a.example\n†Contact author: coauthor@univ-b.example\nsentence and continues here.\n"
    cleaned = clean(raw)
    assert "@" not in cleaned and "Contact" not in cleaned
    assert "continues here" in cleaned


def test_unbalanced_bracket_does_not_make_sentence_splitting_quadratic():
    import time

    from readgoblin.text.normalize import split_sentences

    text = "(" + " ".join(f"word{i}" for i in range(40000))
    start = time.perf_counter()
    parts = split_sentences(text, max_len=600, split_clauses=False)
    assert time.perf_counter() - start < 5.0
    assert len(parts) > 10


def test_download_stamp_and_et_al_running_header_are_removed():
    raw = "Can. J. Phys. Downloaded from www.example.com by Example University on 01/15/20. For personal use only. subject in materials science.\n"
    assert clean(raw).strip() == "subject in materials science."
    pages = "\n".join(f"{n} Y. Hartwell et al.\nBody {n} stays here." for n in (250, 252, 254, 256))
    cleaned = clean(pages + "\n")
    assert "Hartwell" not in cleaned and cleaned.count("stays here") == 4


def test_language_of_a_paper_with_a_huge_author_list_is_english():
    from readgoblin.text.language import HeuristicDetector

    authors = ", ".join(f"J. García{n}, M. Rodríguez{n}, A. López{n}" for n in range(120))
    body = "We present a search for neutrino sources and we show that the data are consistent with the background. " * 150
    assert HeuristicDetector().detect(authors + " " + body) == "en"


def test_header_glued_to_the_first_body_line_of_each_page_is_removed():
    header = "The Journal of Chemical Physics PERSPECTIVE scitation.org/journal/jcp"
    bodies = [
        "The model energy depends smoothly on every parameter that defines the state.",
        "Long chains do not follow the simple scaling rule for large lattices.",
        "Two-site optimization may enlarge the rank of the tensor during the sweep.",
        "Convergence is reached after a few sweeps for most small molecules here.",
        "Orbital ordering has a strong influence on the efficiency of the method.",
    ]
    pages = []
    for b in bodies:
        filler = "\n".join(f"Filler sentence number {i} of this page keeps going on." for i in range(12))
        pages.append(f"{header} {b}\n{filler}")
    cleaned = clean("\n".join(pages) + "\n")
    assert "scitation.org" not in cleaned and "Journal of Chemical Physics" not in cleaned
    for b in bodies:
        assert b in cleaned


def test_clustered_repeated_reference_prefixes_are_kept():
    refs = "\n".join(f"Proceedings of the National Academy of Sciences volume {i} page {i}" for i in range(6))
    body = "\n".join(f"Ordinary prose line {i} that does not repeat itself at all." for i in range(60))
    cleaned = clean(body + "\n" + refs + "\n")
    assert cleaned.count("Proceedings of the National Academy of Sciences") == 6


def test_header_split_over_two_lines_is_removed():
    pages = []
    for n in range(1, 7):
        filler = "\n".join(f"Filler sentence {i} on page {n} keeps the text going." for i in range(8))
        pages.append(f"\nThe Journal\nof Chemical Physics PERSPECTIVE scitation.org/journal/jcp\n{filler}\n")
    cleaned = clean("".join(pages))
    assert "Journal" not in cleaned and "scitation" not in cleaned
    assert cleaned.count("Filler sentence") == 48


def test_name_pair_compound_split_by_a_line_wrap_is_rejoined():
    assert clean("in Hartree–\nFock theory and Jaynes– Cummings models\n").strip() == (
        "in Hartree–Fock theory and Jaynes–Cummings models"
    )
    assert clean("He stopped– Then he left.\n").strip() == "He stopped– Then he left."


def test_layout_slug_and_dingbat_runs_are_removed():
    from readgoblin.text.normalize import unwrap_pdf_text

    text = (
        "Problemas y…Mec. Cuant…—PortFor  3/1/10  6:35 PM  Page 1\n\nEl texto del libro continúa aquí con normalidad.\n\n"
        "Change in index ➩ ➩ ➩ ➩ ➩ ➩ and then the sentence goes on."
    )
    out = unwrap_pdf_text(text)
    assert "PM  Page" not in out and "➩" not in out and "El texto del libro" in out


def test_running_header_with_roman_page_numbers_is_removed():
    from readgoblin.text.normalize import unwrap_pdf_text

    heads = ["vi Marta Ruiz", "Historia de la Mecánica Clásica vii", "viii Marta Ruiz", "Historia de la Mecánica Clásica ix",
             "x Marta Ruiz", "Historia de la Mecánica Clásica xi", "xii Marta Ruiz", "Historia de la Mecánica Clásica xiii"] * 2
    body = "\n".join(
        f"El párrafo {w} contiene texto corrido de un libro que sigue por varias líneas sin terminar\n{h}"
        for w, h in zip("alfa beta gamma delta épsilon zeta eta theta iota kappa lambda mu nu xi omicron pi".split(), heads, strict=True)
    )
    out = unwrap_pdf_text(body)
    assert "Marta Ruiz" not in out and "Mecánica Clásica" not in out and "párrafo delta" in out


def test_subscription_stamps_running_heads_orcid_and_cover_boilerplate_are_removed():
    from readgoblin.text.normalize import unwrap_pdf_text

    text = (
        "Several older methods were once used to sort this kind of signal\n\n"
        "10.2 Rivera • Okafor\n\n"
        ", .•·- occur before final publication.) Access provided by 203.0.113.7 on 04/17/20. For personal use only.\n\n"
        "Candidate pattern study: a simple check of the link between groups.\n\n"
        "Authorized licensed use limited to: Example University Library. Downloaded on March 03,2021 at 10:12:45 UTC from IEEE Xplore. "
        "Restrictions apply.\n\n"
        "Laura Mendoza Vega,\n\n-0002-1234-5678 Unidad Educativa Ejemplo\n\n"
        "Cómo citar el artículo Número completo Más información del artículo Página de la revista en redalyc.org "
        "Sistema de Información Científica Redalyc Red de Revistas Científicas de América Latina y el Caribe, España y Portugal "
        "Proyecto académico sin fines de lucro, desarrollado bajo la iniciativa de acceso abierto\n\nRESUMEN del artículo.\n"
    )
    out = unwrap_pdf_text(text)
    for junk in ("Access provided", "Rivera", "Example University Library", "IEEE Xplore", "1234-5678", "redalyc", "final publication"):
        assert junk not in out
    assert "Candidate pattern study" in out and "RESUMEN" in out and "Unidad Educativa Ejemplo" in out


def test_wolters_kluwer_elsevier_and_annual_reviews_stamps_are_removed():
    from readgoblin.text.normalize import unwrap_pdf_text

    text = (
        "Downloaded from by Qx7Lm2RtVb9KpZs4NwYc1HdFj6GaUe3TiOo8XyPq+Ar5Mn0SkJl+Wv2Bh7Cg4Ez9 on 12/08/2019\n\n"
        "12/08/2019 on by from Downloaded\n\nACOG COMMITTEE OPINION about newborn infection.\n\n"
        "GG21CH10_Okafor ARjats.cls April 3,2020 17:7 Natural Variation in a Model Organism\n\n"
        "Please cite this article as: X. Example. This is a P D F file of an article that has undergone enhancements after "
        "acceptance, such as the addition of a cover page and metadata, and formatting for readability, but it is not the "
        "definitive version of record. Please note that, during the production process, errors may be discovered which could "
        "affect the content, and all legal disclaimers that apply to the journal pertain.\n\nThe study begins here.\n"
    )
    out = unwrap_pdf_text(text)
    for junk in ("Qx7Lm2", "Downloaded", "ARjats", "undergone enhancements", "legal disclaimers"):
        assert junk not in out
    assert "ACOG COMMITTEE OPINION" in out and "The study begins here" in out and "Natural Variation in a Model" in out


def test_wiley_download_stamp_and_terms_footer_are_removed():
    raw = (
        "The load is spread over the surface 12345678, 2023, 4, Downloaded from "
        "https://onlinelibrary.wiley.com/doi/10.5555/example by Example University, Wiley Online Library on "
        "[01/02/2024]. and the pressure follows.\n"
        "See the Terms and Conditions (https://onlinelibrary.wiley.com/terms-and-conditions) on Wiley Online Library "
        "for rules of use; OA articles are governed by the applicable Creative Commons License\n"
        "The next paragraph starts here.\n"
    )
    assert clean(raw) == "The load is spread over the surface and the pressure follows.\nThe next paragraph starts here.\n"


def test_prose_about_downloads_and_terms_is_kept():
    raw = (
        "We downloaded from the archive every file on 01/02/2024 and read them.\n"
        "See the terms and conditions of the licence before use.\n"
    )
    assert clean(raw) == raw
