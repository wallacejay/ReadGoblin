"""
Interactive text preview, PDF renderer, and word-level karaoke highlight widget.

Provides tabbed viewing for Original text, Translated text, and embedded PDF view,
along with real-time word-by-word karaoke synchronization and click-to-seek support.
"""

from __future__ import annotations

import pathlib
import re

from PySide6.QtCore import QEvent, QMimeData, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QTabWidget,
    QTextEdit,
    QWidget,
)

from readgoblin.app.fonts import font_family
from readgoblin.document.base import DocumentFormat
from readgoblin.document.rich_view import get_document_html
from readgoblin.ui.styling import set_prop
from readgoblin.ui.theme import (
    PARAGRAPH_HIGHLIGHT_DARK,
    PARAGRAPH_HIGHLIGHT_LIGHT,
)

try:
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtPdfWidgets import QPdfView

    HAS_QT_PDF = True
except ImportError:
    HAS_QT_PDF = False


class InteractiveTextEdit(QTextEdit):
    """
    Read-only text editor with mouse interaction for paragraph and word seeking.

    Purpose:
        Captures single mouse clicks and double-clicks to resolve the exact paragraph,
        sentence, and word under the mouse pointer, emitting signals to seek playback
        while keeping native blue selection boxes hidden during reading.

    Signals:
        chunk_double_clicked: Emitted with chunk index when double-clicked.
        phrase_clicked: Emitted with (chunk_idx, phrase_idx, word_idx) on click.
    """

    chunk_double_clicked = Signal(int)
    phrase_clicked = Signal(int, int, int)
    user_scrolled = Signal()
    edit_attempted = Signal(object)
    files_dropped = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Initialize the interactive editor.

        Args:
            parent: Optional parent widget.
        """
        super().__init__(parent)
        self.setReadOnly(True)
        self.setCursorWidth(2)
        self.is_playing: bool = False
        self.file_drop_enabled: bool = False
        self._chunks: list[str] = []
        self._offsets: list[tuple[int, int]] = []
        self._press_pos = None
        self._playback_selections: list[QTextEdit.ExtraSelection] = []
        self._search_selections: list[QTextEdit.ExtraSelection] = []
        self._word_flash_selection: list[QTextEdit.ExtraSelection] = []
        self._word_flash_timer: QTimer = QTimer(self)
        self._word_flash_timer.setSingleShot(True)
        self._word_flash_timer.timeout.connect(self._clear_word_flash)

        self.verticalScrollBar().sliderMoved.connect(lambda val: self.user_scrolled.emit())
        self.verticalScrollBar().actionTriggered.connect(lambda action: self.user_scrolled.emit())

    def wheelEvent(self, event) -> None:
        """Capture user wheel scroll to notify preview of manual scrolling."""
        self.user_scrolled.emit()
        super().wheelEvent(event)

    def keyPressEvent(self, event) -> None:
        """Capture scroll navigation keys or editing attempts while read-only or playing."""
        if event.key() in (Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End):
            self.user_scrolled.emit()
            super().keyPressEvent(event)
            return

        is_locked_or_playing = self.isReadOnly() or getattr(self, "is_playing", False)
        if is_locked_or_playing:
            is_edit_key = False
            text = event.text()
            key = event.key()
            mods = event.modifiers()

            if mods & (Qt.ControlModifier | Qt.MetaModifier):
                if key in (Qt.Key_V, Qt.Key_X, Qt.Key_Z, Qt.Key_Y):
                    is_edit_key = True
            elif not (mods & Qt.AltModifier):
                if key in (Qt.Key_Backspace, Qt.Key_Delete, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab) or text and text.isprintable():
                    is_edit_key = True

            if is_edit_key:
                self.edit_attempted.emit(event)
                self.is_playing = False
                if not self.isReadOnly():
                    super().keyPressEvent(event)
                return

        super().keyPressEvent(event)

    def insertFromMimeData(self, source: QMimeData) -> None:
        """
        Insert pasted clipboard data strictly as clean plain text.

        Purpose:
            Prevents foreign inline HTML styling (such as blinding white backgrounds,
            custom fonts, or collapsed whitespace from web pages) from polluting the
            reader view, ensuring pasted text always adopts the active theme and paragraph structure.
        """
        if source is not None and source.hasText():
            self.insertPlainText(source.text())
        elif source is not None:
            super().insertFromMimeData(source)

    def dragEnterEvent(self, event) -> None:
        """Accept drag event if files are dragged and file drops are enabled."""
        if getattr(self, "file_drop_enabled", False) and event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        """Accept drag move event for file drops."""
        if getattr(self, "file_drop_enabled", False) and event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:
        """Capture dropped files or delegate standard text drops to parent."""
        if getattr(self, "file_drop_enabled", False) and event.mimeData().hasUrls():
            event.acceptProposedAction()
            urls = event.mimeData().urls()
            paths = [p for u in urls if (p := u.toLocalFile())]
            if paths:
                self.files_dropped.emit(paths)
        else:
            super().dropEvent(event)

    def mousePressEvent(self, event) -> None:
        """
        Record initial mouse press position to differentiate clicks from selection drags.

        Args:
            event: QMouseEvent from Qt.
        """
        if event.button() == Qt.LeftButton:
            self._press_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def set_chunks(self, chunks: list[str]) -> None:
        """
        Index character offsets of paragraph chunks within the editor's text buffer.

        Purpose:
            Precomputes start/end character offsets for rapid lookups during mouse events.
            Handles whitespace normalization and newlines that may differ between plain
            text chunks and rendered HTML documents.

        Usage:
            edit.set_chunks(["First chunk", "Second chunk"])

        Args:
            chunks: List of document paragraph strings.
        """
        import re

        self._chunks = chunks
        self._offsets = []
        text = self.toPlainText()
        pos = 0
        for c in chunks:
            clean_c = c.strip()
            if not clean_c:
                self._offsets.append((pos, pos))
                continue

            # 1. Exact match from current pos
            idx = text.find(c, pos)
            if idx != -1:
                self._offsets.append((idx, idx + len(c)))
                pos = idx + len(c)
                continue

            # 2. Trimmed match from current pos
            idx = text.find(clean_c, pos)
            if idx != -1:
                self._offsets.append((idx, idx + len(clean_c)))
                pos = idx + len(clean_c)
                continue

            # 3. Word-based regex match (handles newlines converted to spaces, collapsed spaces, etc.)
            words = clean_c.split()
            matched = False
            if words:
                first_words = words[:min(6, len(words))]
                pat = r"\s+".join(re.escape(w) for w in first_words)
                m = re.search(pat, text[pos:])
                if not m and pos > 0:
                    m = re.search(pat, text)
                    pos = 0
                if m:
                    start = pos + m.start()
                    last_words = words[-min(4, len(words)):]
                    last_pat = r"\s+".join(re.escape(w) for w in last_words)
                    m_end = re.search(last_pat, text[start:])
                    if m_end:
                        end = start + m_end.end()
                    else:
                        end = start + len(clean_c)
                    self._offsets.append((start, end))
                    pos = end
                    matched = True

            if not matched:
                self._offsets.append((pos, pos + len(c)))
                pos = pos + len(c)

    def _resolve_chunk_and_phrase(self, pos: int) -> tuple[int, int]:
        """
        Map a document character position to (chunk_index, phrase_index).

        Args:
            pos: Character index in document.

        Returns:
            Tuple of (chunk_index, phrase_index).
        """
        c, p, _ = self._resolve_chunk_phrase_and_word(pos)
        return c, p

    def _resolve_chunk_phrase_and_word(self, pos: int) -> tuple[int, int, int]:
        """
        Resolve character offset to (chunk_index, phrase_index, word_index).

        Purpose:
            Translates a click location into exact hierarchical indices for navigation.

        Args:
            pos: Character offset in the editor's plain text.

        Returns:
            Tuple of (chunk_idx, phrase_idx, word_idx).
        """
        if not self._offsets:
            return -1, 0, 0
        chunk_idx = -1
        for i, (start, end) in enumerate(self._offsets):
            if start <= pos <= end:
                chunk_idx = i
                break
        if chunk_idx == -1:
            chunk_idx = min(range(len(self._offsets)), key=lambda i: abs(self._offsets[i][0] - pos))

        if chunk_idx < 0 or chunk_idx >= len(self._chunks):
            return -1, 0, 0

        chunk_text = self._chunks[chunk_idx]
        start_offset = self._offsets[chunk_idx][0]
        rel_pos = max(0, min(len(chunk_text), pos - start_offset))

        import re

        from readgoblin.text.normalize import split_sentences

        sentences = split_sentences(chunk_text)
        if not sentences:
            return chunk_idx, 0, 0

        cur_pos = 0
        phrase_idx = 0
        target_sentence = sentences[0]
        s_start_pos = 0

        for idx, s in enumerate(sentences):
            words = s.split()
            if not words:
                continue
            pat = r"\s+".join(re.escape(w) for w in words)
            m = re.search(pat, chunk_text[cur_pos:])
            if m:
                s_start = cur_pos + m.start()
                s_end = cur_pos + m.end()
                cur_pos = s_end
                if rel_pos <= s_end:
                    phrase_idx = idx
                    target_sentence = s
                    s_start_pos = s_start
                    break
                phrase_idx = idx
                target_sentence = s
                s_start_pos = s_start
            else:
                s_end = cur_pos + len(s)
                if rel_pos <= s_end:
                    phrase_idx = idx
                    target_sentence = s
                    s_start_pos = cur_pos
                    break
                cur_pos = s_end + 1
                phrase_idx = idx
                target_sentence = s
                s_start_pos = cur_pos

        rel_word_pos = max(0, rel_pos - s_start_pos)
        words = list(re.finditer(r"\S+", target_sentence))
        word_idx = 0
        if words:
            for w_i, m in enumerate(words):
                if rel_word_pos <= m.end():
                    word_idx = w_i
                    break
            else:
                word_idx = len(words) - 1

        return chunk_idx, phrase_idx, word_idx

    def mouseReleaseEvent(self, event) -> None:
        """
        Handle mouse button release: standard cursor positioning for text editing and selection.
        Avoids firing duplicate seek signals on normal clicks or during double-click sequences.
        """
        super().mouseReleaseEvent(event)

    def flash_word_at_position(self, pos: int, duration_ms: int = 2000) -> None:
        """
        Highlight the word at character position `pos` temporarily with the drag-selection style.

        Purpose:
            Provides immediate tactile visual feedback upon double clicking a word,
            using the exact native highlight and highlightedText colors of the active theme.
        """
        doc = self.document()
        if pos < 0 or pos > doc.characterCount():
            return
        cursor = QTextCursor(doc)
        cursor.setPosition(pos)
        cursor.select(QTextCursor.SelectionType.WordUnderCursor)
        if not cursor.hasSelection():
            return

        sel = QTextEdit.ExtraSelection()
        sel.cursor = cursor
        sel.format.setBackground(self.palette().highlight().color())
        sel.format.setForeground(self.palette().highlightedText().color())
        self._word_flash_selection = [sel]
        self._update_all_extra_selections()
        self._word_flash_timer.stop()
        self._word_flash_timer.start(duration_ms)

    def _clear_word_flash(self) -> None:
        """Remove temporary word flash highlight."""
        self._word_flash_selection = []
        self._update_all_extra_selections()

    def _update_all_extra_selections(self) -> None:
        """Combine playback, search, and word flash extra selections in proper z-order."""
        playback_sels = getattr(self, "_playback_selections", [])
        search_sels = getattr(self, "_search_selections", [])
        word_flash = getattr(self, "_word_flash_selection", [])
        self.setExtraSelections(playback_sels + search_sels + word_flash)

    def mouseDoubleClickEvent(self, event) -> None:
        """
        Handle mouse double-click: seek to the clicked word/paragraph and start speech playback.
        Temporarily highlights the selected word with the native drag-selection color for visual confirmation.
        """
        if event.button() == Qt.LeftButton:
            pt = event.position().toPoint()
            cursor = self.cursorForPosition(pt)
            pos = cursor.position()

            self.flash_word_at_position(pos, duration_ms=2000)

            chunk_idx, phrase_idx, word_idx = self._resolve_chunk_phrase_and_word(pos)
            if chunk_idx != -1:
                self.phrase_clicked.emit(chunk_idx, phrase_idx, word_idx)

            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class PreviewWidget(InteractiveTextEdit):
    """Alias for backwards compatibility with earlier preview widget references."""


class DocumentPreviewWidget(QTabWidget):
    """
    Main tabbed document preview widget.

    Purpose:
        Provides tabs for Original Text, Translated Text, and PDF View (when QtPdf is available).
        Renders fluid word-by-word karaoke text highlighting synchronized with TTS audio,
        and provides zoom controls.

    Signals:
        chunk_double_clicked: Emitted when double clicking a paragraph.
        phrase_clicked: Emitted when single clicking a word.
    """

    chunk_double_clicked = Signal(int)
    phrase_clicked = Signal(int, int, int)
    word_highlighted = Signal(int, int)
    font_size_changed = Signal(int)
    edit_attempted = Signal(object)
    files_dropped = Signal(list)
    user_interacted = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Initialize tabs, zoom controls, and karaoke timer.

        Args:
            parent: Optional parent QWidget.
        """
        super().__init__(parent)
        self._font_size = 13
        self._is_dark = False
        self._karaoke_windows: list[tuple[int, int]] = []
        self._current_sentence_range: tuple[int, int] | None = None
        self._current_start_word_idx: int = 0
        self._current_total_words: int = 1
        self._active_edit: InteractiveTextEdit | None = None
        self.playback_source: QWidget | None = None
        self.karaoke_mode: str = "paragraph"  # "paragraph" (highlight whole paragraph) or "word" (word-by-word)
        self._show_plain_text: bool = False
        self._current_doc_format: DocumentFormat | None = None
        self._current_path: pathlib.Path | None = None
        self._last_rich_pos: int = 0

        self._user_scrolling_active: bool = False
        self._user_scroll_grace_timer = QTimer(self)
        self._user_scroll_grace_timer.setSingleShot(True)
        self._user_scroll_grace_timer.setInterval(10000)
        self._user_scroll_grace_timer.timeout.connect(self._on_user_scroll_grace_timeout)

        self.original_edit = InteractiveTextEdit()
        self.original_edit.file_drop_enabled = True
        self.original_edit.files_dropped.connect(self.files_dropped.emit)
        self.original_edit.chunk_double_clicked.connect(self.chunk_double_clicked.emit)
        self.original_edit.phrase_clicked.connect(self._on_phrase_clicked_internal)
        self.original_edit.user_scrolled.connect(self._on_user_scrolled)
        self.original_edit.user_scrolled.connect(self.user_interacted.emit)
        self.original_edit.cursorPositionChanged.connect(self.user_interacted.emit)
        self.original_edit.edit_attempted.connect(self.edit_attempted.emit)
        self.original_edit.setPlaceholderText("Open or drag & drop a document to start, or paste your raw text here...")
        self.original_edit.setReadOnly(False)

        self.translated_edit = InteractiveTextEdit()
        self.translated_edit.chunk_double_clicked.connect(self.chunk_double_clicked.emit)
        self.translated_edit.phrase_clicked.connect(self._on_phrase_clicked_internal)
        self.translated_edit.user_scrolled.connect(self._on_user_scrolled)
        self.translated_edit.user_scrolled.connect(self.user_interacted.emit)
        self.translated_edit.cursorPositionChanged.connect(self.user_interacted.emit)
        self.translated_edit.setPlaceholderText("Translated text will appear here...")

        self.rich_view = InteractiveTextEdit(self)
        self.rich_view.file_drop_enabled = True
        self.rich_view.files_dropped.connect(self.files_dropped.emit)
        self.rich_view.chunk_double_clicked.connect(self.chunk_double_clicked.emit)
        self.rich_view.phrase_clicked.connect(self._on_phrase_clicked_internal)
        self.rich_view.user_scrolled.connect(self._on_user_scrolled)
        self.rich_view.user_scrolled.connect(self.user_interacted.emit)
        self.rich_view.cursorPositionChanged.connect(self.user_interacted.emit)
        self.rich_view.setPlaceholderText("Original format preview...")
        self.rich_view.hide()

        self.plain_reading_edit = InteractiveTextEdit(self)
        self.plain_reading_edit.setReadOnly(True)
        self.plain_reading_edit.chunk_double_clicked.connect(self.chunk_double_clicked.emit)
        self.plain_reading_edit.phrase_clicked.connect(self._on_phrase_clicked_internal)
        self.plain_reading_edit.user_scrolled.connect(self._on_user_scrolled)
        self.plain_reading_edit.user_scrolled.connect(self.user_interacted.emit)
        self.plain_reading_edit.cursorPositionChanged.connect(self.user_interacted.emit)
        self.plain_reading_edit.setPlaceholderText("Reading text will appear here...")
        self.plain_reading_edit.hide()

        self.pdf_view: QPdfView | None = None
        self.pdf_document: QPdfDocument | None = None
        if HAS_QT_PDF:
            self.pdf_document = QPdfDocument(self)
            self.pdf_view = QPdfView(self)
            self.pdf_view.setDocument(self.pdf_document)
            self.pdf_view.setPageMode(QPdfView.PageMode.MultiPage)
            self.pdf_view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
            self.pdf_view.hide()
            self.pdf_view.setAcceptDrops(True)
            if self.pdf_view.viewport() is not None:
                self.pdf_view.viewport().setAcceptDrops(True)
                self.pdf_view.viewport().installEventFilter(self)
            self.pdf_view.installEventFilter(self)

        if self.tabBar() is not None:
            self.tabBar().setAcceptDrops(True)
            self.tabBar().installEventFilter(self)

        self._last_chunk_text = ""
        self._last_phrase_text = None
        self._last_speed = 1.0
        self._last_duration_sec = 0.0

        self.currentChanged.connect(self._on_tab_changed)

        self._setup_text_tabs()
        self._setup_corner_controls()
        self._apply_font()

        from readgoblin.ui.search_bar import SearchBarWidget
        self.search_bar = SearchBarWidget(self)
        self.search_bar.hide()

    def _on_tab_changed(self, index: int) -> None:
        """
        Handle tab change. If karaoke highlighting is active, transfer the highlight
        smoothly to the newly selected tab.
        """
        was_active = (
            self._active_edit is not None and bool(self._last_chunk_text)
        )
        if was_active and self._last_chunk_text:
            current_w = self.currentWidget()
            is_trans_playback = (self.playback_source == self.translated_edit)
            is_trans_tab = (current_w == self.translated_edit)

            if is_trans_playback == is_trans_tab:
                current_word = self.get_current_word_index()
                for ed in (self.original_edit, self.translated_edit, getattr(self, "rich_view", None), getattr(self, "plain_reading_edit", None)):
                    if ed is not None:
                        ed._playback_selections = []
                        if hasattr(ed, "_update_all_extra_selections"):
                            ed._update_all_extra_selections()
                        else:
                            search_sels = getattr(ed, "_search_selections", [])
                            ed.setExtraSelections(search_sels)

                self.highlight_chunk(
                    chunk_text=self._last_chunk_text,
                    phrase_text=self._last_phrase_text,
                    start_word_idx=current_word,
                    speed=self._last_speed,
                )

        if hasattr(self, "search_bar") and self.search_bar is not None and self.search_bar.isVisible():
            if self.pdf_view is not None and self.currentWidget() == self.pdf_view:
                self.search_bar.open_search(pdf_view=self.pdf_view)
            else:
                self.search_bar.open_search(editor=self.get_active_editor())

    def _on_phrase_clicked_internal(self, chunk_idx: int, phrase_idx: int, word_idx: int) -> None:
        """Handle phrase click, reset any scroll grace pause, and forward signal."""
        self.reset_scroll_grace()
        self.phrase_clicked.emit(chunk_idx, phrase_idx, word_idx)

    def _on_user_scrolled(self) -> None:
        """
        Handle user manual scroll (wheel, scrollbar thumb, or page keys).
        Suspends auto-scrolling for 10 seconds so the user can freely explore or click ahead/behind.
        """
        self._user_scrolling_active = True
        self._user_scroll_grace_timer.start(10000)

    def _on_user_scroll_grace_timeout(self) -> None:
        """
        After 10 seconds of no user scrolling, smoothly resume auto-scrolling to active speech.
        """
        self._user_scrolling_active = False
        if self._active_edit is not None and getattr(self, "_current_sentence_range", None):
            start_pos, _ = self._current_sentence_range
            scroll_cursor = QTextCursor(self._active_edit.document())
            scroll_cursor.setPosition(start_pos)
            self._active_edit.setTextCursor(scroll_cursor)
            self._active_edit.ensureCursorVisible()

    def reset_scroll_grace(self) -> None:
        """
        Cancel user scroll pause immediately, re-enabling auto-scrolling.
        """
        self._user_scrolling_active = False
        self._user_scroll_grace_timer.stop()

    def _setup_text_tabs(self) -> None:
        """Reset tabs to the default text tab structure."""
        self.clear_visual()
        self.clear()

    def _setup_corner_controls(self) -> None:
        """Instantiate empty container for action buttons in the tab bar corner."""
        self._corner_container = QWidget(self)
        self._corner_layout = QHBoxLayout(self._corner_container)
        self._corner_layout.setContentsMargins(0, 0, 6, 0)
        self._corner_layout.setSpacing(6)
        self.setCornerWidget(self._corner_container)

    def set_corner_action_widget(self, widget: QWidget) -> None:
        """
        Embed custom action buttons (e.g. Translate, Export) into the tab bar corner.

        Args:
            widget: QWidget containing the action buttons.
        """
        while self._corner_layout.count():
            item = self._corner_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._corner_layout.addWidget(widget)

    def get_active_editor(self) -> InteractiveTextEdit:
        """Return the currently visible text editor tab."""
        if self.currentWidget() == self.translated_edit:
            return self.translated_edit
        elif hasattr(self, "rich_view") and self.rich_view is not None and self.currentWidget() == self.rich_view:
            return self.rich_view
        elif hasattr(self, "plain_reading_edit") and self.plain_reading_edit is not None and self.currentWidget() == self.plain_reading_edit:
            return self.plain_reading_edit
        return self.original_edit

    def show_search(self) -> None:
        """Show and focus the search bar on the active tab."""
        self._reposition_search_bar()
        if self.pdf_view is not None and self.currentWidget() == self.pdf_view:
            self.search_bar.open_search(pdf_view=self.pdf_view)
        else:
            self.search_bar.open_search(editor=self.get_active_editor())

    def resizeEvent(self, event) -> None:
        """Reposition the floating search bar on preview resize."""
        super().resizeEvent(event)
        self._reposition_search_bar()

    def _reposition_search_bar(self) -> None:
        """Align the search bar to the top-right corner of the preview widget."""
        if hasattr(self, "search_bar") and self.search_bar is not None:
            sb_w = self.search_bar.sizeHint().width() or 340
            sb_h = self.search_bar.height() or 38
            margin_right = 24
            tab_bar_h = self.tabBar().height() if hasattr(self, "tabBar") and self.tabBar() else 34
            margin_top = max(38, tab_bar_h + 6)
            x = max(10, self.width() - sb_w - margin_right)
            y = margin_top
            self.search_bar.setGeometry(x, y, sb_w, sb_h)
            self.search_bar.raise_()

    def eventFilter(self, watched, event) -> bool:
        """Forward document drag-and-drop events from child viewers or tab bar."""
        if event.type() in (QEvent.Type.Wheel, QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress):
            self.user_interacted.emit()

        if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            is_pdf = self.pdf_view is not None and (
                watched == self.pdf_view
                or (self.pdf_view.viewport() is not None and watched == self.pdf_view.viewport())
            )
            is_tabbar = self.tabBar() is not None and watched == self.tabBar()
            if (is_pdf or is_tabbar) and event.mimeData().hasUrls():
                event.acceptProposedAction()
                return True
        elif event.type() == QEvent.Type.Drop:
            is_pdf = self.pdf_view is not None and (
                watched == self.pdf_view
                or (self.pdf_view.viewport() is not None and watched == self.pdf_view.viewport())
            )
            is_tabbar = self.tabBar() is not None and watched == self.tabBar()
            if (is_pdf or is_tabbar) and event.mimeData().hasUrls():
                event.acceptProposedAction()
                urls = event.mimeData().urls()
                paths = [p for u in urls if (p := u.toLocalFile())]
                if paths:
                    self.files_dropped.emit(paths)
                return True
        return super().eventFilter(watched, event)

    def _apply_font(self) -> None:
        """Apply current font size to editors and update label if present."""
        font = QFont(font_family("reading"), self._font_size)
        self.original_edit.setFont(font)
        self.translated_edit.setFont(font)
        self.rich_view.setFont(font)
        if hasattr(self, "plain_reading_edit") and self.plain_reading_edit is not None:
            self.plain_reading_edit.setFont(font)
        if hasattr(self, "lbl_font_size") and self.lbl_font_size is not None:
            self.lbl_font_size.setText(f"{self._font_size} pt")

    def get_font_size(self) -> int:
        """Get the current preview font point size."""
        return self._font_size

    def set_font_size(self, size: int) -> None:
        """Set preview font point size within allowed bounds (8 to 28 pt)."""
        clamped = max(8, min(28, int(size)))
        if clamped != self._font_size:
            self._font_size = clamped
            self._apply_font()
            self.font_size_changed.emit(self._font_size)

    def zoom_in(self) -> None:
        """Increase font size or zoom factor by one increment."""
        if self.pdf_view is not None and self.currentWidget() == self.pdf_view:
            if hasattr(self.pdf_view, "setZoomMode") and HAS_QT_PDF and QPdfView is not None:
                self.pdf_view.setZoomMode(QPdfView.ZoomMode.Custom)
            self.pdf_view.setZoomFactor(self.pdf_view.zoomFactor() * 1.15)
            return
        if self._font_size < 28:
            self._font_size += 1
            self._apply_font()
            self.font_size_changed.emit(self._font_size)

    def zoom_out(self) -> None:
        """Decrease font size or zoom factor by one increment."""
        if self.pdf_view is not None and self.currentWidget() == self.pdf_view:
            if hasattr(self.pdf_view, "setZoomMode") and HAS_QT_PDF and QPdfView is not None:
                self.pdf_view.setZoomMode(QPdfView.ZoomMode.Custom)
            self.pdf_view.setZoomFactor(max(0.2, self.pdf_view.zoomFactor() / 1.15))
            return
        if self._font_size > 8:
            self._font_size -= 1
            self._apply_font()
            self.font_size_changed.emit(self._font_size)

    def set_plain_text_tab_visible(self, visible: bool) -> None:
        """
        Toggle visibility of the plain text ('Texto Plano (Lectura)') tab.

        Purpose:
            Hides the internal plain text tab by default for rich documents,
            or restores it when enabled by the user in the 'Ver' menu.

        Args:
            visible: True to show the plain text tab, False to hide it.
        """
        self._show_plain_text = visible
        has_rich = (
            hasattr(self, "rich_view")
            and self.rich_view is not None
            and self.indexOf(self.rich_view) != -1
        )
        has_pdf_pages = (
            self.pdf_view is not None
            and self.indexOf(self.pdf_view) != -1
        )

        if has_rich or has_pdf_pages:
            # Rich document mode: original_edit acts as the plain text tab
            if visible:
                if self.indexOf(self.original_edit) == -1:
                    trans_idx = self.indexOf(self.translated_edit)
                    if trans_idx != -1:
                        self.insertTab(trans_idx, self.original_edit, "Plain Text (Reading)")
                    else:
                        self.addTab(self.original_edit, "Plain Text (Reading)")
                else:
                    self.setTabText(self.indexOf(self.original_edit), "Plain Text (Reading)")
            else:
                orig_idx = self.indexOf(self.original_edit)
                if orig_idx != -1:
                    if self.currentWidget() == self.original_edit:
                        if has_rich:
                            self.setCurrentWidget(self.rich_view)
                        elif has_pdf_pages:
                            self.setCurrentWidget(self.pdf_view)
                    self.removeTab(orig_idx)
        else:
            # Plain text / Pasted text mode: original_edit stays at tab 0 as 'Original' (editable)
            if self.indexOf(self.original_edit) == -1:
                self.insertTab(0, self.original_edit, "Original")
            else:
                self.setTabText(self.indexOf(self.original_edit), "Original")

            if visible:
                if self.indexOf(self.plain_reading_edit) == -1:
                    trans_idx = self.indexOf(self.translated_edit)
                    if trans_idx != -1:
                        self.insertTab(trans_idx, self.plain_reading_edit, "Plain Text (Reading)")
                    else:
                        self.addTab(self.plain_reading_edit, "Plain Text (Reading)")
                    if not self.plain_reading_edit.toPlainText().strip() and self.original_edit.toPlainText().strip():
                        from readgoblin.text.normalize import normalize_text
                        cleaned, _ = normalize_text(self.original_edit.toPlainText().strip())
                        self.plain_reading_edit.setPlainText(cleaned)
                else:
                    self.setTabText(self.indexOf(self.plain_reading_edit), "Plain Text (Reading)")
            else:
                read_idx = self.indexOf(self.plain_reading_edit)
                if read_idx != -1:
                    if self.currentWidget() == self.plain_reading_edit:
                        self.setCurrentWidget(self.original_edit)
                    self.removeTab(read_idx)

    def is_plain_text_tab_visible(self) -> bool:
        """Return True if the plain text tab is configured to be visible."""
        return self._show_plain_text

    def load_document_visual(
        self,
        path: str | pathlib.Path,
        doc_format: DocumentFormat | None = None,
        extracted=None,
    ) -> bool:
        """
        Load visual representation (PDF layout or rich styled HTML) in the preview widget.

        Purpose:
            For PDFs (Option A):
              - Tab 0: 'Reading / Karaoke' (structured HTML with headings & real-time karaoke).
              - Tab 1: 'Printed PDF / Pages' (native QPdfView vector rendering).
            For rich documents (.md, .docx, .odt, .html, .epub, .rtf):
              - Tab 0: 'Original Format' / 'Original View'.
            The raw 'Plain Text (Reading)' tab is hidden by default and accessible via Menu 'View'.

        Args:
            path: Path to the target file.
            doc_format: DocumentFormat enum of the target.
            extracted: Optional pre-extracted document structure.

        Returns:
            True if visual tab was loaded and shown, False otherwise.
        """
        self.clear_visual()
        p = pathlib.Path(path)
        if not p.exists():
            return False

        ext = p.suffix.lower()
        if doc_format is None:
            mapping = {
                ".md": DocumentFormat.MD,
                ".html": DocumentFormat.HTML,
                ".htm": DocumentFormat.HTML,
                ".rtf": DocumentFormat.RTF,
                ".docx": DocumentFormat.DOCX,
                ".odt": DocumentFormat.ODT,
                ".epub": DocumentFormat.EPUB,
                ".pdf": DocumentFormat.PDF,
            }
            doc_format = mapping.get(ext)

        self._current_path = p
        self._current_doc_format = doc_format

        # 1. PDF format (Option A):
        # Tab 0: Reading (interactive structured HTML)
        # Tab 1: Printed PDF / Pages (vector layout via QPdfView)
        if ext == ".pdf" or doc_format == DocumentFormat.PDF:
            html_content = get_document_html(p, DocumentFormat.PDF, extracted=extracted)
            if html_content and html_content.strip():
                self.rich_view.setHtml(html_content)
                if self.indexOf(self.rich_view) == -1:
                    self.insertTab(0, self.rich_view, "Reading")
                else:
                    self.setTabText(self.indexOf(self.rich_view), "Reading")
                self.rich_view.show()

                if HAS_QT_PDF and self.pdf_view is not None and self.pdf_document is not None:
                    self.pdf_document.load(str(p))
                    if self.indexOf(self.pdf_view) == -1:
                        self.insertTab(1, self.pdf_view, "Printed PDF / Pages")
                    else:
                        self.setTabText(self.indexOf(self.pdf_view), "Printed PDF / Pages")
                    self.pdf_view.show()

                if self._show_plain_text:
                    if self.indexOf(self.original_edit) == -1:
                        trans_idx = self.indexOf(self.translated_edit)
                        if trans_idx != -1:
                            self.insertTab(trans_idx, self.original_edit, "Plain Text (Reading)")
                        else:
                            self.addTab(self.original_edit, "Plain Text (Reading)")
                    else:
                        self.setTabText(self.indexOf(self.original_edit), "Plain Text (Reading)")
                else:
                    if self.indexOf(self.original_edit) != -1:
                        self.removeTab(self.indexOf(self.original_edit))

                self.setCurrentWidget(self.rich_view)
                return True

            if HAS_QT_PDF and self.pdf_view is not None and self.pdf_document is not None:
                self.pdf_document.load(str(p))
                if self.indexOf(self.pdf_view) == -1:
                    self.insertTab(0, self.pdf_view, "Printed PDF / Pages")
                else:
                    self.setTabText(self.indexOf(self.pdf_view), "Printed PDF / Pages")
                self.pdf_view.show()
                if self._show_plain_text:
                    if self.indexOf(self.original_edit) == -1:
                        self.addTab(self.original_edit, "Plain Text (Reading)")
                else:
                    if self.indexOf(self.original_edit) != -1:
                        self.removeTab(self.indexOf(self.original_edit))
                self.setCurrentWidget(self.pdf_view)
                return True
            return False

        # 2. Rich text formats (.md, .html, .htm, .rtf, .docx, .odt, .epub)
        if doc_format is not None and doc_format != DocumentFormat.TXT:
            html_content = get_document_html(p, doc_format)
            if html_content and html_content.strip():
                self.rich_view.setHtml(html_content)
                tab_name = "Original Format" if ext in (".md", ".rtf") else "Original View"
                if self.indexOf(self.rich_view) == -1:
                    self.insertTab(0, self.rich_view, tab_name)
                else:
                    self.setTabText(self.indexOf(self.rich_view), tab_name)
                self.rich_view.show()

                if self.pdf_view is not None and self.indexOf(self.pdf_view) != -1:
                    self.removeTab(self.indexOf(self.pdf_view))
                    self.pdf_view.hide()

                if self._show_plain_text:
                    if self.indexOf(self.original_edit) == -1:
                        trans_idx = self.indexOf(self.translated_edit)
                        if trans_idx != -1:
                            self.insertTab(trans_idx, self.original_edit, "Plain Text (Reading)")
                        else:
                            self.addTab(self.original_edit, "Plain Text (Reading)")
                    else:
                        self.setTabText(self.indexOf(self.original_edit), "Plain Text (Reading)")
                else:
                    if self.indexOf(self.original_edit) != -1:
                        self.removeTab(self.indexOf(self.original_edit))

                self.setCurrentWidget(self.rich_view)
                return True

        # 3. Plain text formats (.txt)
        if self.indexOf(self.original_edit) == -1:
            self.insertTab(0, self.original_edit, "Original")
        else:
            self.setTabText(self.indexOf(self.original_edit), "Original")
        if self.rich_view is not None and self.indexOf(self.rich_view) != -1:
            self.removeTab(self.indexOf(self.rich_view))
            self.rich_view.hide()
        if self.pdf_view is not None and self.indexOf(self.pdf_view) != -1:
            self.removeTab(self.indexOf(self.pdf_view))
            self.pdf_view.hide()
        self.setCurrentWidget(self.original_edit)
        return False

    def load_pdf(self, path: str | pathlib.Path) -> bool:
        """Backwards-compatible wrapper around native PDF view."""
        self.clear_visual()
        p = pathlib.Path(path)
        if not p.exists():
            return False
        if HAS_QT_PDF and self.pdf_view is not None and self.pdf_document is not None:
            self.pdf_document.load(str(p))
            if self.indexOf(self.pdf_view) == -1:
                self.insertTab(0, self.pdf_view, "Printed PDF / Pages")
            if not self._show_plain_text and self.indexOf(self.original_edit) != -1:
                self.removeTab(self.indexOf(self.original_edit))
            self.pdf_view.show()
            self.setCurrentWidget(self.pdf_view)
            return True
        return False

    def clear_visual(self) -> None:
        """Remove any visual tabs (PDF or Rich View) and restore default tab titles."""
        self._current_path = None
        self._current_doc_format = None
        if HAS_QT_PDF and self.pdf_document is not None:
            try:
                self.pdf_document.close()
            except Exception:
                pass
        if self.pdf_view is not None and self.indexOf(self.pdf_view) != -1:
            self.removeTab(self.indexOf(self.pdf_view))
            self.pdf_view.hide()
        if hasattr(self, "rich_view") and self.rich_view is not None and self.indexOf(self.rich_view) != -1:
            self.removeTab(self.indexOf(self.rich_view))
            self.rich_view.hide()

        if self.indexOf(self.original_edit) == -1:
            self.insertTab(0, self.original_edit, "Original")
        else:
            self.setTabText(self.indexOf(self.original_edit), "Original")

        if self.indexOf(self.translated_edit) != -1:
            self.removeTab(self.indexOf(self.translated_edit))
            self.translated_edit.hide()

    def clear_pdf(self) -> None:
        """Backwards-compatible alias for clear_visual."""
        self.clear_visual()

    def set_dark_mode(self, is_dark: bool) -> None:
        """
        Update theme mode state and color styling for font labels and highlight selections.

        Args:
            is_dark: True for dark mode, False for light mode.
        """
        self._is_dark = is_dark
        if hasattr(self, "lbl_font_size") and self.lbl_font_size is not None:
            set_prop(self.lbl_font_size, role="small")
        if hasattr(self, "search_bar") and self.search_bar is not None:
            self.search_bar.set_dark_mode(is_dark)

    def set_chunks(self, chunks: list[str]) -> None:
        """Forward paragraph chunk list to original_edit and rich_view for click indexing."""
        self.original_edit.set_chunks(chunks)
        if hasattr(self, "rich_view") and self.rich_view is not None:
            self.rich_view.set_chunks(chunks)

    def set_original_editable(self, editable: bool) -> None:
        """Set whether the Original text editor is editable or read-only."""
        self.original_edit.setReadOnly(not editable)

    def is_original_editable(self) -> bool:
        """Return True if the Original text editor is currently editable."""
        return not self.original_edit.isReadOnly()

    def set_original_text(self, text: str) -> None:
        """
        Populate the Original text editor with text content.

        Args:
            text: Cleaned original text string.
        """
        self.original_edit.setPlainText(text)
        chunks = [c for c in text.split("\n\n") if c.strip()] or ([text] if text else [])
        self.original_edit.set_chunks(chunks)
        if hasattr(self, "rich_view") and self.rich_view is not None:
            self.rich_view.set_chunks(chunks)
        has_visual = (self.pdf_view is not None and self.indexOf(self.pdf_view) != -1) or (
            hasattr(self, "rich_view") and self.rich_view is not None and self.indexOf(self.rich_view) != -1
        )
        if not has_visual:
            self.setCurrentWidget(self.original_edit)

    def set_translated_text(self, text: str, target_lang: str = "es") -> None:
        """
        Populate the Translated editor with translated text and display its tab.

        Args:
            text: Translated text string.
            target_lang: Target language code ('es' or 'en').
        """
        self.translated_edit.setPlainText(text)
        chunks = [c for c in text.split("\n\n") if c.strip()] or ([text] if text else [])
        self.translated_edit.set_chunks(chunks)
        if text.strip():
            tab_title = f"Translated ({target_lang.upper()})"
            if self.indexOf(self.translated_edit) == -1:
                self.addTab(self.translated_edit, tab_title)
            else:
                self.setTabText(self.indexOf(self.translated_edit), tab_title)
            idx = self.indexOf(self.translated_edit)
            self.setTabEnabled(idx, True)
            self.setCurrentWidget(self.translated_edit)
        else:
            idx = self.indexOf(self.translated_edit)
            if idx != -1:
                self.removeTab(idx)
                self.translated_edit.hide()

    def clear_translated(self) -> None:
        """Clear the translated text buffer and remove its tab."""
        self.translated_edit.clear()
        self.translated_edit.set_chunks([])
        idx = self.indexOf(self.translated_edit)
        if idx != -1:
            self.removeTab(idx)
            self.translated_edit.hide()
        if hasattr(self, "rich_view") and self.rich_view is not None and self.indexOf(self.rich_view) != -1:
            self.setCurrentWidget(self.rich_view)
        elif self.pdf_view is not None and self.indexOf(self.pdf_view) != -1:
            self.setCurrentWidget(self.pdf_view)
        elif self.indexOf(self.original_edit) != -1:
            self.setCurrentWidget(self.original_edit)

    def clear(self) -> None:
        """Clear all text editors, highlights, and reset tabs."""
        self.clear_highlight()
        self.clear_visual()
        self.original_edit.clear()
        self.original_edit.set_chunks([])
        self.translated_edit.clear()
        self.translated_edit.set_chunks([])
        if hasattr(self, "rich_view") and self.rich_view is not None:
            self.rich_view.clear()
        idx = self.indexOf(self.translated_edit)
        if idx != -1:
            self.removeTab(idx)
            self.translated_edit.hide()
        if hasattr(self, "plain_reading_edit") and self.plain_reading_edit is not None:
            self.plain_reading_edit.clear()
            self.plain_reading_edit.set_chunks([])
            idx_p = self.indexOf(self.plain_reading_edit)
            if idx_p != -1:
                self.removeTab(idx_p)
                self.plain_reading_edit.hide()
        if self.indexOf(self.original_edit) != -1:
            self.setTabText(self.indexOf(self.original_edit), "Original")
            self.setCurrentWidget(self.original_edit)

    def show_original(self) -> None:
        """Switch active view tab to the original document or text."""
        if hasattr(self, "rich_view") and self.rich_view is not None and self.indexOf(self.rich_view) != -1:
            self.setCurrentWidget(self.rich_view)
        elif self.pdf_view is not None and self.indexOf(self.pdf_view) != -1:
            self.setCurrentWidget(self.pdf_view)
        else:
            self.setCurrentWidget(self.original_edit)

    def show_translated(self) -> None:
        """Switch active view tab to the translated text."""
        idx = self.indexOf(self.translated_edit)
        if idx != -1 and self.isTabEnabled(idx):
            self.setCurrentIndex(idx)

    def _scroll_to_paragraph(self, edit: QTextEdit, target_pos: int, target_y_offset: int = 50) -> None:
        """
        Smoothly scroll the editor so that the beginning of the active paragraph
        is positioned comfortably at target_y_offset (default 50px) from the top of the viewport.

        Purpose:
            Ensures continuous visual follow-along as playback advances through paragraphs,
            placing the reading block in an optimal ergonomic position.
        """
        if getattr(self, "_user_scrolling_active", False):
            return

        doc = edit.document()
        if target_pos < 0 or target_pos > doc.characterCount():
            return

        cursor = QTextCursor(doc)
        cursor.setPosition(target_pos)

        cursor_rect = edit.cursorRect(cursor)
        viewport_h = edit.viewport().height()

        # If the target position is already comfortably visible within the viewport,
        # avoid unnecessary and jarring scroll jumps.
        if 40 <= cursor_rect.y() <= max(40, viewport_h - 60):
            return

        # Synchronize text cursor position without selection if user has not selected text
        if not edit.textCursor().hasSelection():
            edit.setTextCursor(cursor)

        current_scroll = edit.verticalScrollBar().value()
        delta = cursor_rect.y() - target_y_offset
        target_scroll = max(0, min(edit.verticalScrollBar().maximum(), current_scroll + delta))

        # If scroll difference is significant, animate smoothly with OutCubic
        if abs(target_scroll - current_scroll) > 4:
            if hasattr(self, "_scroll_anim") and self._scroll_anim is not None:
                self._scroll_anim.stop()
                try:
                    self._scroll_anim.deleteLater()
                except Exception:
                    pass
            from PySide6.QtCore import QEasingCurve, QPropertyAnimation

            self._scroll_anim = QPropertyAnimation(edit.verticalScrollBar(), b"value", self)
            self._scroll_anim.setDuration(220)
            self._scroll_anim.setStartValue(current_scroll)
            self._scroll_anim.setEndValue(target_scroll)
            self._scroll_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._scroll_anim.start()
        else:
            edit.ensureCursorVisible()

    def highlight_chunk(
        self,
        chunk_text: str,
        phrase_text: str | None = None,
        phrase_idx: int = -1,
        start_word_idx: int = 0,
        speed: float = 1.0,
        duration_sec: float = 0.0,
        speech_segments: list | None = None,
        silence_intervals: list | None = None,
        lang: str = "es",
    ) -> None:
        """
        Highlight the active sentence (punto y seguido) within the chunk
        and smoothly follow along in the viewport.

        Purpose:
            Provides a clear, steady reading highlight covering the active sentence
            while audio playback runs, automatically centering the view without
            word-level timer jitter.
        """
        from readgoblin.app.coordinator import SILENT_CHUNK

        if chunk_text == SILENT_CHUNK:
            return  # silenced paragraph: nothing to highlight (it would match the whole document)

        self._last_chunk_text = chunk_text
        self._last_phrase_text = phrase_text
        self._last_speed = speed
        self._last_duration_sec = duration_sec

        # Determine target text edit based on active playback context
        is_trans_playback = (getattr(self, "playback_source", None) == self.translated_edit)
        if is_trans_playback:
            edit = self.translated_edit
        else:
            if self.currentWidget() == self.rich_view:
                edit = self.rich_view
            elif hasattr(self, "plain_reading_edit") and self.currentWidget() == self.plain_reading_edit:
                edit = self.plain_reading_edit
            elif self.currentWidget() == self.original_edit:
                edit = self.original_edit
            elif hasattr(self, "rich_view") and self.rich_view is not None and self.indexOf(self.rich_view) != -1:
                edit = self.rich_view
            elif hasattr(self, "plain_reading_edit") and self.indexOf(self.plain_reading_edit) != -1:
                edit = self.plain_reading_edit
            else:
                edit = self.original_edit

        self._active_edit = edit

        full_text = edit.toPlainText()
        if not full_text:
            return

        chunk_clean = (chunk_text or "").strip()
        doc = edit.document()

        chunk_start = -1
        chunk_end = -1

        # 1. Match in edit._chunks / _offsets if available
        if hasattr(edit, "_chunks") and edit._chunks and hasattr(edit, "_offsets") and edit._offsets:
            for c_i, ch in enumerate(edit._chunks):
                if ch.strip() == chunk_clean:
                    if c_i < len(edit._offsets):
                        s, e = edit._offsets[c_i]
                        if s < e:
                            chunk_start, chunk_end = s, e
                            break

        # 2. Search in plain text
        if chunk_start == -1 and chunk_clean:
            search_start = getattr(self, "_last_rich_pos", 0)
            c_idx = full_text.find(chunk_clean, max(0, search_start - 30))
            if c_idx == -1 and search_start > 0:
                c_idx = full_text.find(chunk_clean, 0)
            if c_idx == -1:
                prefix = chunk_clean[:min(40, len(chunk_clean))].strip()
                c_idx = full_text.find(prefix, max(0, search_start - 30))
                if c_idx == -1 and search_start > 0:
                    c_idx = full_text.find(prefix, 0)
                if c_idx != -1:
                    chunk_start = c_idx
                    chunk_end = min(len(full_text), c_idx + len(chunk_clean))
            else:
                chunk_start = c_idx
                chunk_end = c_idx + len(chunk_clean)

        if chunk_start == -1:
            chunk_start = 0
            chunk_end = len(full_text)

        # Locate the specific sentence ("punto y seguido") within the chunk
        from readgoblin.text.normalize import split_sentences
        if phrase_idx >= 0 or phrase_text:
            sentences = split_sentences(chunk_clean, split_clauses=True) if chunk_clean else []
        else:
            sentences = split_sentences(chunk_clean, split_clauses=False) if chunk_clean else []
        if not sentences:
            sentences = [chunk_clean] if chunk_clean else []

        target_sentence = None
        if 0 <= phrase_idx < len(sentences):
            target_sentence = sentences[phrase_idx]
        elif phrase_text:
            clean_p = phrase_text.strip()
            for s in sentences:
                s_strip = s.strip()
                if clean_p == s_strip or clean_p in s_strip or s_strip in clean_p:
                    target_sentence = s
                    break
            if not target_sentence:
                target_sentence = clean_p
        elif sentences:
            target_sentence = sentences[0]

        target_start = chunk_start
        target_end = chunk_end

        if target_sentence:
            ts_clean = target_sentence.strip()
            chunk_slice = full_text[chunk_start:chunk_end]
            rel_pos = chunk_slice.find(ts_clean)
            if rel_pos != -1:
                target_start = chunk_start + rel_pos
                target_end = target_start + len(ts_clean)
            else:
                words = ts_clean.split()
                if len(words) >= 2:
                    first_w = re.escape(words[0])
                    last_w = re.escape(words[-1])
                    pat = first_w + r".*?" + last_w
                    m = re.search(pat, chunk_slice, re.DOTALL)
                    if m:
                        target_start = chunk_start + m.start()
                        target_end = chunk_start + m.end()
                elif len(words) == 1:
                    m = re.search(re.escape(words[0]), chunk_slice)
                    if m:
                        target_start = chunk_start + m.start()
                        target_end = chunk_start + m.end()

        if target_start != -1:
            self._last_rich_pos = target_end
            self._current_sentence_range = (target_start, target_end)
            self._karaoke_windows = [(target_start, target_end)]
            self._current_total_words = 1
            self._current_start_word_idx = 0

            cursor = QTextCursor(doc)
            cursor.setPosition(target_start)
            cursor.setPosition(target_end, QTextCursor.KeepAnchor)

            sel = QTextEdit.ExtraSelection()
            bg_color = PARAGRAPH_HIGHLIGHT_DARK if self._is_dark else PARAGRAPH_HIGHLIGHT_LIGHT
            sel.format.setBackground(bg_color)
            sel.cursor = cursor
            edit._playback_selections = [sel]
            if hasattr(edit, "_update_all_extra_selections"):
                edit._update_all_extra_selections()
            else:
                search_sels = getattr(edit, "_search_selections", [])
                edit.setExtraSelections([sel] + search_sels)

            # Smoothly follow the sentence in the viewport if viewing the active edit
            if self.currentWidget() == edit and not getattr(self, "_user_scrolling_active", False):
                self._scroll_to_paragraph(edit, target_start, target_y_offset=50)

    def _on_karaoke_tick(self) -> None:
        """Deprecated no-op: paragraph and sentence follow-along mode uses steady highlighting."""

    def get_current_word_index(self) -> int:
        """Return active word offset within sentence (0 in sentence follow-along mode).

        In sentence follow-along reading mode, speech playback resumes from the start of the
        active sentence upon pause to maintain semantic and auditory context.
        """
        return 0

    def pause_highlight(self) -> None:
        """
        Freeze paragraph highlight in place without clearing selection.

        Purpose:
            Preserves the active paragraph backdrop when playback is paused,
            without jumping to the start of the document.
        """
        self.reset_scroll_grace()
        if hasattr(self, "_scroll_anim") and self._scroll_anim is not None:
            self._scroll_anim.stop()

    def clear_highlight(self) -> None:
        """
        Stop any active animations and remove all highlight extra selections.

        Purpose:
            Called on stop, new seek, or document reset to ensure no stale highlight remains,
            without moving the text cursor to character 0.
        """
        self.reset_scroll_grace()
        if hasattr(self, "_scroll_anim") and self._scroll_anim is not None:
            self._scroll_anim.stop()
        self._current_sentence_range = None
        self._karaoke_windows = []
        self._active_edit = None
        for ed in (self.original_edit, self.translated_edit, getattr(self, "rich_view", None), getattr(self, "plain_reading_edit", None)):
            if ed is not None:
                ed._playback_selections = []
                if hasattr(ed, "_update_all_extra_selections"):
                    ed._update_all_extra_selections()
                else:
                    search_sels = getattr(ed, "_search_selections", [])
                    ed.setExtraSelections(search_sels)

    def setPlainText(self, text: str) -> None:
        """
        Set plain text on the currently active text editor tab.

        Args:
            text: Plain text content.
        """
        if self.currentWidget() == self.translated_edit:
            self.translated_edit.setPlainText(text)
        else:
            self.original_edit.setPlainText(text)
