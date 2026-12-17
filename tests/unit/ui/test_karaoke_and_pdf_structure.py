import pytest
from PySide6.QtWidgets import QApplication

from readgoblin.speech.base import Voice
from readgoblin.text.normalize import unwrap_pdf_text
from readgoblin.ui.preview import DocumentPreviewWidget, InteractiveTextEdit
from readgoblin.ui.workers import SpeakWorker



class DummyEngine:
    def __init__(self):
        self.spoken: list[str] = []

    def set_speed(self, speed: float) -> None:
        pass

    def start(self, text: str, voice: Voice, speed: float) -> None:
        self.spoken.append(text)

    def stop(self) -> None:
        pass


def test_interactive_text_edit_phrase_resolution(qapp):
    edit = InteractiveTextEdit()
    chunk0 = "First sentence of doc. Second sentence of doc. Third sentence here."
    chunk1 = "Fourth sentence starts here. Fifth sentence follows."
    full_text = f"{chunk0}\n\n{chunk1}"
    edit.setPlainText(full_text)
    edit.set_chunks([chunk0, chunk1])

    # Offset of chunk0, first sentence
    chunk_idx, phrase_idx = edit._resolve_chunk_and_phrase(5)
    assert chunk_idx == 0
    assert phrase_idx == 0

    # Offset inside second sentence
    offset_s2 = chunk0.find("Second") + 4
    chunk_idx, phrase_idx = edit._resolve_chunk_and_phrase(offset_s2)
    assert chunk_idx == 0
    assert phrase_idx == 1

    # Offset inside third sentence
    offset_s3 = chunk0.find("Third") + 2
    chunk_idx, phrase_idx = edit._resolve_chunk_and_phrase(offset_s3)
    assert chunk_idx == 0
    assert phrase_idx == 2

    # Offset inside second chunk, second sentence
    offset_c1_s2 = len(chunk0) + 2 + chunk1.find("Fifth") + 3
    chunk_idx, phrase_idx = edit._resolve_chunk_and_phrase(offset_c1_s2)
    assert chunk_idx == 1
    assert phrase_idx == 1


def test_speak_worker_start_phrase_index():
    v = Voice(id="x", name="x", language="en", engine="fake")
    chunk0 = "Sentence one. Sentence two. Sentence three."
    chunk1 = "Sentence four."

    w = SpeakWorker(
        lambda: DummyEngine(),
        v,
        [chunk0, chunk1],
        start_index=0,
        speed=1.0,
        start_phrase_index=1,
    )
    w.run()
    assert w.engine is not None
    assert w.engine.spoken == ["Sentence two.", "Sentence three.", "Sentence four."]

    w2 = SpeakWorker(
        lambda: DummyEngine(),
        v,
        [chunk0, chunk1],
        start_index=0,
        speed=1.0,
        start_phrase_index=2,
    )
    w2.run()
    assert w2.engine is not None
    assert w2.engine.spoken == ["Sentence three.", "Sentence four."]


def test_preview_paragraph_highlight_and_scroll(qapp):
    w = DocumentPreviewWidget()
    text = "Artificial intelligence models are transforming various scientific fields rapidly."
    w.set_original_text(text)

    w.highlight_chunk(text, phrase_text=text)

    sels = w.original_edit.extraSelections()
    assert len(sels) == 1
    assert sels[0].cursor.selectedText() == text


def test_unwrap_pdf_text_heading_isolation():
    raw_pdf = (
        "This is an introductory line.\n"
        "Abstract\n"
        "This paper presents a new system.\n"
        "1. Introduction\n"
        "We discuss recent developments.\n"
        "II. Methods\n"
        "We evaluate the algorithm.\n"
        "References\n"
        "[1] Author et al."
    )
    unwrapped = unwrap_pdf_text(raw_pdf)
    paragraphs = unwrapped.split("\n\n")

    assert "Abstract" in paragraphs
    assert "1. Introduction" in paragraphs
    assert "II. Methods" in paragraphs
    assert "References" in paragraphs


def test_unwrap_pdf_text_long_block_segmentation():
    sentence = "Deep learning representations continue to improve across visual and linguistic benchmarks. "
    raw_long = (sentence * 8).strip()
    unwrapped = unwrap_pdf_text(raw_long)
    blocks = [b for b in unwrapped.split("\n\n") if b.strip()]

    assert len(blocks) > 1
    for b in blocks:
        assert len(b) <= 650


