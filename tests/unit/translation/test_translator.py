import pytest

from readgoblin.translation.argos_translator import ArgosTranslator


def test_conforms_to_protocol():
    t = ArgosTranslator()
    assert hasattr(t, "is_available")
    assert hasattr(t, "translate")
    assert t.source_lang == "en"
    assert t.target_lang == "es"


def test_is_available_false_when_no_model(monkeypatch):
    t = ArgosTranslator()
    # Simulate missing model by patching get_installed_languages to return empty list
    try:
        import argostranslate.translate as at_mod
        monkeypatch.setattr(at_mod, "get_installed_languages", lambda: [])
        t._trans = None  # reset cached translation object
        assert t.is_available() is False
    except ImportError:
        # argostranslate not installed at all → must also return False
        assert t.is_available() is False


def test_translate_empty_returns_empty():
    t = ArgosTranslator()
    assert t.translate("   ") == "   "


def test_chunking_long_text(monkeypatch):
    from readgoblin.app.errors import TranslationError
    t = ArgosTranslator()
    import socket
    try:
        import urllib3  # Pre-warm module-level IPv6 detection probe before blocking socket
    except ImportError:
        pass

    attempts = []
    def fail(*a, **k):
        attempts.append(("socket", a, k))
        raise AssertionError("Network during translate")

    monkeypatch.setattr(socket, "socket", fail)
    monkeypatch.setattr(socket, "create_connection", fail)
    long_text = "Hello world. " * 70
    try:
        res = t.translate(long_text)
        assert len(res) > 0
    except Exception as e:
        err = str(e).lower()
        assert "network" not in err, f"Unexpected network-related error: {e}"
    assert attempts == [], f"Network access attempted during chunking translation: {attempts}"


