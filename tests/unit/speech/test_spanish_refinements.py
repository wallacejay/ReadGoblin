"""
Unit tests for Spanish speech synthesis refinements, scientific terminology,
Greek contextual units, dehyphenation (RAE), and sentence segmentation.
"""

from readgoblin.speech.sanitize import sanitize_for_tts
from readgoblin.text.normalize import dehyphenate_text, split_sentences


def test_spanish_initialisms_spelled_out():
    """Initialisms in Spanish should be spelled out letter-by-letter."""
    text = "El análisis de QED, RWA, USC y cQED en el marco de la OMS y el SAT."
    result = sanitize_for_tts(text, lang="es")
    assert "Q E D" in result
    assert "R W A" in result
    assert "U S C" in result
    assert "C Q E D" in result
    assert "O M S" in result
    assert "S A T" in result


def test_spanish_lexical_acronyms():
    """Lexical acronyms should be pronounced as words rather than spelled letter-by-letter."""
    text = "El sensor SQUID y las PYMES fueron evaluados por la UNAM."
    result = sanitize_for_tts(text, lang="es")
    assert "Skuid" in result
    assert "pymes" in result or "pyme" in result
    assert "Unam" in result


def test_spanish_double_letter_plurals():
    """Doubled letter plurals like EE.UU. and RR.HH. must expand to full spoken phrases."""
    text = "El acuerdo entre EE.UU. y las CC.AA. fue gestionado por RR.HH."
    result = sanitize_for_tts(text, lang="es")
    assert "Estados Unidos" in result
    assert "Comunidades Autónomas" in result
    assert "Recursos Humanos" in result


def test_scientific_names_and_quantum_models():
    """Scientific names and quantum physics models should have natural Spanish phonetics."""
    sample = (
        "El modelo de Jaynes-Cummings y el desplazamiento de Bloch-Siegert fueron estudiados "
        "con la unión de Josephson y el condensado de Bose. Las fórmulas de Euler, Fourier, "
        "Laplace, Cauchy y el teorema de Noether son fundamentales. También Feynman, Hawking, "
        "Rayleigh y Edgar Allan Poe."
    )
    res = sanitize_for_tts(sample, lang="es")
    assert "Yéins Cámings" in res
    assert "Bloj-Síguert" in res
    assert "Yósefson" in res
    assert "Óiler" in res
    assert "Furié" in res
    assert "Laplás" in res
    assert "Coshí" in res
    assert "Néter" in res
    assert "Fáinman" in res
    assert "Jóquin" in res
    assert "Réili" in res
    assert "Édgar Állan Pou" in res or "Pou" in res


def test_quantum_and_multidisciplinary_loanwords():
    """Technical loanwords in Spanish context should be phonetically adapted."""
    text = (
        "El circuito tiene un qubit acoplado a un transmon. Existe un trade-off con el back-action. "
        "En biología se usa CRISPR-Cas9 y el primer de PCR. En ciencia de materiales el bandgap es clave. "
        "El modelo de machine learning analiza los datos."
    )
    res = sanitize_for_tts(text, lang="es")
    assert "kiúbit" in res
    assert "tránsmon" in res
    assert "tréid-of" in res
    assert "bak-ákshon" in res
    assert "Crísper Cas 9" in res or "Crísper" in res
    assert "práimer" in res
    assert "bándgap" in res
    assert "machín lérning" in res


def test_greek_letters_and_units_context():
    """Greek letters as physical units and fractions of pi should be verbalized accurately."""
    # Resistance
    assert "50 ohmios" in sanitize_for_tts("La impedancia es de 50 Ω en la línea.", lang="es")
    assert "50 ohms" in sanitize_for_tts("The impedance is 50 Ω.", lang="en")
    assert "10 kilo-ohmios" in sanitize_for_tts("Resistencia de 10 kΩ.", lang="es")

    # Micro-units
    assert "10 microvatios" in sanitize_for_tts("Potencia de 10 μW.", lang="es")
    assert "10 microwatts" in sanitize_for_tts("Power of 10 μW.", lang="en")

    # Fractions of pi
    assert "pi medios" in sanitize_for_tts("La fase es de π/2 radianes.", lang="es")
    assert "pi cuartos" in sanitize_for_tts("El ángulo π/4.", lang="es")
    assert "dos pi" in sanitize_for_tts("Un ciclo completo de 2π.", lang="es")

    # Temperatures
    assert "20 milikelvin" in sanitize_for_tts("El refrigerador opera a 20 mK.", lang="es")