def test_interactive_text_edit_word_resolution(qapp):
    edit = InteractiveTextEdit()
    chunk0 = "The quick brown fox jumps over the lazy dog."
    full_text = chunk0
    edit.setPlainText(full_text)
    edit.set_chunks([chunk0])

    # Word 0: "The" (offset 1)
    c, p, w = edit._resolve_chunk_phrase_and_word(1)
    assert (c, p, w) == (0, 0, 0)

    # Word 3: "fox" (offset around "fox")
    offset_fox = chunk0.find("fox") + 1
    c, p, w = edit._resolve_chunk_phrase_and_word(offset_fox)
    assert (c, p, w) == (0, 0, 3)

    # Word 8: "dog." (offset at end of dog)
    offset_dog = chunk0.find("dog") + 1
    c, p, w = edit._resolve_chunk_phrase_and_word(offset_dog)
    assert (c, p, w) == (0, 0, 8)


def test_speak_worker_start_word_index():
    v = Voice(id="x", name="x", language="en", engine="fake")
    chunk0 = "Sentence one. The quick brown fox jumps over the lazy dog. Sentence three."
    chunk1 = "Next paragraph starts here."

    spoken_signals = []

    w = SpeakWorker(
        lambda: DummyEngine(),
        v,
        [chunk0, chunk1],
        start_index=0,
        speed=1.0,
        start_phrase_index=1,
        start_word_index=3,  # "fox"
    )
    w.phrase_started.connect(lambda *args: spoken_signals.append(args))
    w.run()

    assert w.engine is not None
    # Starting phrase (phrase 1) should be sliced starting from word 3 ("fox jumps over the lazy dog.")
    assert w.engine.spoken[0] == "fox jumps over the lazy dog."
    # Subsequent phrase in chunk0 should be spoken in full
    assert w.engine.spoken[1] == "Sentence three."
    # Subsequent chunk should be spoken in full
    assert w.engine.spoken[2] == "Next paragraph starts here."

    # Verify phrase_started signals emitted (chunk_idx, phrase_idx, phrase_text, start_word_idx)
    assert spoken_signals[0][0] == 0  # chunk 0
    assert spoken_signals[0][1] == 1  # phrase 1
    assert spoken_signals[0][3] == 3  # word 3
    assert spoken_signals[1][1] == 2  # phrase 2
    assert spoken_signals[1][3] == 0  # word 0 (full phrase)


def test_paragraph_highlight_chunk_selection(qapp):
    w = DocumentPreviewWidget()
    text = "The quick brown fox jumps over the lazy dog."
    w.set_original_text(text)

    w.highlight_chunk(text, phrase_text=text)

    sels = w.original_edit.extraSelections()
    assert len(sels) == 1
    assert sels[0].cursor.selectedText() == text


def test_paragraph_highlight_preserves_full_paragraph(qapp):
    w = DocumentPreviewWidget()
    text = "El gato, extraordinariamente inteligente, duerme plácidamente."
    w.set_original_text(text)

    w.highlight_chunk(text, phrase_text=text, duration_sec=3.0)

    sels = w.original_edit.extraSelections()
    assert len(sels) == 1
    assert sels[0].cursor.selectedText() == text


def test_speak_worker_emits_audio_duration():
    v = Voice(id="x", name="x", language="en", engine="fake")
    chunk = "Sentence with exact duration."

    class EngineWithDuration:
        def __init__(self):
            self.spoken = []

        def set_speed(self, s): pass

        def start(self, text, voice, speed, on_playback_start=None):
            self.spoken.append(text)
            if on_playback_start is not None:
                on_playback_start(2.75)

    signals = []
    worker = SpeakWorker(lambda: EngineWithDuration(), v, [chunk])
    worker.phrase_started.connect(lambda *args: signals.append(args))
    worker.run()

    assert len(signals) == 1
    # Check that duration 2.75 was emitted as the 5th argument
    assert signals[0][4] == 2.75