def test_download_and_install_translation_model_validates_path(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock
    import zipfile
    from readgoblin.translation.argos_translator import download_and_install_translation_model

    pkg_mock = MagicMock()
    pkg_mock.from_code = "en"
    pkg_mock.to_code = "es"
    pkg_mock.links = []  # local / provider package: no HTTP link, so its own download() is used

    # Create dummy valid argosmodel
    archive_path = tmp_path / "valid.argosmodel"
    with zipfile.ZipFile(archive_path, "w") as zf:
        zf.writestr("metadata.json", json.dumps({"package_version": "1.0"}))
        zf.writestr("model", b"dummy" * 500)

    pkg_mock.download.return_value = archive_path

    monkeypatch.setattr("argostranslate.package.update_package_index", lambda: None)
    monkeypatch.setattr("argostranslate.package.get_available_packages", lambda: [pkg_mock])
    installed = []
    monkeypatch.setattr("argostranslate.package.install_from_path", lambda p: installed.append(p))

    res = download_and_install_translation_model("en", "es")
    assert res is True
    assert len(installed) == 1


def test_chunk_text_safe_preserves_word_boundaries():
    from readgoblin.translation.argos_translator import _chunk_text_safe

    # 1. Short text returns single chunk
    assert _chunk_text_safe("Hello world", max_chars=800) == ["Hello world"]

    # 2. Text longer than max_chars splits at sentence/word boundary without butchering words
    sentences = ["The international committee announced the new scientific discovery."] * 20
    long_text = " ".join(sentences)
    assert len(long_text) > 800

    chunks = _chunk_text_safe(long_text, max_chars=800)
    assert len(chunks) >= 2
    for c in chunks:
        assert len(c) <= 800
        # Words must not be cut in half
        assert not c.startswith("al committee")
        assert not c.endswith("internation")


def test_collapse_spaced_letters():
    from readgoblin.translation.argos_translator import collapse_spaced_letters

    spaced = "N ú m e r o   d e   h o r a s   d e   a y u d a n t e   d e   p r o f e s o r   a s i g n a d a s :"
    collapsed = collapse_spaced_letters(spaced)
    assert "Número" in collapsed
    assert "horas" in collapsed
    assert "ayudante" in collapsed
    assert "profesor" in collapsed
    assert "asignadas" in collapsed

    # Single-letter words in normal sentences should NOT be collapsed
    normal = "Voy a la tienda y a la playa"
    assert collapse_spaced_letters(normal) == normal


def test_mask_and_unmask_placeholders():
    from readgoblin.translation.argos_translator import (
        mask_translation_placeholders,
        unmask_translation_placeholders,
    )

    sample = (
        "Form: ___________________ [x] ( ) Checkbox: ☐\n"
        "Link: https://example.com/test. Email: dev@example.com\n"
        "Math: $$x^2 + y^2 = z^2$$ and $E=mc^2$\n"
        "Code: `print('hello')`"
    )

    masked, placeholders = mask_translation_placeholders(sample)
    assert len(placeholders) >= 7
    for i in range(len(placeholders)):
        assert f"[RG{i}]" in masked

    # Exact unmasking
    restored = unmask_translation_placeholders(masked, placeholders)
    assert restored == sample


def test_unmask_placeholders_robust_to_tokenizer_variations():
    from readgoblin.translation.argos_translator import unmask_translation_placeholders

    placeholders = ["https://example.com", "___________", "$x+y=z$"]
    # Simulated NMT output with spaces or casing
    translated = "Link: [ RG0 ] and line: [rg1] and math: [ RG2 ]"
    restored = unmask_translation_placeholders(translated, placeholders)
    assert restored == "Link: https://example.com and line: ___________ and math: $x+y=z$"

    # Fallback when model omits a placeholder
    omitted_trans = "Link: [RG0] but lost the rest."
    restored_omitted = unmask_translation_placeholders(omitted_trans, placeholders)
    assert "___________" in restored_omitted
    assert "$x+y=z$" in restored_omitted


def test_has_repetition_loop():
    from readgoblin.translation.argos_translator import has_repetition_loop

    assert has_repetition_loop("mainstremainstremainstremainstremainstre")
    assert has_repetition_loop("word word word word word")
    assert not has_repetition_loop("This is a completely normal translation text.")
    assert not has_repetition_loop("ha ha ha")
    assert not has_repetition_loop("Mississippi")


def test_translate_repetition_fallback(monkeypatch):
    from readgoblin.translation.argos_translator import ArgosTranslator

    class BuggyTranslator:
        def translate(self, text):
            return "broken" * 50

    t = ArgosTranslator(source_lang="es", target_lang="en")
    monkeypatch.setattr(t, "_get_translation", lambda: BuggyTranslator())

    # When model enters degenerate repetition, fallback should return original text
    result = t.translate("Texto de entrada válido.")
    assert "Texto de entrada" in result


def test_is_translation_pair_installed_with_custom_folder_name(tmp_path, monkeypatch):
    import json
    import sys
    from readgoblin.translation.argos_translator import is_translation_pair_installed

    # Mock package directory with translate-es_en-1_9
    pkg_dir = tmp_path / "packages"
    es_en_dir = pkg_dir / "translate-es_en-1_9"
    es_en_dir.mkdir(parents=True)
    meta = {"from_code": "es", "to_code": "en", "package_version": "1.9"}
    (es_en_dir / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")

    monkeypatch.setattr("readgoblin.translation.argos_translator.get_argos_packages_dir", lambda: pkg_dir)
    # Ensure sys.modules does not contain argostranslate.translate to test fast disk path
    monkeypatch.delitem(sys.modules, "argostranslate.translate", raising=False)

    assert is_translation_pair_installed("es", "en") is True
    assert is_translation_pair_installed("en", "es") is False


def test_get_argos_packages_dir_frozen_portable(tmp_path, monkeypatch):
    import sys
    from pathlib import Path
    from readgoblin.translation.argos_translator import get_argos_packages_dir

    fake_exe = tmp_path / "ReadGoblin.exe"
    fake_exe.touch()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.delenv("ARGOS_PACKAGES_DIR", raising=False)

    pkg_dir = get_argos_packages_dir()
    assert pkg_dir == tmp_path / "data" / "argos-translate" / "packages"

def test_pre_normalize_scientific_text():
    from readgoblin.translation.argos_translator import pre_normalize_scientific_text

    raw = "transition,η= 2g/ √ωaωc→η c = 1, polarization⟨σ z⟩ and rather than theT=0 value and pointη × = 2"
    norm = pre_normalize_scientific_text(raw)
    assert "transition, η=" in norm
    assert "polarization ⟨σ z⟩" in norm
    assert "the T=0" in norm
    assert "point η" in norm


def test_mask_preserves_unwrapped_quantum_math_and_greek():
    from readgoblin.translation.argos_translator import (
        mask_translation_placeholders,
        unmask_translation_placeholders,
    )

    sample = (
        "operator Π =σ z⊗(−1) n and driving is odd, "
        "function uA(ω) bounded, state ⟨σ z⟩, param η= 2g/ √ωaωc→η c = 1, "
        "scaling µ LQU≈0.5, point η × = 2 1/4"
    )
    masked, ph = mask_translation_placeholders(sample)
    # Ensure quantum symbols are captured in placeholders
    assert any("Π" in p for p in ph)
    assert any("⊗" in p for p in ph)
    assert any("⟨σ z⟩" in p for p in ph)
    assert any("uA(ω)" in p for p in ph)

    # Restoration roundtrip
    restored = unmask_translation_placeholders(masked, ph)
    assert restored == sample


def test_translate_long_compound_sentence_with_colons_no_truncation():
    from readgoblin.translation.argos_translator import ArgosTranslator

    t = ArgosTranslator()
    if not t.is_available():
        pytest.skip("Argos translation model EN->ES not installed locally")

    sentence = (
        "We prove an exact parity theorem: whenever the equilibrium Hamiltonian commutes with the "
        "parity operator and the driving is parity-odd, the first-order correction to the LQU correlation "
        "matrix vanishes on the diagonal, forcing the driven LQU to remain bounded by its equilibrium value, "
        "for all frequencies: driving can only suppress, never enhance, ground-state discord."
    )
    translated = t.translate(sentence)
    # The tail clause must not be truncated
    assert "conducir" in translated.lower() or "driving" in translated.lower() or "suprimir" in translated.lower() or "discordia" in translated.lower()
    assert ":" in translated
    # Delimiters preserved
    assert translated.count(":") >= 2



def test_download_and_install_translation_model_progress_chunks(tmp_path, monkeypatch):
    import io
    import json
    import zipfile
    from unittest.mock import MagicMock
    from readgoblin.translation.argos_translator import download_and_install_translation_model

    # Create dummy valid argosmodel
    archive_path = tmp_path / "stream_valid.argosmodel"
    with zipfile.ZipFile(archive_path, "w") as zf:
        zf.writestr("metadata.json", json.dumps({"package_version": "1.0"}))
        zf.writestr("model", b"dummy_model_bytes" * 200)

    archive_bytes = archive_path.read_bytes()

    class MockResponse(io.BytesIO):
        def __init__(self, data):
            super().__init__(data)
            self.headers = {"Content-Length": str(len(data))}
        def geturl(self):
            return "https://argos-net.com/v1/translate-en_es-1_0.argosmodel"
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass

    mock_opener = MagicMock()
    mock_opener.open.return_value = MockResponse(archive_bytes)
    monkeypatch.setattr("readgoblin.translation.argos_translator.create_safe_opener", lambda *args, **kwargs: mock_opener)
    monkeypatch.setattr("argostranslate.package.update_package_index", lambda: None)
    monkeypatch.setattr("argostranslate.settings.downloads_dir", tmp_path / "downloads")

    pkg = MagicMock(spec=[])
    pkg.from_code = "en"
    pkg.to_code = "es"
    pkg.links = ["https://argos-net.com/v1/translate-en_es-1_0.argosmodel"]

    monkeypatch.setattr("argostranslate.package.get_available_packages", lambda: [pkg])
    installed = []
    monkeypatch.setattr("argostranslate.package.install_from_path", lambda p: installed.append(p))

    progress_reports = []
    def on_prog(pct, dl, tot):
        progress_reports.append((pct, dl, tot))

    res = download_and_install_translation_model(
        "en", "es",
        progress_callback=on_prog,
    )
    assert res is True
    assert len(progress_reports) > 0
    assert progress_reports[-1][0] == 100
    assert len(installed) == 1


def test_remote_package_with_download_method_uses_guarded_downloader(monkeypatch):
    """Argos packages always expose download(); remote ones must still pass the domain allow-list."""
    from unittest.mock import MagicMock

    import pytest

    from readgoblin.app.errors import TranslationError
    from readgoblin.translation.argos_translator import download_and_install_translation_model

    pkg = MagicMock()
    pkg.from_code, pkg.to_code = "en", "es"
    pkg.links = ["https://evil.example.com/translate-en_es.argosmodel"]
    monkeypatch.setattr("argostranslate.package.update_package_index", lambda: None)
    monkeypatch.setattr("argostranslate.package.get_available_packages", lambda: [pkg])

    with pytest.raises(TranslationError, match="Security validation failed"):
        download_and_install_translation_model("en", "es")
    pkg.download.assert_not_called()


def _stalled_download_setup(tmp_path, monkeypatch, response):
    from unittest.mock import MagicMock

    mock_opener = MagicMock()
    mock_opener.open.return_value = response
    monkeypatch.setattr("readgoblin.translation.argos_translator.create_safe_opener", lambda *a, **k: mock_opener)
    monkeypatch.setattr("argostranslate.package.update_package_index", lambda: None)
    monkeypatch.setattr("argostranslate.settings.downloads_dir", tmp_path / "downloads")
    pkg = MagicMock(spec=[])
    pkg.from_code = "en"
    pkg.to_code = "es"
    pkg.links = ["https://argos-net.com/v1/translate-en_es-1_0.argosmodel"]
    monkeypatch.setattr("argostranslate.package.get_available_packages", lambda: [pkg])
    monkeypatch.setattr("argostranslate.package.install_from_path", lambda p: None)


class _StalledResponse:
    """A connection that never delivers data: every read times out."""

    headers = {"Content-Length": "1000000"}

    def __init__(self):
        self.reads = 0

    def geturl(self):
        return "https://argos-net.com/v1/translate-en_es-1_0.argosmodel"

    def read(self, _size):
        self.reads += 1
        raise TimeoutError("timed out")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def test_cancel_is_honoured_while_the_connection_is_stalled(tmp_path, monkeypatch):
    from readgoblin.translation.argos_translator import download_and_install_translation_model

    response = _StalledResponse()
    _stalled_download_setup(tmp_path, monkeypatch, response)
    res = download_and_install_translation_model("en", "es", is_cancelled=lambda: response.reads >= 2)
    assert res is False
    assert not list((tmp_path / "downloads").glob("*.tmp"))


def test_stalled_connection_gives_up_after_repeated_timeouts(tmp_path, monkeypatch):
    import pytest

    from readgoblin.app.errors import TranslationError
    from readgoblin.translation.argos_translator import download_and_install_translation_model

    response = _StalledResponse()
    _stalled_download_setup(tmp_path, monkeypatch, response)
    with pytest.raises(TranslationError):
        download_and_install_translation_model("en", "es")
    assert response.reads == 5


from readgoblin.translation import argos_translator as _argos  # noqa: E402

# Captured at import time: conftest replaces the function with a stub for every test.
_REAL_INSTALLED_ENGLISH_TARGETS = _argos.installed_english_targets


def test_installed_english_targets_lists_installed_models_in_registry_order(monkeypatch):
    monkeypatch.setattr(_argos, "installed_english_targets", _REAL_INSTALLED_ENGLISH_TARGETS)
    installed = {("en", "de"), ("en", "fr"), ("fr", "en")}
    monkeypatch.setattr(_argos, "is_translation_pair_installed", lambda src, tgt: (src, tgt) in installed)
    assert _argos.installed_english_targets() == ["fr", "de"]