def test_spanish_titles_and_academic_abbreviations():
    """Academic, professional and legal abbreviations must expand to natural spoken words."""
    sample = "El Lic. Morales y la Dra. Gómez revisaron el art. 15 y el p. ej. 3 a. C. con costo de $5 c/u."
    res = sanitize_for_tts(sample, lang="es")
    assert "Licenciado Morales" in res
    assert "Doctora Gómez" in res
    assert "artículo 15" in res
    assert "por ejemplo" in res
    assert "antes de Cristo" in res
    assert "cada uno" in res


def test_spanish_compound_words_and_dashes():
    """Compound words with en-dash/hyphen must stay connected without false pauses."""
    text = 'Plan de cambios: reencuadre "qubit-cavity" a "two-level–bosonic-mode" y enfoque teórico-práctico.'
    res = sanitize_for_tts(text, lang="es")
    assert "tu-lévl-bosónic-móud" in res
    assert "kiúbit-cáviti" in res
    assert "two-level, bosonic-mode" not in res
    assert "teórico-práctico" in res


def test_spanish_safe_chars_inverted_punctuation():
    """Inverted question/exclamation marks and guillemets must be preserved for prosody."""
    sample = "¿Cómo estás? ¡Excelente! «Lectura recomendada»."
    res = sanitize_for_tts(sample, lang="es")
    assert "¿" in res
    assert "¡" in res
    assert "«" in res
    assert "»" in res


def test_spanish_ordinals_with_apocope():
    """Ordinals in Spanish must respect gender and apocope (primer vs primero)."""
    assert "primer tomo" in sanitize_for_tts("Leí el 1.º tomo de la obra.", lang="es")
    assert "primer lugar" in sanitize_for_tts("Ganó el 1.er lugar en la carrera.", lang="es")
    assert "primera edición" in sanitize_for_tts("Es la 1.ª edición del libro.", lang="es")
    assert "primero de mayo" in sanitize_for_tts("El 1.º de mayo es feriado.", lang="es")
    assert "llegó de primero" in sanitize_for_tts("El corredor llegó de 1.º.", lang="es")
    # Pure equation dot should not become ordinal
    eq_res = sanitize_for_tts("El valor es igual a 1.", lang="es")
    assert "primero" not in eq_res


def test_spanish_dehyphenation_and_sentence_split():
    """RAE prefix dehyphenation must fuse prefixes, and split_sentences must guard Spanish honorifics."""
    # RAE prefix fusion: inter-disciplinario -> interdisciplinario (not inter-disciplinario)
    assert dehyphenate_text("investigación inter-\ndisciplinaria") == "investigación interdisciplinaria"
    assert dehyphenate_text("sistema anti-\ncorrupción") == "sistema anticorrupción"

    # Genuine compound preservation
    assert dehyphenate_text("enfoque teórico-\npráctico") == "enfoque teórico-práctico"

    # Sentence boundary guards
    sentences = split_sentences("El Lic. Morales llegó a las 5 p.m. Luego se fue con el Ing. Rodríguez.")
    assert len(sentences) == 2
    assert "El Lic. Morales llegó a las 5 p.m." == sentences[0]
    assert "Luego se fue con el Ing. Rodríguez." == sentences[1]



def test_sanitize_for_tts_lru_cache():
    """Verify that sanitize_for_tts caches repetitive strings and tracks hits."""
    from readgoblin.speech.sanitize import sanitize_for_tts

    sanitize_for_tts.cache_clear()
    sample = "El Dr. Pérez llegó a las 10 a.m. y analizó el átomo |0>."

    res1 = sanitize_for_tts(sample, lang="es")
    info1 = sanitize_for_tts.cache_info()
    assert info1.hits == 0
    assert info1.misses == 1

    res2 = sanitize_for_tts(sample, lang="es")
    info2 = sanitize_for_tts.cache_info()
    assert info2.hits == 1
    assert res1 == res2

    # Clear cache resets stats
    sanitize_for_tts.cache_clear()
    assert sanitize_for_tts.cache_info().currsize == 0