def test_unwrap_pdf_preserves_affiliation_abstract_boundary():
    raw_text = (
        "Departamento de Física, Instituto de Ciencias y Tecnologías,\n"
        "Universidad Nacional Autónoma de México, Apartado Postal 500, 10000 Central, Mexico\n\n"
        "We apply a recently developed linear-response perturbation theory for the local quantum uncertainty "
        "(LQU) to the quantum Rabi model (QRM), treating the two-level–bosonic bipartition."
    )
    unwrapped = unwrap_pdf_text(raw_text)
    paragraphs = [p.strip() for p in unwrapped.split("\n\n") if p.strip()]

    # Affiliation without terminal period and abstract starting with uppercase must NOT be merged
    assert len(paragraphs) == 2
    assert "Mexico" in paragraphs[0]
    assert paragraphs[1].startswith("We apply")
    assert "Mexico We apply" not in unwrapped


def test_font_boundary_extractor_detects_italic_to_normal_transition():
    from readgoblin.document.pdf_reader import _extract_page_with_font_boundaries

    class MockPage:
        def extract_text(self, visitor_text=None):
            if visitor_text is None:
                return "Mock text"
            # Simulate PDF stream: Italic affiliation, then normal abstract
            visitor_text(
                "Departamento de Física, Instituto de Ciencias y Tecnologías, Mexico",
                None, None, {"/BaseFont": "/Times-Italic"}, 10
            )
            visitor_text(
                "\nWe apply a recently developed linear-response theory.",
                None, None, {"/BaseFont": "/Times-Roman"}, 10
            )
            return "dummy"

    extracted = _extract_page_with_font_boundaries(MockPage())
    # Should contain \n\n between the italic affiliation and the normal abstract
    assert "Mexico\n\n" in extracted or "\n\nWe apply" in extracted


def test_phrase_highlight_does_not_match_substring_in_previous_sentence(qapp):
    w = DocumentPreviewWidget()
    w.karaoke_mode = "word"
    doc_text = (
        "Las tecnologías cuánticas buscan aprovechar propiedades especiales de la luz "
        "y la materia para desarrollar nuevas formas de comunicación, procesamiento de "
        "información y medición. En este contexto, una tarea importante es generar pares de "
        "fotones, es decir, partículas individuales de luz, que estén correlacionados."
    )
    w.set_original_text(doc_text)

    # Highlight sentence 2 which starts with "En este contexto..."
    phrase2 = (
        "En este contexto, una tarea importante es generar pares de fotones, "
        "es decir, partículas individuales de luz, que estén correlacionados."
    )
    w.highlight_chunk(chunk_text=doc_text, phrase_text=phrase2)

    # The sentence selection must cover sentence 2 ("En este contexto...") without highlighting previous sentence
    sels = w.original_edit.extraSelections()
    assert len(sels) == 1
    selected_text = sels[0].cursor.selectedText()
    assert "En este contexto" in selected_text
    assert "tecnologías cuánticas" not in selected_text


def test_pause_preserves_highlight_and_does_not_reset_to_start(qapp):
    w = DocumentPreviewWidget()
    p1 = "Primer párrafo de prueba con suficiente texto."
    p2 = "Segundo párrafo que estamos leyendo con mucha atención."
    w.set_original_text(f"{p1}\n\n{p2}")

    # Highlight second paragraph
    w.highlight_chunk(chunk_text=p2)

    # Simulate pause
    w.pause_highlight()

    # Extra selections should still be visible (frozen on paused paragraph)
    sels = w.original_edit.extraSelections()
    assert len(sels) == 1
    assert sels[0].cursor.selectedText() == p2
    assert w.original_edit.textCursor().position() >= 0


def test_paragraph_highlight_mode_covers_whole_chunk_without_word_timer(qapp):
    w = DocumentPreviewWidget()
    p1 = "Primer párrafo del documento con varias palabras para leer."
    p2 = "Segundo párrafo que se debe subrayar por completo de principio a fin."
    full_text = f"{p1}\n\n{p2}"
    w.set_original_text(full_text)

    # Highlight paragraph 2
    w.highlight_chunk(chunk_text=p2)

    # Exactly 1 selection covering the entire paragraph
    sels = w.original_edit.extraSelections()
    assert len(sels) == 1
    assert sels[0].cursor.selectedText() == p2


def test_smooth_scroll_to_paragraph_positions_viewport(qapp):
    w = DocumentPreviewWidget()
    paragraphs = [f"Párrafo número {i}: texto de lectura de prueba suficiente para llenar líneas." for i in range(30)]
    w.set_original_text("\n\n".join(paragraphs))

    target_p = paragraphs[15]
    w.highlight_chunk(chunk_text=target_p)

    # Paragraph must be selected
    sels = w.original_edit.extraSelections()
    assert len(sels) == 1
    assert sels[0].cursor.selectedText() == target_p
    # Position in editor text must match target paragraph
    assert sels[0].cursor.selectionStart() > 0


