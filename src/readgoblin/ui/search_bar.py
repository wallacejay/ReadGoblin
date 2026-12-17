"""
Search bar widget for ReadGoblin.

Provides a floating, high-contrast overlay search bar with match counter,
green tactile navigation buttons, embedded magnifying glass icon,
and case/accent-insensitive text search.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QTextCursor
from PySide6.QtWidgets import (
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QTextEdit,
    QToolButton,
    QWidget,
)

from readgoblin.ui.theme_tokens import get_tokens, qcolor

try:
    from PySide6.QtPdf import QPdfSearchModel
    from PySide6.QtPdfWidgets import QPdfView
    HAS_QT_PDF = True
except ImportError:
    HAS_QT_PDF = False
    QPdfSearchModel = None  # type: ignore[misc,assignment]
    QPdfView = None  # type: ignore[misc,assignment]


def _get_search_icon(is_dark: bool) -> QIcon:
    """Resolve the clean vector magnifying glass icon for the search input."""
    import sys
    filename = "search_icon_dark.svg" if is_dark else "search_icon_light.svg"
    if hasattr(sys, "_MEIPASS"):
        for sub in ("resources/icons", "src/readgoblin/resources/icons"):
            p = Path(sys._MEIPASS) / sub / filename
            if p.exists():
                return QIcon(str(p))
    if getattr(sys, "frozen", False):
        exe_parent = Path(sys.executable).resolve().parent
        p = exe_parent / "resources" / "icons" / filename
        if p.exists():
            return QIcon(str(p))
    here = Path(__file__).resolve()
    for parent in here.parents:
        p = parent / "resources" / "icons" / filename
        if p.exists():
            return QIcon(str(p))
        p2 = parent / "src" / "readgoblin" / "resources" / "icons" / filename
        if p2.exists():
            return QIcon(str(p2))
    return QIcon()


def strip_accents(text: str) -> str:
    """
    Normalize text by stripping diacritical marks/accents while preserving 1:1 character length.

    Purpose:
        Enables flexible search where typing 'rapido' finds 'rápido', 'Rápido', etc.
        without shifting character offsets.

    Args:
        text: Input string.

    Returns:
        String with accents stripped and identical character length.
    """
    return "".join(
        "".join(c for c in unicodedata.normalize("NFD", ch) if unicodedata.category(c) != "Mn")
        for ch in text
    )


def normalize_search_text(text: str) -> tuple[str, list[int]]:
    """
    Normalize text for accent- and case-insensitive search while maintaining
    a mapping from normalized character indices back to original character offsets.
    """
    norm_chars: list[str] = []
    char_map: list[int] = []
    for i, c in enumerate(text):
        nfd = unicodedata.normalize("NFD", c)
        stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
        if not stripped:
            stripped = c
        for sc in stripped.lower():
            norm_chars.append(sc)
            char_map.append(i)
    char_map.append(len(text))
    return "".join(norm_chars), char_map


class SearchLineEdit(QLineEdit):
    """
    Custom QLineEdit that captures Enter, Shift+Enter, and Escape specifically for search navigation.
    """

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            parent = self.parent()
            while parent is not None:
                if hasattr(parent, "close_search"):
                    parent.close_search()
                    return
                parent = parent.parent()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            parent = self.parent()
            while parent is not None:
                if hasattr(parent, "find_next") and hasattr(parent, "find_prev"):
                    if event.modifiers() & Qt.ShiftModifier:
                        parent.find_prev()
                    else:
                        parent.find_next()
                    return
                parent = parent.parent()
        super().keyPressEvent(event)


class SearchBarWidget(QWidget):
    """
    Floating search bar widget that overlays the document preview.
    Provides case/accent-insensitive text search with match navigation.
    """

    visibility_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._is_dark: bool = False
        self._matches: list[tuple[int, int]] = []
        self._current_index: int = -1
        self._active_editor: QTextEdit | None = None
        self._active_pdf_view: QPdfView | None = None
        self._pdf_search_model: QPdfSearchModel | None = None

        self.setObjectName("search_bar_widget")
        self.setFixedHeight(40)
        self.setMinimumWidth(350)

        # Drop shadow for depth
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(16)
        shadow.setXOffset(0)
        shadow.setYOffset(4)
        self._shadow = shadow
        self.setGraphicsEffect(shadow)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 8, 4)
        layout.setSpacing(6)

        # Input field with embedded magnifying glass action
        self.edit_input = SearchLineEdit(self)
        self.edit_input.setObjectName("edit_search_input")
        self.edit_input.setPlaceholderText("Find in document...")
        self.search_action = self.edit_input.addAction(
            _get_search_icon(self._is_dark),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(200)
        self._debounce_timer.timeout.connect(self.perform_search)
        self._user_editing: bool = False

        self.edit_input.textEdited.connect(self._on_text_edited)
        self.edit_input.textChanged.connect(self._on_text_changed)
        layout.addWidget(self.edit_input, stretch=1)

        # Match counter label (displays '0 of 0' when empty/no match)
        self.lbl_counter = QLabel("0 of 0", self)
        self.lbl_counter.setObjectName("lbl_search_counter")
        self.lbl_counter.setAlignment(Qt.AlignCenter)
        self.lbl_counter.setMinimumWidth(55)
        layout.addWidget(self.lbl_counter)

        # Prev button (Up arrow ▲ with green fill)
        self.btn_prev = QToolButton(self)
        self.btn_prev.setObjectName("btn_search_nav")
        self.btn_prev.setText("▲")
        self.btn_prev.setToolTip("Previous match (Shift+Enter)")
        self.btn_prev.setFixedSize(26, 26)
        self.btn_prev.setCursor(Qt.PointingHandCursor)
        self.btn_prev.clicked.connect(self.find_prev)
        layout.addWidget(self.btn_prev)

        # Next button (Down arrow ▼ with green fill)
        self.btn_next = QToolButton(self)
        self.btn_next.setObjectName("btn_search_nav")
        self.btn_next.setText("▼")
        self.btn_next.setToolTip("Next match (Enter)")
        self.btn_next.setFixedSize(26, 26)
        self.btn_next.setCursor(Qt.PointingHandCursor)
        self.btn_next.clicked.connect(self.find_next)
        layout.addWidget(self.btn_next)

        # Close button (✕ with subtle red hover fill)
        self.btn_close = QToolButton(self)
        self.btn_close.setObjectName("btn_search_close")
        self.btn_close.setText("✕")
        self.btn_close.setToolTip("Close (Esc)")
        self.btn_close.setFixedSize(26, 26)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.clicked.connect(self.close_search)
        layout.addWidget(self.btn_close)

        self._shadow.setColor(qcolor(get_tokens(self._is_dark)["shadow"]))
        self._apply_theme()

    def set_dark_mode(self, is_dark: bool) -> None:
        """Update theme styling for dark or light mode."""
        self._is_dark = is_dark
        self._shadow.setColor(qcolor(get_tokens(is_dark)["shadow"]))
        self.search_action.setIcon(_get_search_icon(is_dark))
        self._apply_theme()
        if self._matches and self._active_editor:
            self._highlight_matches()

    def _apply_theme(self) -> None:
        """Styling comes from the app stylesheet (Forge tokens); nothing inline to apply."""
        self.style().unpolish(self)
        self.style().polish(self)

    def _ensure_pdf_search_model(self) -> None:
        if self._pdf_search_model is None and HAS_QT_PDF and QPdfSearchModel is not None:
            self._pdf_search_model = QPdfSearchModel(self)
            self._pdf_search_model.countChanged.connect(self._on_pdf_search_count_changed)

    def _clear_pdf_search(self) -> None:
        if self._pdf_search_model is not None:
            self._pdf_search_model.setSearchString("")
        if self._active_pdf_view is not None:
            self._active_pdf_view.setCurrentSearchResultIndex(-1)

    def open_search(
        self,
        editor: QTextEdit | None = None,
        pdf_view: QPdfView | None = None,
    ) -> None:
        """
        Open the search bar and target either the specified text editor or QPdfView.
        Prefills with any selected text if present in the text editor.
        """
        is_pdf = False
        target_pdf: QPdfView | None = None
        if pdf_view is not None:
            is_pdf = True
            target_pdf = pdf_view
        elif editor is not None and editor.__class__.__name__ == "QPdfView":
            is_pdf = True
            target_pdf = editor  # type: ignore[assignment]

        if is_pdf and target_pdf is not None:
            if self._active_editor is not None:
                self.clear_search_highlights(self._active_editor)
                self._active_editor = None
            self._active_pdf_view = target_pdf
            self._ensure_pdf_search_model()
            if self._pdf_search_model is not None:
                doc = target_pdf.document()
                if doc is not None and self._pdf_search_model.document() != doc:
                    self._pdf_search_model.setDocument(doc)
                if target_pdf.searchModel() != self._pdf_search_model:
                    target_pdf.setSearchModel(self._pdf_search_model)
        else:
            if self._active_pdf_view is not None:
                self._clear_pdf_search()
                self._active_pdf_view = None
            if editor is not None:
                if self._active_editor is not None and self._active_editor != editor:
                    self.clear_search_highlights(self._active_editor)
                self._active_editor = editor

            if self._active_editor is not None and self._active_editor.textCursor().hasSelection():
                sel_text = self._active_editor.textCursor().selectedText().strip()
                if sel_text and len(sel_text) <= 80 and "\n" not in sel_text:
                    self.edit_input.setText(sel_text)

        self.show()
        self.raise_()
        self.edit_input.selectAll()
        self.edit_input.setFocus()
        self.visibility_changed.emit(True)
        if self.edit_input.text():
            self._debounce_timer.stop()
            self.perform_search()
        else:
            self.lbl_counter.setText("0 of 0")

    def close_search(self) -> None:
        """Close the search bar, remove search highlights, and return focus to active view."""
        self._debounce_timer.stop()
        self._user_editing = False
        if self._active_pdf_view is not None:
            self._clear_pdf_search()
            self._active_pdf_view.setFocus()
        if self._active_editor is not None:
            self.clear_search_highlights(self._active_editor)
            self._active_editor.setFocus()
        self._matches.clear()
        self._current_index = -1
        self.lbl_counter.setText("0 of 0")
        self.hide()
        self.visibility_changed.emit(False)

    def _on_text_edited(self, text: str) -> None:
        """Record that text change originated from user interactive input."""
        self._user_editing = True

    def _on_text_changed(self, text: str) -> None:
        """Handle search input modification with single-shot debounce for user typing."""
        if getattr(self, "_user_editing", False):
            self._user_editing = False
            self._debounce_timer.start()
        else:
            self._debounce_timer.stop()
            self.perform_search()

    def perform_search(self) -> None:
        """
        Search for the query string in the active editor or active PDF view.
        """
        query = self.edit_input.text()

        # 1. Target is QPdfView
        if self._active_pdf_view is not None:
            clean_query = query.strip()
            if not clean_query:
                self._clear_pdf_search()
                self._current_index = -1
                self.lbl_counter.setText("0 of 0")
                return
            if self._pdf_search_model is not None:
                self._current_index = -1
                self._pdf_search_model.setSearchString(clean_query)
            return

        # 2. Target is QTextEdit
        if not query or not self._active_editor:
            self._matches.clear()
            self._current_index = -1
            self.lbl_counter.setText("0 of 0")
            if self._active_editor:
                self.clear_search_highlights(self._active_editor)
            return

        doc = self._active_editor.document()
        if not doc or doc.isEmpty():
            self._matches.clear()
            self._current_index = -1
            self.lbl_counter.setText("0 of 0")
            if self._active_editor:
                self.clear_search_highlights(self._active_editor)
            return

        query_norm, _ = normalize_search_text(query)
        if not query_norm:
            query_norm = query.lower()
        q_len = len(query_norm)

        matches: list[tuple[int, int]] = []
        block = doc.begin()
        while block.isValid():
            block_text = block.text()
            if block_text:
                block_norm, char_map = normalize_search_text(block_text)
                block_pos = block.position()

                # Precompute cumulative UTF-16 code units offset array for the block (O(len))
                utf16_offsets = [0] * (len(block_text) + 1)
                cum = 0
                for i, ch in enumerate(block_text):
                    cum += 2 if ord(ch) > 0xFFFF else 1
                    utf16_offsets[i + 1] = cum

                pos = 0
                while True:
                    idx = block_norm.find(query_norm, pos)
                    if idx == -1:
                        break
                    orig_start = char_map[idx]
                    orig_end = char_map[min(idx + q_len, len(char_map) - 1)]
                    utf16_start = block_pos + utf16_offsets[orig_start]
                    utf16_end = block_pos + utf16_offsets[orig_end]
                    matches.append((utf16_start, utf16_end))
                    pos = idx + max(1, q_len)
            block = block.next()

        self._matches = matches
        if matches:
            # Pick the match closest to current cursor position, or first match
            cur_pos = self._active_editor.textCursor().position()
            best_idx = 0
            for i, (s, _e) in enumerate(matches):
                if s >= cur_pos:
                    best_idx = i
                    break
            self._current_index = best_idx
            self.lbl_counter.setText(f"{self._current_index + 1} of {len(matches)}")
            self._highlight_matches()
            self._scroll_to_current_match()
        else:
            self._current_index = -1
            self.lbl_counter.setText("0 of 0")
            self.clear_search_highlights(self._active_editor)

    def _on_pdf_search_count_changed(self) -> None:
        """Handle results update from asynchronous QPdfSearchModel."""
        if not self._active_pdf_view or not self._pdf_search_model:
            return
        query = self.edit_input.text().strip()
        if not query or self._pdf_search_model.searchString() != query:
            return
        count = self._pdf_search_model.count()
        if count <= 0:
            self._current_index = -1
            self.lbl_counter.setText("0 of 0")
            self._active_pdf_view.setCurrentSearchResultIndex(-1)
        else:
            if self._current_index < 0 or self._current_index >= count:
                self._current_index = 0
            self.lbl_counter.setText(f"{self._current_index + 1} of {count}")
            self._active_pdf_view.setCurrentSearchResultIndex(self._current_index)
            self._scroll_to_current_pdf_match()

    def find_next(self) -> None:
        """Advance to the next match and scroll to it."""
        if hasattr(self, "_debounce_timer") and self._debounce_timer.isActive():
            self._debounce_timer.stop()
            self.perform_search()
            return
        if self._active_pdf_view is not None and self._pdf_search_model is not None:
            count = self._pdf_search_model.count()
            if count <= 0:
                return
            self._current_index = (self._current_index + 1) % count
            self.lbl_counter.setText(f"{self._current_index + 1} of {count}")
            self._active_pdf_view.setCurrentSearchResultIndex(self._current_index)
            self._scroll_to_current_pdf_match()
            return

        if not self._matches:
            return
        self._current_index = (self._current_index + 1) % len(self._matches)
        self.lbl_counter.setText(f"{self._current_index + 1} of {len(self._matches)}")
        self._highlight_matches()
        self._scroll_to_current_match()

    def find_prev(self) -> None:
        """Jump to the previous match and scroll to it."""
        if hasattr(self, "_debounce_timer") and self._debounce_timer.isActive():
            self._debounce_timer.stop()
            self.perform_search()
            if not self._matches:
                return
            self._current_index = len(self._matches) - 1
            self.lbl_counter.setText(f"{self._current_index + 1} of {len(self._matches)}")
            self._highlight_matches()
            self._scroll_to_current_match()
            return
        if self._active_pdf_view is not None and self._pdf_search_model is not None:
            count = self._pdf_search_model.count()
            if count <= 0:
                return
            self._current_index = (self._current_index - 1) % count
            self.lbl_counter.setText(f"{self._current_index + 1} of {count}")
            self._active_pdf_view.setCurrentSearchResultIndex(self._current_index)
            self._scroll_to_current_pdf_match()
            return

        if not self._matches:
            return
        self._current_index = (self._current_index - 1) % len(self._matches)
        self.lbl_counter.setText(f"{self._current_index + 1} of {len(self._matches)}")
        self._highlight_matches()
        self._scroll_to_current_match()

    def _scroll_to_current_pdf_match(self) -> None:
        """Scroll the QPdfView viewport to center the currently active match."""
        if not self._active_pdf_view or not self._pdf_search_model:
            return
        count = self._pdf_search_model.count()
        if not (0 <= self._current_index < count):
            return
        link = self._pdf_search_model.resultAtIndex(self._current_index)
        nav = self._active_pdf_view.pageNavigator()
        if nav is not None:
            nav.jump(link.page(), link.location(), nav.currentZoom())

        doc = self._active_pdf_view.document()
        if doc is None or doc.pageCount() <= 0:
            return

        page = link.page()
        loc = link.location()
        view = self._active_pdf_view

        total_pts = sum(doc.pagePointSize(p).height() for p in range(doc.pageCount()))
        if total_pts <= 0:
            return

        spacing = view.pageSpacing() if hasattr(view, "pageSpacing") else 0
        top_m = view.documentMargins().top() if hasattr(view, "documentMargins") else 0
        bot_m = view.documentMargins().bottom() if hasattr(view, "documentMargins") else 0
        margins_spacing = top_m + bot_m + max(0, doc.pageCount() - 1) * spacing
        vbar = view.verticalScrollBar()
        if vbar is None:
            return

        content_h = vbar.maximum() + view.viewport().height()
        scale = max(0.01, (content_h - margins_spacing) / total_pts)

        y_in_points = sum(doc.pagePointSize(p).height() for p in range(page)) + loc.y()
        y_target_px = top_m + (page * spacing) + (y_in_points * scale)
        scroll_pos = int(y_target_px - view.viewport().height() / 3)
        target = max(0, min(vbar.maximum(), scroll_pos))
        vbar.setValue(target)

    def _highlight_matches(self) -> None:
        """Render all search match highlights with distinctive active match emphasis."""
        if not self._active_editor:
            return

        doc = self._active_editor.document()
        selections: list[QTextEdit.ExtraSelection] = []

        tk = get_tokens(self._is_dark)
        color_inactive = qcolor(tk["searchHit"])
        color_active = qcolor(tk["searchActive"])
        text_color_active = qcolor(tk["searchActiveText"])

        for i, (s, e) in enumerate(self._matches):
            sel = QTextEdit.ExtraSelection()
            c = QTextCursor(doc)
            c.setPosition(s)
            c.setPosition(e, QTextCursor.KeepAnchor)
            sel.cursor = c
            if i == self._current_index:
                sel.format.setBackground(color_active)
                sel.format.setForeground(text_color_active)
            else:
                sel.format.setBackground(color_inactive)
            selections.append(sel)

        self._active_editor._search_selections = selections
        if hasattr(self._active_editor, "_update_all_extra_selections"):
            self._active_editor._update_all_extra_selections()
        else:
            playback_sels = getattr(self._active_editor, "_playback_selections", [])
            self._active_editor.setExtraSelections(playback_sels + selections)

    def _scroll_to_current_match(self) -> None:
        """Move cursor to active match and ensure visible."""
        if not self._active_editor or self._current_index < 0 or self._current_index >= len(self._matches):
            return
        s, e = self._matches[self._current_index]
        cursor = QTextCursor(self._active_editor.document())
        cursor.setPosition(s)
        cursor.setPosition(e, QTextCursor.KeepAnchor)
        self._active_editor.setTextCursor(cursor)
        self._active_editor.ensureCursorVisible()

    def clear_search_highlights(self, editor: QTextEdit) -> None:
        """Remove search extra selections from the specified editor while preserving speech highlights."""
        if editor is not None:
            editor._search_selections = []
            if hasattr(editor, "_update_all_extra_selections"):
                editor._update_all_extra_selections()
            else:
                playback_sels = getattr(editor, "_playback_selections", [])
                editor.setExtraSelections(playback_sels)
