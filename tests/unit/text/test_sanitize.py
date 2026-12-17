from readgoblin.speech.sanitize import sanitize_for_tts, sanitize_math_for_tts


def test_ligature_to_ascii():
    assert sanitize_for_tts("and\ufb00") == "andff"


def test_acute_to_apostrophe():
    assert sanitize_for_tts("F\u00b4 \u0131sica") == "F' \u0131sica"


def test_control_chars_stripped():
    assert sanitize_for_tts("a\x00b\x0cc\nd") == "abc\nd"


def test_preserves_spanish():
    assert sanitize_for_tts("café, piñata, naïve, México") == "café, piñata, naïve, México"


def test_collapses_spaces():
    assert sanitize_for_tts("a   b\t\tc") == "a b c"


def test_math_modifier_hat_stripped():
    """ˆH (U+02C6 + H) should become just 'H'."""
    result = sanitize_math_for_tts("the operator \u02c6H is Hermitian")
    assert "\u02c6" not in result
    assert "H" in result


def test_math_geq_replaced():
    result = sanitize_math_for_tts("value ≥ 1")
    assert "mayor o igual que" in result
    assert "≥" not in result


def test_math_integral_replaced():
    result = sanitize_math_for_tts("compute ∫ f(x) dx")
    assert "integral de" in result
    assert "∫" not in result


def test_math_superscript_digits_replaced():
    result = sanitize_math_for_tts("energy E² plus m²c⁴")
    assert "²" not in result
    assert "⁴" not in result
    assert "2" in result


def test_math_heavy_block_replaced_by_placeholder():
    """A fragment dominated by math symbols should become [ecuación]."""
    dense_math = "ˆN−1/2 + ˆQx|ξ,N−δe,χ⟩ = ˆQx ˆN−1/2 + |χ,N−δe,χ⟩"
    result = sanitize_math_for_tts(dense_math)
    assert "[ecuación]" in result


def test_math_sanitize_preserves_normal_prose():
    """Normal prose without math should be passed through unchanged (modulo spaces)."""
    prose = "We study the properties of the quantum system in detail."
    result = sanitize_math_for_tts(prose)
    assert "We study" in result
    assert "[ecuación]" not in result


def test_sanitize_for_tts_integrates_math():
    """sanitize_for_tts should call sanitize_math_for_tts transparently."""
    text = "the ground state energy ≥ 0 is bounded below."
    result = sanitize_for_tts(text)
    assert "≥" not in result
    assert "greater than or equal to" in result  # English text, default language: English (not Spanish)


def test_emojis_stripped_from_tts():
    """Emojis and pictographs must be stripped so TTS does not speak icon names."""
    text = "ReadGoblin 📖🎙️ is awesome 🌟🚀!"
    result = sanitize_for_tts(text)
    assert "📖" not in result
    assert "🎙" not in result
    assert "🌟" not in result
    assert "🚀" not in result
    assert result == "ReadGoblin is awesome !"


# ── Typographic replacements (_TYPOGRAPHIC_REPLACEMENTS) ─────────────────────
# These were added specifically to fix the ONNX index-out-of-bounds crash that
# occurred when documents contained smart quotes or other high-codepoint chars.
# Removing or breaking any of these entries will cause TTS synthesis to crash.

def test_smart_quotes_replaced():
    """Unicode smart quotes must become plain ASCII quotes before TTS."""
    assert sanitize_for_tts("\u201cHello world\u201d") == '"Hello world"'
    assert sanitize_for_tts("\u2018it\u2019s") == "'it's"


def test_em_and_en_dash_replaced():
    """Em dash and en dash must be converted to a pause (', ') for natural TTS rhythm."""
    result_em = sanitize_for_tts("life\u2014and death")
    assert "\u2014" not in result_em
    assert "life" in result_em and "death" in result_em

    result_en = sanitize_for_tts("pages 10\u201320")
    assert "\u2013" not in result_en
    assert "pages" in result_en and "20" in result_en


def test_nbsp_and_zero_width_chars_cleaned():
    """Non-breaking spaces and zero-width chars must not reach the TTS engine."""
    # NBSP (U+00A0) → regular space
    result = sanitize_for_tts("word\u00a0word")
    assert "\u00a0" not in result
    assert "word word" in result

    # Zero-width space (U+200B) → stripped
    result2 = sanitize_for_tts("split\u200bword")
    assert "\u200b" not in result2

    # BOM (U+FEFF) → stripped
    result3 = sanitize_for_tts("\ufefftextstart")
    assert "\ufeff" not in result3
    assert "textstart" in result3