def test_font_boundary_extractor_with_intermediate_whitespace_and_indirect_objects():
    from readgoblin.document.pdf_reader import _extract_page_with_font_boundaries

    class MockIndirect:
        def __init__(self, obj):
            self._obj = obj
        def get_object(self):
            return self._obj

    class MockPage:
        def extract_text(self, visitor_text=None):
            if visitor_text is None:
                return "Mock text"
            # Italic affiliation
            visitor_text(
                "Departamento de Física, Instituto de Ciencias y Tecnologías, Mexico",
                None, None,
                {"/BaseFont": MockIndirect("/NimbusRomNo9L-ReguItal"), "/FontDescriptor": MockIndirect({"/Flags": MockIndirect(96)})},
                9.0
            )
            # Intermediate whitespace/newline (common in pypdf text extraction)
            visitor_text("\n", None, None, None, None)
            # Regular abstract font
            visitor_text(
                "We apply a recently developed linear-response theory.",
                None, None,
                {"/BaseFont": MockIndirect("/Times-Roman"), "/FontDescriptor": MockIndirect({"/Flags": MockIndirect(32)})},
                10.0
            )
            return "dummy"

    extracted = _extract_page_with_font_boundaries(MockPage())
    assert "Mexico\n\nWe apply" in extracted or ("Mexico\n\n" in extracted and "We apply" in extracted)


def test_unwrap_pdf_fused_affiliation_and_abstract_same_line():
    from readgoblin.text.normalize import unwrap_pdf_text
    raw = (
        "Departamento de Física, Instituto de Ciencias y Tecnologías, "
        "Universidad Nacional Autónoma de México, Apartado Postal 500, 10000 Central, Mexico "
        "We apply a recently developed linear-response perturbation theory for the local quantum uncertainty "
        "(LQU) to the quantum Rabi model (QRM), treating the two-level–bosonic bipartition in the ultrastrong- "
        "and deep-strong-coupling regimes."
    )
    unwrapped = unwrap_pdf_text(raw)
    paras = [p.strip() for p in unwrapped.split("\n\n") if p.strip()]
    assert len(paras) == 2
    assert "Mexico" in paras[0]
    assert paras[1].startswith("We apply")
    assert "Mexico We apply" not in unwrapped


def test_unwrap_pdf_single_newline_affiliation_and_abstract():
    from readgoblin.text.normalize import unwrap_pdf_text
    raw = (
        "Departamento de Física, Instituto de Ciencias y Tecnologías,\n"
        "Universidad Nacional Autónoma de México, Apartado Postal 500, 10000 Central, Mexico\n"
        "We apply a recently developed linear-response perturbation theory for the local quantum uncertainty "
        "(LQU) to the quantum Rabi model (QRM)."
    )
    unwrapped = unwrap_pdf_text(raw)
    paras = [p.strip() for p in unwrapped.split("\n\n") if p.strip()]
    assert len(paras) == 2
    assert "Mexico" in paras[0]
    assert paras[1].startswith("We apply")
    assert "Mexico We apply" not in unwrapped


def test_dehyphenate_removes_pdfium_ufffe_markers_and_restores_words():
    from readgoblin.text.normalize import dehyphenate_text
    raw = (
        "The parity the\ufffeorem guarantees that no such breakdown can oc\ufffecur, "
        "identifying spec\ufffetral degeneracy and odd-parity chan\ufffenels in the "
        "linear\uffferesponse and parity\ufffeeven regimes as il\ufffelustrates and "
        "charac\ufffeterizes the model."
    )
    healed = dehyphenate_text(raw)
    assert "\ufffe" not in healed
    assert "theorem" in healed
    assert "occur" in healed
    assert "spectral" in healed
    assert "channels" in healed
    assert "linear-response" in healed
    assert "parity-even" in healed
    assert "illustrates" in healed
    assert "characterizes" in healed


