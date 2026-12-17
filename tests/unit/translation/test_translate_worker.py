from readgoblin.ui.workers import TranslateWorker


def test_translate_worker_reports_result():
    done: list[str] = []

    class FakeTranslator:
        def is_available(self):
            return True

        def translate(self, text):
            return "HOLA"

    import readgoblin.ui.workers as wmod

    w = TranslateWorker("Hello world")
    w.finished_text.connect(done.append)

    import readgoblin.translation.argos_translator as amod

    orig = amod.ArgosTranslator
    amod.ArgosTranslator = FakeTranslator
    try:
        w.run()
    finally:
        amod.ArgosTranslator = orig
    assert done == ["HOLA"]
    assert wmod.TranslateWorker is not None


def test_translate_worker_cancel_discards():
    done: list[str] = []
    errors: list[str] = []

    class SlowFake:
        def is_available(self):
            return True

        def translate(self, text):
            import time

            time.sleep(0.2)
            return "x"

    import readgoblin.translation.argos_translator as amod

    orig = amod.ArgosTranslator
    amod.ArgosTranslator = SlowFake
    try:
        w = TranslateWorker("a " * 2000)
        w.finished_text.connect(done.append)
        w.failed.connect(errors.append)
        import threading

        t = threading.Thread(target=w.run)
        t.start()
        w.cancel()
        t.join(timeout=10)
        assert done == []
        assert errors == []
    finally:
        amod.ArgosTranslator = orig


def test_translate_worker_missing_model():
    errors: list[str] = []

    class NoModel:
        def is_available(self):
            return False

    import readgoblin.translation.argos_translator as amod

    orig = amod.ArgosTranslator
    amod.ArgosTranslator = NoModel
    try:
        w = TranslateWorker("hi")
        w.failed.connect(errors.append)
        w.run()
        assert errors == ["English→Spanish model not installed."]
    finally:
        amod.ArgosTranslator = orig


def test_set_translated_preserves_original():
    from readgoblin.app.coordinator import Coordinator

    c = Coordinator()
    c.open_document("tests/fixtures/sample.txt")
    orig = c.extracted.original_text
    c.set_translated("TEXTO TRADUCIDO")
    assert c.extracted.original_text == orig
    assert c.extracted.translated_text == "TEXTO TRADUCIDO"
    assert c.extracted.selected_language == "es"


def test_batch_text_preserves_words_and_paragraphs():
    from readgoblin.ui.workers import batch_text_for_translation

    text = ("Paragraph one with internationalization test. " * 30).strip() + "\n\nParagraph two."
    batches = batch_text_for_translation(text, max_chars=400)
    assert len(batches) > 1
    for b in batches:
        # None of the batches should cut the word "internationalization"
        words = b.split()
        for w in words:
            if "internation" in w:
                assert w == "internationalization" or w.startswith("internationalization.")



def test_translate_worker_keeps_one_translated_paragraph_per_source_paragraph():
    """Long paragraphs are translated in pieces but come back as a single paragraph."""
    import readgoblin.translation.argos_translator as amod

    class Fake:
        def is_available(self):
            return True

        def translate(self, text):
            return "T(" + text[:6] + ")\n\nextra"  # a model may emit breaks inside a paragraph

    long_para = " ".join(f"Sentence number {i} of the long paragraph is here." for i in range(60))
    source = "\n\n".join(["Short one.", long_para, "Short two."])
    done: list[str] = []
    orig = amod.ArgosTranslator
    amod.ArgosTranslator = Fake
    try:
        w = TranslateWorker(source)
        w.finished_text.connect(done.append)
        w.run()
    finally:
        amod.ArgosTranslator = orig
    assert len(done) == 1
    assert len([c for c in done[0].split("\n\n") if c.strip()]) == 3


def test_split_translation_units_cuts_long_paragraphs_at_sentences():
    from readgoblin.ui.workers import split_translation_units

    long_para = " ".join(f"Sentence number {i} of the long paragraph is here." for i in range(60))
    units = split_translation_units("Short.\n\n" + long_para, max_chars=400)
    assert len(units) == 2 and units[0] == ["Short."]
    assert len(units[1]) > 1 and all(len(piece) <= 400 for piece in units[1])
    assert " ".join(units[1]) == long_para
