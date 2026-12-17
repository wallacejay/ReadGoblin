"""Glyph quirks seen in real Physical Review / RMP PDFs."""
from readgoblin.speech.sanitize import sanitize_for_tts
from readgoblin.text.normalize import normalize_font_glyph_leaks


def test_lunate_epsilon_glyph_is_read_as_epsilon():
    assert sanitize_for_tts("splitting ǫ of the level", lang="en") == "splitting epsilon of the level"


def test_lone_circumflex_letters_are_operator_hats():
    assert sanitize_for_tts("the operator Û 0 acts", lang="en") == "the operator U hat 0 acts"


def test_words_with_circumflex_are_untouched():
    assert sanitize_for_tts("l'île et le château", lang="es") == "l'île et le château"


def test_shifted_plus_before_infinity_and_equals_before_at_sign():
    assert normalize_font_glyph_leaks("Z þ1 dt") == "Z + 1 dt"
    assert normalize_font_glyph_leaks("H ¼ @!0") == "H = @!0"


def test_shifted_plus_glued_to_symbols():
    assert normalize_font_glyph_leaks("Δþ, Δ and Ψþ") == "Δ+, Δ and Ψ+"
    assert normalize_font_glyph_leaks("það er þú") == "það er þú"


def test_shifted_math_font_document_repairs():
    doc = (
        "The detuning Δ ¼ ωL − ωcav and τ ¼ κ−1. The field â ¼ − κ â þ ffiffiffiffiffiffi κex p ain. "
        "The noise Sxx(ω) ≡ R þ∞−∞ dt hxˆ(t)xˆ(0)i eiωt and hx2i."
    )
    out = normalize_font_glyph_leaks(doc)
    assert "Δ = ωL" in out and "τ = κ" in out
    assert "√(κex)" in out
    assert "⟨xˆ(t)xˆ(0)⟩" in out and "⟨x2⟩" in out
    assert "∫ + ∞" in out or "∫ +∞" in out


def test_ordinary_text_with_h_and_i_words_is_untouched():
    text = "The hippo said hi to his friend, and the hair was white."
    assert normalize_font_glyph_leaks(text) == text


def test_literal_quarter_between_symbols_is_equals_only_in_shifted_font_documents():
    doc = "We obtain ⟨â⟩ 1/4 α¯ and ffiffiffiffi Np with Δ 1/4 0, x þ y þ z þ w, but a 1/4 of the sample stays."
    out = normalize_font_glyph_leaks(doc)
    assert "⟨â⟩ = α¯" in out and "√(N)" in out and "Δ = 0" in out
    assert "a 1/4 of the sample" in out
    plain = "Add a 1/4 cup of sugar and ω 1/4 turn."
    assert normalize_font_glyph_leaks(plain) == plain


def test_remaining_shifted_glyphs_in_shifted_font_documents():
    doc = (
        "H 1/4 @!0z þ @g(b þ by) ð1Þ and nb 1/4 xa, !0 1/4 0; the noise ffiffiffiffiffiffi "
        "tail þ x þ y þ z."
    )
    out = normalize_font_glyph_leaks(doc)
    assert "H = ℏω0z" in out
    assert "(1)" in out
    assert "nb = xa" in out and "ω0 = 0" in out
    assert "ffiffi" not in out and "þ" not in out


def test_exclamations_and_emails_are_untouched_without_the_font_signature():
    text = "Wow! Write to a@b.org! 5 !x is not font damage and þetta is Icelandic."
    assert normalize_font_glyph_leaks(text) == text


def test_swash_capitals_leaking_from_the_font_name_are_restored():
    from readgoblin.text.normalize import normalize_font_glyph_leaks

    assert normalize_font_glyph_leaks("/Lswashuis de la /Pswasheña") == "Luis de la Peña"


def test_wiley_symbol_font_codes_are_decoded_only_in_documents_that_use_them():
    from readgoblin.text.normalize import normalize_font_glyph_leaks

    line = "c0(x) \x88 N0 eÿx2=2a2 , where a \x88 \x81\x81\x81 h m! r : E \x87 1 and wave±particle xd=D. "
    out = normalize_font_glyph_leaks(line * 6)
    assert "\x88" not in out and "\x87" not in out and "ÿ" not in out
    assert "c0(x) = N0 e−x2/2a2" in out and "E + 1" in out and "wave-particle" in out and "xd/D" in out
    ordinary = "The ratio x=a is ÿ-free and wave±particle duality is fine."
    assert normalize_font_glyph_leaks(ordinary) == ordinary


def test_tex_acute_accents_in_spanish_books_are_restored():
    from readgoblin.text.normalize import normalize_font_glyph_leaks

    sample = "Introducci¶on y part¶³culas, De¯nici¶on de ¯jo. " * 8
    out = normalize_font_glyph_leaks(sample)
    assert "Introducción y partículas, Definición de fijo." in out and "¶" not in out
    assert normalize_font_glyph_leaks("a paragraph sign ¶ stays") == "a paragraph sign ¶ stays"


def test_dollar_sign_used_as_integral_in_math_text_is_not_read_as_dollars():
    from readgoblin.speech.sanitize import sanitize_for_tts

    out = sanitize_for_tts("The norm is (g, g) = $ 1 5x 2 − 2x dx = 4.", lang="en")
    assert "dollar" not in out and "integral" in out
    assert "dollar" in sanitize_for_tts("The price is $5 million.", lang="en")