def test_interactive_text_edit_single_click_does_not_emit_phrase_clicked(qapp):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    edit = InteractiveTextEdit()
    edit.setPlainText("Hello world test sentence.")
    edit.set_chunks(["Hello world test sentence."])

    emitted = []
    edit.phrase_clicked.connect(lambda c, p, w: emitted.append((c, p, w)))

    ev = QMouseEvent(QMouseEvent.Type.MouseButtonRelease, QPointF(10, 10), QPointF(10, 10), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    edit.mouseReleaseEvent(ev)

    assert len(emitted) == 0


def test_interactive_text_edit_double_click_starts_speech_playback(qapp):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    edit = InteractiveTextEdit()
    edit.setPlainText("Hello world test sentence.")
    edit.set_chunks(["Hello world test sentence."])

    emitted = []
    edit.phrase_clicked.connect(lambda c, p, w: emitted.append((c, p, w)))

    ev = QMouseEvent(QMouseEvent.Type.MouseButtonDblClick, QPointF(10, 10), QPointF(10, 10), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    edit.mouseDoubleClickEvent(ev)

    assert len(emitted) == 1
    assert emitted[0][0] == 0


def test_interactive_text_edit_typing_while_readonly_emits_and_replays(qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    edit = InteractiveTextEdit()
    edit.setPlainText("Initial text.")
    edit.setReadOnly(True)

    attempted_events = []

    def on_edit_attempt(event):
        attempted_events.append(event)
        # Simulate auto-pause unlocking the editor
        edit.setReadOnly(False)

    edit.edit_attempted.connect(on_edit_attempt)

    # Move cursor to end
    cursor = edit.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    edit.setTextCursor(cursor)

    # Press a printable key '!'
    key_ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key_Exclam, Qt.NoModifier, "!")
    edit.keyPressEvent(key_ev)

    assert len(attempted_events) == 1
    assert not edit.isReadOnly()
    assert edit.toPlainText() == "Initial text.!"


def test_interactive_text_edit_typing_while_playing_emits_and_replays(qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    edit = InteractiveTextEdit()
    edit.setPlainText("Initial text.")
    edit.setReadOnly(False)
    edit.is_playing = True

    attempted_events = []

    def on_edit_attempt(event):
        attempted_events.append(event)

    edit.edit_attempted.connect(on_edit_attempt)

    # Move cursor to end
    cursor = edit.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    edit.setTextCursor(cursor)

    # Press a printable key '!'
    key_ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key_Exclam, Qt.NoModifier, "!")
    edit.keyPressEvent(key_ev)

    assert len(attempted_events) == 1
    assert edit.is_playing is False
    assert edit.toPlainText() == "Initial text.!"



def test_main_window_pause_editable_behavior(qapp):
    from readgoblin.app.state import AppState
    from readgoblin.ui.main_window import MainWindow

    win = MainWindow()
    coord = win.coord
    win.show()

    # Pasted text mode (_is_file_document = False)
    win._is_file_document = False
    win.preview.original_edit.setPlainText("Sample editable content")

    # In PLAYING: original_edit keeps isReadOnly False so cursor '|' is visible, with is_playing True
    coord.state.state = AppState.PLAYING
    win._refresh()
    assert win.preview.original_edit.isReadOnly() is False
    assert win.preview.original_edit.is_playing is True
    assert win.preview.original_edit.cursorWidth() >= 2

    # Pressing an editing key during PLAYING triggers auto-pause and applies the keystroke
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    key_ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key_A, Qt.NoModifier, "A")
    win.preview.original_edit.keyPressEvent(key_ev)

    # Coordinator paused and is_playing cleared
    assert coord.state.state == AppState.PAUSED
    assert win.preview.original_edit.isReadOnly() is False
    assert win.preview.original_edit.is_playing is False

    # In PAUSED: original_edit remains editable
    coord.state.state = AppState.PAUSED
    win._refresh()
    assert win.preview.original_edit.isReadOnly() is False
    assert win.preview.original_edit.is_playing is False

    # If it is a file document (PDF/EPUB), it must remain strictly read-only even in PAUSED
    win._is_file_document = True
    win._refresh()
    assert win.preview.original_edit.isReadOnly() is True

    win.close()


def test_main_window_edit_in_pause_preserves_position(qapp):
    from readgoblin.app.state import AppState
    from readgoblin.ui.main_window import MainWindow

    win = MainWindow()
    win._is_file_document = False
    para0 = "First paragraph here."
    para1 = "Second paragraph here."
    win.preview.original_edit.setPlainText(f"{para0}\n\n{para1}")
    win._process_pasted_text()

    # Move to paragraph 1 and pause
    win.coord.position = 1
    win.coord.state.state = AppState.PAUSED
    win._refresh()

    # Cursor is at the second paragraph
    cursor = win.preview.original_edit.textCursor()
    cursor.setPosition(len(para0) + 4)
    win.preview.original_edit.setTextCursor(cursor)

    # Edit text
    win.preview.original_edit.insertPlainText("MODIFIED ")
    win._process_pasted_text()

    # Position should still be paragraph 1
    assert win.coord.position == 1
    assert "MODIFIED" in win.coord.extracted.original_text

    win.close()


def test_pasted_text_splits_single_newlines_and_successive_pastes(qapp):
    from readgoblin.ui.main_window import MainWindow

    win = MainWindow()
    win._is_file_document = False

    # Case 1: Single newline separating complete sentences
    text_single_nl = (
        "El primer párrafo termina con punto y final.\n"
        "El segundo párrafo comienza con mayúscula inmediatamente después."
    )
    paras = win._split_pasted_paragraphs(text_single_nl)
    assert len(paras) == 2
    assert paras[0] == "El primer párrafo termina con punto y final."
    assert paras[1] == "El segundo párrafo comienza con mayúscula inmediatamente después."

    # Case 2: Pasted text in MainWindow preview and processed into coord.extracted
    win.preview.original_edit.setPlainText(text_single_nl)
    win._process_pasted_text()
    assert len(win.coord.extracted.paragraphs) == 2

    # Case 3: Hard-wrapped sentences inside a paragraph are preserved as one cohesive paragraph
    wrapped_para = (
        "Esta es la primera parte de una oración continua\n"
        "que concluye en este segundo renglón sin saltar a otro párrafo."
    )
    paras_wrapped = win._split_pasted_paragraphs(wrapped_para)
    assert len(paras_wrapped) == 1
    assert "oración continua que concluye" in paras_wrapped[0]

    # Case 4: Quoted dialogue, spanish inverted punctuation, and quotes before/after terminal period
    quoted_text = (
        'El presidente advirtió que Teherán debería hacer "algo inteligente" o "no durará".\n'
        '"Cuando eso suceda terminará muy pronto, o no durarán", afirmó el mandatario.\n'
        'Los líderes afirmaron que “deben decidir por un trato o no estarán”.\n'
        'De igual modo dijo a los periodistas desde el Despacho Oval que sopesan volar por los aires.'
    )
    paras_quoted = win._split_pasted_paragraphs(quoted_text)
    assert len(paras_quoted) == 4
    assert paras_quoted[1].startswith('"Cuando eso suceda')
    assert paras_quoted[2].startswith("Los líderes afirmaron")

    # Case 5: Embedded news headline link without trailing period followed by statement
    headline_and_quote = (
        'Trump presume que eliminó la supuesta "amenaza nuclear" de Irán en "una sola noche"\n'
        '"Esto va a terminar muy pronto", sentenció el mandatario.'
    )
    paras_headline = win._split_pasted_paragraphs(headline_and_quote)
    assert len(paras_headline) == 2
    assert paras_headline[0].startswith("Trump presume")
    assert paras_headline[1].startswith('"Esto va a terminar')

    # Case 6: Bible verses and poetry without double newlines
    bible_text = (
        "Cantar de los Cantares\n"
        "3:1 Por las noches busqué en mi lecho al que ama mi alma;\n"
        "Lo busqué, y no lo hallé.\n"
        "3:2 Y dije: Me levantaré ahora, y rodearé por la ciudad;\n"
        "Por las calles y por las plazas\n"
        "Buscaré al que ama mi alma;\n"
        "Lo busqué, y no lo hallé.\n"
        "3:3 Me hallaron los guardas que rondan la ciudad,\n"
        "Y les dije: ¿Habéis visto al que ama mi alma?\n"
        "3:4 Apenas hube pasado de ellos un poco,\n"
        "Hallé luego al que ama mi alma;\n"
        "Lo así, y no lo dejé,\n"
        "Hasta que lo metí en casa de mi madre,\n"
        "Y en la cámara de la que me dio a luz.\n \n"
        "3:5 Yo os conjuro, oh doncellas de Jerusalén,\n"
        "Por los corzos y por las ciervas del campo,\n"
        "Que no despertéis ni hagáis velar al amor,\n"
        "Hasta que quiera.\n"
        " _______________________\n \n"
        "Capítulo 5\n"
        " 5:1 Yo vine a mi huerto, oh hermana, esposa mía;\n"
        "He recogido mi mirra y mis aromas;\n"
        "He comido mi panal y mi miel,\n"
        "Mi vino y mi leche he bebido.\n"
        "Comed, amigos; bebed en abundancia, oh amados."
    )
    win.preview.original_edit.setPlainText(bible_text)
    win._process_pasted_text()
    assert len(win.coord.extracted.paragraphs) == 11
    # CRITICAL: coord.get_chunks() must mirror the extracted paragraphs, NOT collapse on \n\n
    assert len(win.coord.get_chunks()) == 11
    assert win.coord.get_chunks()[0] == "Cantar de los Cantares"
    # Case 7: Wikipedia paragraphs ending with citations / markdown links like [\[18\]](url)
    wiki_text = (
        "Origen e historia\n"
        "Los manzanos son originarios de Asia Central.[\\[18\\]](https://es.wikipedia.org/wiki/Manzana#cite_note-:32-18)\n"
        "Las manzanas blandas chinas se han cultivado durante más de dos mil años.[\\[18\\]](https://es.wikipedia.org/wiki/Manzana#cite_note-:32-18)\n"
        "Entre los rasgos seleccionados por los cultivadores humanos se encuentran el tamaño y la acidez."
    )
    paras_wiki = win._split_pasted_paragraphs(wiki_text)
    assert len(paras_wiki) == 4
    assert paras_wiki[0] == "Origen e historia"
    assert paras_wiki[1].startswith("Los manzanos son originarios")
    assert paras_wiki[2].startswith("Las manzanas blandas")
    assert paras_wiki[3].startswith("Entre los rasgos")

    win.close()


def test_interactive_text_edit_strips_html_background_on_paste(qapp):
    from PySide6.QtCore import QMimeData
    from readgoblin.ui.preview import InteractiveTextEdit

    edit = InteractiveTextEdit()
    edit.setReadOnly(False)

    # Simulate clipboard data containing rich HTML with explicit white background and dark text
    mime = QMimeData()
    mime.setHtml('<div style="background-color: #ffffff; color: #1f2328;"># ReadGoblin<br><br>First paragraph.<br><br>Second paragraph.</div>')
    mime.setText("# ReadGoblin\n\nFirst paragraph.\n\nSecond paragraph.")

    edit.insertFromMimeData(mime)

    # 1. Background color of inserted text must NOT be white (#ffffff)
    cursor = edit.textCursor()
    cursor.setPosition(2)
    fmt = cursor.charFormat()
    assert fmt.background().color().name() != "#ffffff"

    # 2. Text content must preserve plain text structure with newlines
    plain = edit.toPlainText()
    assert "# ReadGoblin" in plain
    assert "First paragraph." in plain
    assert "\n\n" in plain or "\n" in plain


def test_sentence_by_sentence_illumination_and_next_jump(qapp):
    """
    Verify that in a paragraph with multiple sentences (puntos y seguido),
    each sentence is illuminated individually, and NEXT/PREV jumps between them.
    """
    from readgoblin.ui.main_window import MainWindow

    win = MainWindow()
    para = (
        "Los manzanos son originarios de Asia Central. "
        "Una tradición dice que la manzana proviene de Almaty. "
        "La especie progenitora es Malus sieversii."
    )
    win.preview.set_original_text(para)
    win.preview.original_edit.setPlainText(para)
    win._process_pasted_text()

    # Step 1: Initial NEXT click illuminates sentence 0
    win._jump_sentence(1)
    sels = win.preview.original_edit.extraSelections()
    assert len(sels) == 1
    assert sels[0].cursor.selectedText() == "Los manzanos son originarios de Asia Central."

    # Step 2: Second NEXT click illuminates sentence 1
    win._jump_sentence(1)
    sels = win.preview.original_edit.extraSelections()
    assert len(sels) == 1
    assert sels[0].cursor.selectedText() == "Una tradición dice que la manzana proviene de Almaty."

    # Step 3: Third NEXT click illuminates sentence 2
    win._jump_sentence(1)
    sels = win.preview.original_edit.extraSelections()
    assert len(sels) == 1
    assert sels[0].cursor.selectedText() == "La especie progenitora es Malus sieversii."

    # Step 4: PREV click jumps back to sentence 1
    win._jump_sentence(-1)
    sels = win.preview.original_edit.extraSelections()
    assert len(sels) == 1
    assert sels[0].cursor.selectedText() == "Una tradición dice que la manzana proviene de Almaty."

    win.close()