def test_tts_safe_chars_strips_out_of_range():
    """The _TTS_SAFE_CHARS safety net must strip any character above U+024F
    that was not already handled by the typographic replacements.
    This is the last line of defence against ONNX index-out-of-bounds crashes."""
    # Greek letters (U+0391+) are outside the allowed range → stripped
    result = sanitize_for_tts("energy E\u03b1\u03b2 value")
    assert "\u03b1" not in result
    assert "\u03b2" not in result
    assert "energy E" in result
    assert "value" in result

    # Latin Extended-B (U+0180–U+024F) boundary: U+024F must pass through
    result2 = sanitize_for_tts("caf\u00e9")  # U+00E9 é — within Latin Extended
    assert "\u00e9" in result2  # é preserved


def test_markdown_formatting_stripped_for_tts():
    """Markdown bold, italic, headers, tasks, and code fences must be stripped so TTS reads clean prose."""
    md = "**muy importante**, *en cursiva*, `codigo`, y ~~tachado~~."
    res = sanitize_for_tts(md, lang="es")
    assert "**" not in res
    assert "*" not in res
    assert "`" not in res
    assert "~~" not in res
    assert "muy importante, en cursiva, codigo, y tachado." in res

    headers_and_tasks = "### Resumen\n- [x] Tarea uno\n> Cita importante"
    res2 = sanitize_for_tts(headers_and_tasks, lang="es")
    assert "###" not in res2
    assert "[x]" not in res2
    assert ">" not in res2
    assert "Resumen" in res2
    assert "Tarea uno" in res2
    assert "Cita importante" in res2


def test_multiplication_asterisk_preserved_and_spoken():
    """Multiplication using asterisk must NOT be stripped as markdown, but verbalized as 'por' or 'times'."""
    res_es = sanitize_for_tts("El resultado es 3 * 5 = 15.", lang="es")
    assert "3 por 5 = 15." in res_es

    res_en = sanitize_for_tts("The result is 3 * 5 = 15.", lang="en")
    assert "3 times 5 = 15." in res_en


def test_citations_stripped_while_intervals_preserved():
    """Bibliographical citations [1], [2, 3] should be silenced, while intervals [0, 1] must be preserved."""
    citation = "Como demostró Einstein [1, 2], la energía es relativa."
    res_cit = sanitize_for_tts(citation, lang="es")
    assert "[1, 2]" not in res_cit
    assert "Einstein, la energía es relativa." in res_cit or "Einstein la energía es relativa." in res_cit

    interval = "La función f(x) está definida en el intervalo [0, 1]."
    res_int = sanitize_for_tts(interval, lang="es")
    assert "0 a 1" in res_int

    interval_en = "The probability p is bounded in [0, 1]."
    res_int_en = sanitize_for_tts(interval_en, lang="en")
    assert "0 to 1" in res_int_en


def test_urls_summarized_to_spoken_domains():
    """Long URLs should be transformed into friendly spoken domain summaries."""
    text_es = "Visite https://openai.com/research/paper?id=123 para más detalles."
    res_es = sanitize_for_tts(text_es, lang="es", speak_links=True)
    assert "https://" not in res_es
    assert "?id=123" not in res_es
    assert "enlace a openai punto com" in res_es

    text_en = "Visit https://python.org/downloads for instructions."
    res_en = sanitize_for_tts(text_en, lang="en", speak_links=True)
    assert "https://" not in res_en
    assert "link to python dot org" in res_en


def test_bilingual_math_operators_and_placeholders():
    """Math symbols and dense equations should be translated according to the target language."""
    # Spanish
    es_math = "Para todo x ≥ 0 y y ∈ A."
    res_es = sanitize_for_tts(es_math, lang="es")
    assert "mayor o igual que" in res_es
    assert "pertenece a" in res_es

    # English
    en_math = "For all x ≥ 0 and y ∈ A."
    res_en = sanitize_for_tts(en_math, lang="en")
    assert "greater than or equal to" in res_en
    assert "in A" in res_en

    # Dense equation placeholder in English vs Spanish
    dense = "ˆN−1/2 + ˆQx|ξ,N−δe,χ⟩ = ˆQx ˆN−1/2 + |χ,N−δe,χ⟩"
    assert "[ecuación]" in sanitize_for_tts(dense, lang="es")
    assert "[equation]" in sanitize_for_tts(dense, lang="en")


def test_dingbats_box_drawing_and_icons_stripped():
    """Decorative box characters and dingbat symbols must be cleanly stripped."""
    text = "┌──────┐\n│ Info │ ★ Aprobado ✔\n└──────┘"
    res = sanitize_for_tts(text, lang="es")
    assert "┌" not in res
    assert "│" not in res
    assert "★" not in res
    assert "✔" not in res
    assert "Info" in res
    assert "Aprobado" in res


def test_slash_abbreviations_spoken_cleanly():
    """Common slash abbreviations like 'y/o' or 'km/h' should be verbalized naturally."""
    res_es = sanitize_for_tts("Aceptamos efectivo y/o tarjeta a 60 km/h.", lang="es")
    assert "y o" in res_es
    assert "kilómetros por hora" in res_es

    res_en = sanitize_for_tts("Select red and/or blue at 100 km/h.", lang="en")
    assert "and or" in res_en
    assert "kilometers per hour" in res_en
