from __future__ import annotations

import logging
import sys

logger = logging.getLogger(__name__)
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,  # noqa: F401
    QMessageBox,  # noqa: F401
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from readgoblin.app.settings import app_settings
from readgoblin.app.fonts import font_family
from readgoblin.app.coordinator import Coordinator
from readgoblin.app.language_prefs import system_secondary_language
from readgoblin.app.state import AppState
from readgoblin.speech.piper_engine import PiperEngine
from readgoblin.speech.pyttsx3_engine import Pyttsx3Engine
from readgoblin.speech.sherpa_engine import SherpaEngine
from readgoblin.speech.voices import list_all_voices, scan_piper_dir
from readgoblin.text.languages import supported_codes
from readgoblin.ui.controllers.document_controller import DocumentController
from readgoblin.ui.controllers.export_controller import ExportController
from readgoblin.ui.controllers.mascot_controller import MascotController
from readgoblin.ui.controllers.menu_controller import MenuController, RightAlignedMenu  # noqa: F401
from readgoblin.ui.controllers.paste_controller import PasteController
from readgoblin.ui.controllers.playback_controller import PlaybackController
from readgoblin.ui.controllers.tab_sync_controller import TabSyncController
from readgoblin.ui.controllers.theme_controller import ThemeController
from readgoblin.ui.controllers.translation_controller import TranslationController
from readgoblin.ui.lcd_display import LcdDisplay
from readgoblin.ui.playback_clock import PlaybackClock
from readgoblin.ui.controls import TransportSignButton, UpwardComboBox
from readgoblin.ui.preview import DocumentPreviewWidget
from readgoblin.ui.seekbar import SeekSlider
from readgoblin.ui.workers import ExportAudioWorker, ExtractWorker, SpeakWorker


MAX_NAME_CHARS = 25  # longest document name shown in full (spaces count)


def abbreviate_name(text: str, max_chars: int = MAX_NAME_CHARS) -> str:
    """Shorten a long name to `max_chars` characters with "..." in the middle."""
    if len(text) <= max_chars:
        return text
    keep = max_chars - 3
    head = (keep + 1) // 2
    tail = keep - head
    return f"{text[:head]}...{text[len(text) - tail:]}"


class ElidedLabel(QLabel):
    """
    Document-name label sized to the text it shows: names longer than MAX_NAME_CHARS are
    abbreviated with "..." in the middle, so the label (and the Clear button beside it, which
    always sits the same distance from the end of the text) never grows past 25 characters.
    Maintains the full text via .text() and provides it via .toolTip().
    """

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._full_text = text
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)

    def setText(self, text: str) -> None:
        self._full_text = text
        self.setToolTip(text if text and text != "No document" else "")
        self._update_elided()
        self.updateGeometry()

    def text(self) -> str:
        return self._full_text

    def _text_width(self) -> int:
        """Width of the text as displayed (abbreviated), plus the label's side padding."""
        fm = self.fontMetrics()
        longest = fm.horizontalAdvance("M" * MAX_NAME_CHARS)
        shown = fm.horizontalAdvance(abbreviate_name(self._full_text))
        return min(shown, longest) + 12

    def minimumSizeHint(self) -> QSize:
        return QSize(self._text_width(), super().minimumSizeHint().height())

    def sizeHint(self) -> QSize:
        return QSize(self._text_width(), super().sizeHint().height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_elided()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            self.updateGeometry()
            self._update_elided()

    def _update_elided(self) -> None:
        if not self._full_text:
            super().setText("")
            return
        short = abbreviate_name(self._full_text)
        # The label is sized to the text (+12 px), so only a really squeezed label elides further;
        # the margin keeps rounding from clipping text that fits (e.g. "No document").
        avail_w = max(0, self.width() - 4)
        if avail_w <= 10:
            super().setText(short)
            return
        super().setText(self.fontMetrics().elidedText(short, Qt.ElideMiddle, avail_w))


class MainWindow(QMainWindow):
    """
    Main application window and orchestrator for ReadGoblin.

    Purpose:
        Integrates the UI layout, playback state coordinator, speech synthesis backends,
        document viewers, audio volume control, keyboard shortcuts, and background worker threads.

    Usage:
        app = QApplication([])
        window = MainWindow()
        window.show()
        app.exec()
    """

    default_testing_mode: bool = False

    def __init__(
        self,
        testing_mode: bool | None = None,
        skip_first_run_check: bool | None = None,
        sync_load: bool | None = None,
    ) -> None:
        """
        Initialize the main window, UI components, shortcuts, and TTS engine connections.

        Purpose:
            Builds central widget layouts, buttons, sliders, previews, and binds signals.
        """
        super().__init__()
        self._testing_mode: bool = (
            testing_mode if testing_mode is not None else self.default_testing_mode
        )
        self.skip_first_run_check: bool = (
            skip_first_run_check if skip_first_run_check is not None else self._testing_mode
        )
        self.sync_load: bool = (
            sync_load if sync_load is not None else self._testing_mode
        )
        self.coord = Coordinator()
        self.sherpa = SherpaEngine()
        self.piper = PiperEngine()
        self.fallback = Pyttsx3Engine()
        self.playback_ctl = PlaybackController(self)
        self.translation_ctl = TranslationController(self)
        self.export_ctl = ExportController(self)
        self.theme_ctl = ThemeController(self)
        self.mascot_ctl = MascotController(self)
        self.document_ctl = DocumentController(self)

        # Private aliases for backwards compatibility
        self._playback_ctl = self.playback_ctl
        self._translation_ctl = self.translation_ctl
        self._export_ctl = self.export_ctl
        self.voices = []
        self.volume: float = 1.0
        self._unsupported_alphabet: bool = False
        self._piper_missing: bool = False

        self._active_task: str | None = None
        self._task_status_text: str = ""
        self._lcd_show_task: bool = True
        self._lcd_cycle_timer = QTimer(self)
        self._lcd_cycle_timer.setSingleShot(True)
        self._lcd_cycle_timer.timeout.connect(self._on_lcd_cycle_tick)

        self.setWindowTitle("ReadGoblin — Offline Reader")
        self.resize(1024, 680)
        self.setMinimumSize(1180, 600)
        central = QWidget()
        central.setObjectName("central_widget")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(9, 9, 9, 9)
        layout.setSpacing(6)

        # Forge header deck: raised panel holding mascot, title, document, LCD and menu
        self.header_deck = QFrame()
        self.header_deck.setObjectName("header_deck")
        top = QHBoxLayout(self.header_deck)
        top.setContentsMargins(12, 8, 14, 8)
        top.setSpacing(12)

        self.lbl_mascot = QLabel()
        self.lbl_app_title = QLabel("ReadGoblin")
        self.lbl_app_title.setObjectName("lbl_app_title")
        self.mascot_ctl.setup_mascot(self.lbl_mascot, self.lbl_app_title)

        app_ico_path = self._find_resource("resources/icons/readgoblin.ico")
        if app_ico_path and app_ico_path.exists():
            self.setWindowIcon(QIcon(str(app_ico_path)))
        elif self._mascot_normal_path and self._mascot_normal_path.exists():
            self.setWindowIcon(QIcon(str(self._mascot_normal_path)))

        top.addWidget(self.lbl_mascot)
        top.addWidget(self.lbl_app_title)
        top.addSpacing(10)

        self.btn_open = QPushButton("Open Document")
        self.btn_open.setObjectName("btn_open")
        self.lbl_name = ElidedLabel("No document")
        self.lbl_name.setObjectName("lbl_doc_name")
        self.btn_menu = QPushButton("  Menu ▾")
        self.btn_menu.setObjectName("btn_menu")
        self.btn_theme = QPushButton("☀️ Light Mode")
        self.btn_theme.setObjectName("btn_theme")
        # Composite LCD: status + clock + spectrum. lbl_status stays the status label.
        self.lcd_panel = LcdDisplay()
        self.lbl_status = self.lcd_panel.status
        self.playback_clock = PlaybackClock()

        self.btn_cancel_task = QPushButton("✕ Cancel")
        self.btn_cancel_task.setObjectName("btn_action_cancel")
        self.btn_cancel_task.setToolTip("Cancel active audio export (Ctrl+E)")
        self.btn_cancel_task.clicked.connect(self._on_cancel_task_clicked)
        self.btn_cancel_task.hide()

        top.addWidget(self.btn_open)
        top.addWidget(self.lbl_name)

        self.btn_clear_doc = QPushButton("Clear")
        self.btn_clear_doc.setObjectName("btn_clear_doc")
        self.btn_clear_doc.setToolTip("Clear loaded document or pasted text and enable editing (Ctrl+W)")
        self.btn_clear_doc.setCursor(Qt.PointingHandCursor)
        self.btn_clear_doc.setFixedHeight(28)
        self.btn_clear_doc.clicked.connect(self.clear_document)
        self.btn_clear_doc.hide()
        top.addSpacing(6)
        top.addWidget(self.btn_clear_doc)

        top.addStretch()

        # Group LCD status, Cancel button and Menu button with top margin to lower them with a balanced gap,
        # and spacing to separate LCD 16px further to the left from Menu button when idle
        top_right = QHBoxLayout()
        top_right.setContentsMargins(0, 0, 0, 0)
        top_right.setSpacing(10)
        top_right.addWidget(self.btn_cancel_task)
        top_right.addWidget(self.lcd_panel)
        top_right.addSpacing(4)
        top_right.addWidget(self.btn_menu)
        top.addLayout(top_right)

        for header_btn in (self.btn_open, self.btn_menu):
            header_btn.setFixedHeight(40)

        layout.addWidget(self.header_deck)

        self.preview = DocumentPreviewWidget()
        layout.addWidget(self.preview)

        # Tab bar action buttons (Translate, Export)
        # Kept as attributes for backwards compatibility, tests, and task state tracking,
        # but omitted from the visible tab corner to maintain a clean reading interface.
        self.corner_action_bar = QWidget()
        corner_layout = QHBoxLayout(self.corner_action_bar)
        corner_layout.setContentsMargins(0, 0, 0, 0)
        corner_layout.setSpacing(6)

        self.btn_action_translate = QPushButton("🌐 Translate EN→ES")
        self.btn_action_translate.setObjectName("btn_corner_action")
        self.btn_action_translate.setToolTip("Translate document (Ctrl+T)")

        self.btn_action_export = QPushButton("💾 Export MP3")
        self.btn_action_export.setObjectName("btn_corner_action")
        self.btn_action_export.setToolTip("Export document audio to MP3 (Ctrl+E)")

        corner_layout.addWidget(self.btn_action_translate)
        corner_layout.addWidget(self.btn_action_export)

        # Alias for backwards compatibility with tests
        self.btn_export = self.btn_action_export

        # Forge controls deck: position, parameters and transport rows in one raised panel
        self.controls_deck = QFrame()
        self.controls_deck.setObjectName("controls_deck")
        deck = QVBoxLayout(self.controls_deck)
        deck.setContentsMargins(14, 12, 14, 10)
        deck.setSpacing(12)

        seek_row = QHBoxLayout()
        seek_row.setSpacing(12)
        self.seek = SeekSlider()
        self.seek.setEnabled(False)
        self.lbl_seek = QLabel("—")
        self.lbl_seek.setObjectName("lcd_seek")
        self.lbl_seek.setAlignment(Qt.AlignCenter)
        self.lbl_seek.setFixedWidth(66)
        self.lbl_seek.setFixedHeight(30)
        self.lbl_pos_title = QLabel("POSITION:")
        self.lbl_pos_title.setObjectName("lbl_ctrl_pos")
        seek_row.addWidget(self.lbl_pos_title)
        seek_row.addWidget(self.seek, 1)
        seek_row.addWidget(self.lbl_seek)
        deck.addLayout(seek_row)

        mid = QHBoxLayout()
        mid.setSpacing(8)

        # 1. Volume group (left)
        self.lbl_vol_title = QLabel("VOLUME:")
        self.lbl_vol_title.setObjectName("lbl_ctrl_vol")
        mid.addWidget(self.lbl_vol_title)
        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(100)
        self.vol_slider.setFixedWidth(100)
        self.lbl_volume = QLabel("100%")
        self.lbl_volume.setObjectName("lcd_mini")
        self.lbl_volume.setAlignment(Qt.AlignCenter)
        mid.addWidget(self.vol_slider)
        mid.addWidget(self.lbl_volume)

        mid.addSpacing(12)
        mid.addStretch(1)

        # 2. Language & Voice group (center)
        self.lang_combo = UpwardComboBox()
        self.lang_combo.setObjectName("lang_combo")
        for _code in supported_codes():
            self.lang_combo.addItem(_code, _code)
        self.lang_combo.setFixedWidth(75)
        self.lang_combo.setToolTip("Filter voices by language")
        self.voice_combo = UpwardComboBox()
        self.voice_combo.setObjectName("voice_combo")
        self.voice_combo.addItems(["auto"])
        self.voice_combo.setMinimumWidth(170)
        self.chk_translate = QCheckBox("Translate EN→ES")
        self.lbl_lang_title = QLabel("LANGUAGE:")
        self.lbl_lang_title.setObjectName("lbl_ctrl_lang")
        mid.addWidget(self.lbl_lang_title)
        mid.addWidget(self.lang_combo)
        mid.addSpacing(10)
        self.lbl_voice_title = QLabel("VOICE:")
        self.lbl_voice_title.setObjectName("lbl_ctrl_voice")
        mid.addWidget(self.lbl_voice_title)
        mid.addWidget(self.voice_combo)

        mid.addStretch(1)
        mid.addSpacing(12)

        # 3. Speed group (right)
        self.lbl_speed_title = QLabel("SPEED:")
        self.lbl_speed_title.setObjectName("lbl_ctrl_speed")
        mid.addWidget(self.lbl_speed_title)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(5, 20)
        self.slider.setValue(10)
        self.slider.setFixedWidth(80)
        self.lbl_speed = QLabel("1.0x")
        self.lbl_speed.setObjectName("lcd_mini")
        self.lbl_speed.setAlignment(Qt.AlignCenter)
        mid.addWidget(self.slider)
        mid.addWidget(self.lbl_speed)

        deck.addLayout(mid)

        # Transport row: transparent inner container of the controls deck
        self.transport_panel = QWidget()
        self.transport_panel.setObjectName("transport_panel")

        ctrl = QHBoxLayout(self.transport_panel)
        ctrl.setContentsMargins(0, 4, 0, 0)
        ctrl.setSpacing(18)

        icons_dir = self._find_resource("resources/icons")
        if icons_dir is None:
            icons_dir = Path(__file__).resolve().parents[3] / "resources" / "icons"
            if not icons_dir.exists():
                icons_dir = Path(__file__).resolve().parent.parent / "resources" / "icons"

        self.icon_prev = QIcon(str(icons_dir / "transport_prev.svg"))
        self.icon_next = QIcon(str(icons_dir / "transport_next.svg"))
        self.icon_play = QIcon(str(icons_dir / "transport_play.svg"))
        self.icon_pause = QIcon(str(icons_dir / "transport_pause.svg"))
        self.icon_stop = QIcon(str(icons_dir / "transport_stop.svg"))
        self.icon_menu = QIcon(str(icons_dir / "menu_gear.svg"))

        if not self.icon_menu.isNull():
            self.btn_menu.setIcon(self.icon_menu)
            self.btn_menu.setIconSize(QSize(16, 16))

        self.btn_prev = TransportSignButton("PREV")
        self.btn_prev.setObjectName("btn_prev")
        self.btn_prev.setMinimumWidth(80)
        self.btn_prev.setMinimumHeight(58)
        if not self.icon_prev.isNull():
            self.btn_prev.setIcon(self.icon_prev)
            self.btn_prev.setIconSize(QSize(15, 15))

        self.btn_play_pause = TransportSignButton("PLAY")
        self.btn_play_pause.setObjectName("btn_play_pause")
        self.btn_play_pause.setMinimumWidth(115)
        self.btn_play_pause.setMinimumHeight(58)
        if not self.icon_play.isNull():
            self.btn_play_pause.setIcon(self.icon_play)
            self.btn_play_pause.setIconSize(QSize(18, 18))

        self.btn_stop = TransportSignButton("STOP")
        self.btn_stop.setObjectName("btn_stop")
        self.btn_stop.setMinimumWidth(80)
        self.btn_stop.setMinimumHeight(58)
        if not self.icon_stop.isNull():
            self.btn_stop.setIcon(self.icon_stop)
            self.btn_stop.setIconSize(QSize(14, 14))

        self.btn_next = TransportSignButton("NEXT")
        self.btn_next.setObjectName("btn_next")
        self.btn_next.setMinimumWidth(80)
        self.btn_next.setMinimumHeight(58)
        if not self.icon_next.isNull():
            self.btn_next.setIcon(self.icon_next)
            self.btn_next.setIconSize(QSize(15, 15))

        # Backward compatibility aliases
        self.btn_start = self.btn_play_pause
        self.btn_pause = self.btn_play_pause
        self.btn_resume = self.btn_play_pause

        ctrl.addStretch()
        for b in (self.btn_prev, self.btn_play_pause, self.btn_stop, self.btn_next):
            ctrl.addWidget(b)
        ctrl.addStretch()
        deck.addWidget(self.transport_panel)
        layout.addWidget(self.controls_deck)

        # Instantiate UI-dependent controllers now that widgets (preview, etc.) exist
        self.paste_ctl = PasteController(self)
        self.tab_sync_ctl = TabSyncController(self)
        self.menu_ctl = MenuController(self)
        self._tab_sync_ctl = self.tab_sync_ctl

        self.btn_open.clicked.connect(self.on_open)
        self.btn_action_export.clicked.connect(self.export_ctl.on_action_export_clicked)
        self.btn_action_translate.clicked.connect(self.translation_ctl.on_action_translate_clicked)
        self.btn_theme.clicked.connect(self.theme_ctl.toggle_theme)
        self.btn_play_pause.clicked.connect(self.playback_ctl.toggle_play_pause)
        self.btn_stop.clicked.connect(self.playback_ctl.on_stop)
        self.btn_prev.clicked.connect(lambda: self.playback_ctl.jump_sentence(-1))
        self.btn_next.clicked.connect(lambda: self.playback_ctl.jump_sentence(1))
        self.slider.valueChanged.connect(self.playback_ctl.on_speed)
        self.slider.sliderReleased.connect(self.playback_ctl.on_speed_slider_released)
        self.vol_slider.valueChanged.connect(self.playback_ctl.on_volume)
        self.vol_slider.sliderReleased.connect(self.playback_ctl.on_volume_slider_released)
        self.chk_translate.toggled.connect(self.translation_ctl.on_translate_toggle)
        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)
        self.voice_combo.currentIndexChanged.connect(self._on_voice_changed)
        self.seek.sliderReleased.connect(self.playback_ctl.on_seek_released)
        self.seek.sliderMoved.connect(self.playback_ctl.on_seek_moved)
        self.preview.chunk_double_clicked.connect(self.playback_ctl.seek_to_chunk)
        self.preview.phrase_clicked.connect(self.playback_ctl.seek_to_phrase)
        self.preview.word_highlighted.connect(self.playback_ctl.on_karaoke_word_advanced)
        self.preview.currentChanged.connect(self.tab_sync_ctl.on_preview_tab_changed)
        self.preview.edit_attempted.connect(self._on_edit_attempted)
        self.preview.files_dropped.connect(self.document_ctl.on_files_dropped)

        # Keyboard shortcuts
        self.sc_space = QShortcut(QKeySequence(Qt.Key_Space), self)
        self.sc_space.activated.connect(self.playback_ctl.toggle_play_pause)
        self.sc_left = QShortcut(QKeySequence(Qt.Key_Left), self)
        self.sc_left.activated.connect(lambda: self.playback_ctl.jump_sentence(-1))
        self.sc_right = QShortcut(QKeySequence(Qt.Key_Right), self)
        self.sc_right.activated.connect(lambda: self.playback_ctl.jump_sentence(1))
        self.sc_plus = QShortcut(QKeySequence(Qt.Key_Plus), self)
        self.sc_plus.activated.connect(lambda: self.playback_ctl.adjust_speed(0.1))
        self.sc_equal = QShortcut(QKeySequence(Qt.Key_Equal), self)
        self.sc_equal.activated.connect(lambda: self.playback_ctl.adjust_speed(0.1))
        self.sc_minus = QShortcut(QKeySequence(Qt.Key_Minus), self)
        self.sc_minus.activated.connect(lambda: self.playback_ctl.adjust_speed(-0.1))
        self.sc_open = QShortcut(QKeySequence.Open, self)
        self.sc_open.activated.connect(self.on_open)
        self.sc_vol_up = QShortcut(QKeySequence("Ctrl+Up"), self)
        self.sc_vol_up.activated.connect(lambda: self.playback_ctl.adjust_volume(10))
        self.sc_vol_down = QShortcut(QKeySequence("Ctrl+Down"), self)
        self.sc_vol_down.activated.connect(lambda: self.playback_ctl.adjust_volume(-10))
        self.sc_clear_doc = QShortcut(QKeySequence("Ctrl+W"), self)
        self.sc_clear_doc.activated.connect(self.clear_document)
        self.sc_find = QShortcut(QKeySequence.Find, self)
        self.sc_find.activated.connect(self._on_action_find)

        self.preview.font_size_changed.connect(self._on_font_size_changed)

        self._apply_role_fonts()
        self._load_user_preferences()
        self.menu_ctl.setup_menu_bar()
        self._refresh_voices()
        self._refresh()
        self._reset_action_buttons()

        from readgoblin.ui.voice_manager_dialog import get_voice_download_manager
        get_voice_download_manager().download_completed.connect(self._on_voice_download_completed)
        from readgoblin.ui.translation_download import get_translation_download_manager
        get_translation_download_manager().finished.connect(self._on_translation_download_finished)

        self.theme_ctl.apply_theme(self.is_dark_theme)

        # Defer first-run setup wizard check so the main window paints smoothly first
        self._first_run_timer = QTimer(self)
        self._first_run_timer.setSingleShot(True)
        self._first_run_timer.timeout.connect(self._check_first_run_setup)
        if not self.skip_first_run_check and not self._testing_mode:
            self._first_run_timer.start(250)

    @property
    def volume(self) -> float:
        return self.playback_ctl.volume

    @volume.setter
    def volume(self, val: float) -> None:
        self.playback_ctl.volume = val

    @property
    def worker(self) -> SpeakWorker | None:
        return self.playback_ctl.worker

    @worker.setter
    def worker(self, val: SpeakWorker | None) -> None:
        self.playback_ctl.worker = val

    @property
    def export_worker(self) -> ExportAudioWorker | None:
        return self.export_ctl.worker

    @export_worker.setter
    def export_worker(self, worker: ExportAudioWorker | None) -> None:
        self.export_ctl.worker = worker

    @property
    def translate_worker(self) -> Any:
        return self.translation_ctl.worker

    @translate_worker.setter
    def translate_worker(self, worker: Any) -> None:
        self.translation_ctl.worker = worker

    @property
    def load_worker(self) -> ExtractWorker | None:
        return self.document_ctl.load_worker

    @load_worker.setter
    def load_worker(self, worker: ExtractWorker | None) -> None:
        self.document_ctl.load_worker = worker

    @property
    def _is_file_document(self) -> bool:
        return self.paste_ctl.is_file_document

    @_is_file_document.setter
    def _is_file_document(self, val: bool) -> None:
        self.paste_ctl.is_file_document = val

    @property
    def _is_internal_text_update(self) -> bool:
        return self.paste_ctl.is_internal_text_update

    @_is_internal_text_update.setter
    def _is_internal_text_update(self, val: bool) -> None:
        self.paste_ctl.is_internal_text_update = val

    @property
    def _tab_auto_return_timer(self):
        return self.tab_sync_ctl.auto_return_timer

    @property
    def _playback_source_widget(self):
        return self.tab_sync_ctl.playback_source

    @_playback_source_widget.setter
    def _playback_source_widget(self, val):
        self.tab_sync_ctl.playback_source = val

    @property
    def _is_tab_syncing(self) -> bool:
        return self.tab_sync_ctl.is_syncing

    @_is_tab_syncing.setter
    def _is_tab_syncing(self, val: bool) -> None:
        self.tab_sync_ctl.is_syncing = val

    @property
    def active_phrase_idx(self) -> int:
        return self.playback_ctl.active_phrase_idx

    @active_phrase_idx.setter
    def active_phrase_idx(self, val: int) -> None:
        self.playback_ctl.active_phrase_idx = val

    @property
    def _current_phrase_start_time(self) -> float:
        return self.playback_ctl._current_phrase_start_time

    @_current_phrase_start_time.setter
    def _current_phrase_start_time(self, val: float) -> None:
        self.playback_ctl._current_phrase_start_time = val

    @property
    def _last_prev_action_time(self) -> float:
        return self.playback_ctl._last_prev_action_time

    @_last_prev_action_time.setter
    def _last_prev_action_time(self, val: float) -> None:
        self.playback_ctl._last_prev_action_time = val

    @property
    def _was_playing_before_translate(self) -> bool:
        return self.translation_ctl._was_playing_before_translate

    @_was_playing_before_translate.setter
    def _was_playing_before_translate(self, val: bool) -> None:
        self.translation_ctl._was_playing_before_translate = val

    @property
    def _paste_debounce_timer(self):
        return self.paste_ctl.debounce_timer

    @property
    def is_testing_environment(self) -> bool:
        """Return True if executing within a test framework or testing mode."""
        return self._testing_mode

    @is_testing_environment.setter
    def is_testing_environment(self, value: bool) -> None:
        self._testing_mode = bool(value)
        self.skip_first_run_check = bool(value)
        self.sync_load = bool(value)

    @property
    def testing_mode(self) -> bool:
        """Alias for is_testing_environment."""
        return self._testing_mode

    @testing_mode.setter
    def testing_mode(self, value: bool) -> None:
        self.is_testing_environment = bool(value)

    def _check_first_run_setup(self) -> None:
        """
        Check if the application is running without any local neural voices and prompt
        the user with the friendly first-run setup dialog in English.
        """
        try:
            if self.skip_first_run_check:
                return
            settings = app_settings()
            if settings.value("setup/skip_first_run_wizard", False, type=bool):
                return

            from readgoblin.app.factory_reset import SHOW_SETUP_KEY

            after_reset = settings.value(SHOW_SETUP_KEY, False, type=bool)
            if after_reset:
                settings.remove(SHOW_SETUP_KEY)  # shown once, whatever the user does in it
            else:
                from readgoblin.speech.voices import get_voices_dir, scan_onnx_dir, scan_piper_dir

                v_dir = get_voices_dir()
                piper_voices = scan_piper_dir(v_dir)
                sherpa_voices = scan_onnx_dir(v_dir)

                # If user already has at least one local available neural voice, do not interrupt
                if any(v.available for v in piper_voices + sherpa_voices):
                    return

            from readgoblin.ui.first_run_setup_dialog import FirstRunSetupDialog

            self._first_run_dlg = FirstRunSetupDialog(self)
            if self._first_run_dlg.exec():
                self._refresh_voices()
                self._refresh()
            # The wizard may have installed translation models, even when it was closed early.
            self._reset_action_buttons()
        except Exception as exc:
            logger.error("Failed to show first-run setup wizard: %s", exc)

    def _get_player_status_text(self) -> str:
        """
        Produce a human-friendly LCD badge label for the current player state.
        When document is loaded in ready state, shows the specific document type (e.g. 'PDF LOADED', 'TXT LOADED').
        """
        state = self.coord.state.state
        if getattr(self, "_piper_missing", False) and state in (AppState.IDLE, AppState.READY) and self.coord.extracted is None:
            return "PIPER MISSING"
        if state in (AppState.READY, AppState.IDLE) and self.coord.extracted is not None:
            if getattr(self, "_unsupported_alphabet", False) or (
                getattr(self.coord.extracted, "warnings", None)
                and any("unsupported alphabet" in w.lower() for w in self.coord.extracted.warnings)
            ):
                return "BAD ALPHABET"
            doc = getattr(self.coord.extracted, "document", None)
            fmt_str = ""
            if doc is not None:
                fmt = getattr(doc, "format", None)
                if fmt is not None:
                    fmt_str = getattr(fmt, "value", str(fmt))
                if not fmt_str and getattr(doc, "name", None):
                    fmt_str = Path(doc.name).suffix.lstrip(".")
            if fmt_str:
                return f"{fmt_str.upper()} LOADED"
            return "TEXT LOADED"
        return state.value.upper()

    def _refresh(self) -> None:
        """
        Refresh UI elements based on the coordinator's current state.

        Purpose:
            Keeps the status badge, play/pause button label, and style properties
            synchronized with the underlying playback state.

        Usage:
            self._refresh()
        """
        if not self._active_task or not self._lcd_show_task:
            self.lbl_status.setText(self._get_player_status_text())
        state = self.coord.state.state
        self.lbl_speed.setText(f"{self.coord.speed:.1f}x")
        if state == AppState.PLAYING:
            self.btn_play_pause.setText("PAUSE")
            if hasattr(self, "icon_pause") and not self.icon_pause.isNull():
                self.btn_play_pause.setIcon(self.icon_pause)
            self.btn_play_pause.setProperty("playing", True)
            self.seek.start_walking(1000)
        else:
            self.btn_play_pause.setText("PLAY")
            if hasattr(self, "icon_play") and not self.icon_play.isNull():
                self.btn_play_pause.setIcon(self.icon_play)
            self.btn_play_pause.setProperty("playing", False)
            self.seek.stop_walking()
        if self.btn_play_pause.style() is not None:
            self.btn_play_pause.style().unpolish(self.btn_play_pause)
            self.btn_play_pause.style().polish(self.btn_play_pause)

        if hasattr(self, "_is_file_document"):
            if self._is_file_document:
                self.preview.original_edit.setReadOnly(True)
                self.preview.original_edit.is_playing = False
            else:
                self.preview.original_edit.setReadOnly(False)
                self.preview.original_edit.is_playing = (state == AppState.PLAYING)

    def _repolish(self, widget: QWidget) -> None:
        """Force Qt to re-evaluate stylesheet rules (such as objectName changes) for a widget."""
        st = widget.style()
        if st is not None:
            st.unpolish(widget)
            st.polish(widget)
        widget.update()

    def _get_translation_direction(self) -> tuple[str, str]:
        """Determine source and target language codes based on translation mode and document language."""
        return self.translation_ctl.get_translation_direction()

    def _reset_action_buttons(self) -> None:
        """Reset tab corner action buttons to default state and styling."""
        if getattr(self, "export_worker", None) is not None:
            # Keep export cancel button and disabled translate state while export runs in background
            self.btn_action_export.setText("✕ Cancel Export")
            self.btn_action_export.setObjectName("btn_action_cancel")
            self.btn_action_export.setEnabled(True)
            self._repolish(self.btn_action_export)
            self.btn_action_translate.setEnabled(False)
            if hasattr(self, "action_translate_menu") and self.action_translate_menu is not None:
                self.action_translate_menu.setEnabled(False)
            if hasattr(self, "chk_translate") and self.chk_translate is not None:
                self.chk_translate.setEnabled(False)
            if hasattr(self, "action_export_menu") and self.action_export_menu is not None:
                self.action_export_menu.setText("✕ Cancel Audio Export")
                self.action_export_menu.setEnabled(True)
            return

        if getattr(self, "translate_worker", None) is not None:
            # Keep translate cancel button and disabled export state while translation runs
            self.btn_action_translate.setText("✕ Cancel Translate")
            self.btn_action_translate.setObjectName("btn_action_cancel")
            self.btn_action_translate.setEnabled(True)
            self._repolish(self.btn_action_translate)
            self.btn_action_export.setEnabled(False)
            if hasattr(self, "action_export_menu") and self.action_export_menu is not None:
                self.action_export_menu.setEnabled(False)
            return

        from readgoblin.translation.argos_translator import (
            ArgosTranslator,
            has_installed_translation_models,
        )

        has_any_models = has_installed_translation_models()
        if hasattr(self, "action_manage_trans_models") and self.action_manage_trans_models is not None:
            if has_any_models:
                self.action_manage_trans_models.setText("📦 &Manage Translation Models...")
            else:
                self.action_manage_trans_models.setText("📥 &Download Translation Models...")

        src_lang, tgt_lang = self._get_translation_direction()
        trans = ArgosTranslator(source_lang=src_lang, target_lang=tgt_lang)
        is_avail = trans.is_available()
        already_translated = bool(self.coord.extracted and self.coord.extracted.translated_text)

        self.btn_action_translate.setText(f"🌐 Translate {src_lang.upper()}→{tgt_lang.upper()}")
        self.btn_action_translate.setObjectName("btn_corner_action")

        can_translate = is_avail or already_translated
        self.btn_action_translate.setEnabled(can_translate)
        if hasattr(self, "chk_translate") and self.chk_translate is not None:
            self.chk_translate.setEnabled(can_translate)
        if not can_translate:
            self.btn_action_translate.setToolTip(
                "No translation model installed. Click 'Download Translation Models...' in the menu to install."
            )
        else:
            self.btn_action_translate.setToolTip("Translate document (Ctrl+T)")
        self._repolish(self.btn_action_translate)

        if hasattr(self, "action_translate_menu") and self.action_translate_menu is not None:
            self.action_translate_menu.setText("🌐 &Translate Document")
            self.action_translate_menu.setEnabled(can_translate)
            if not can_translate:
                self.action_translate_menu.setToolTip(
                    "No translation model installed. Download one from Translation menu."
                )
            else:
                self.action_translate_menu.setToolTip("Translate document (Ctrl+T)")

        self.btn_action_export.setText("💾 Export MP3")
        self.btn_action_export.setObjectName("btn_corner_action")
        self.btn_action_export.setEnabled(True)
        self._repolish(self.btn_action_export)
        if hasattr(self, "action_export_menu") and self.action_export_menu is not None:
            self.action_export_menu.setText("💾 &Export Audio (.mp3)...")
            self.action_export_menu.setEnabled(True)

    def _start_task_lcd(self, task_name: str, initial_text: str) -> None:
        """
        Initiate background task LCD display.
        Shows task status continuously without cycling to player state.
        """
        self._active_task = task_name
        self._task_status_text = initial_text
        self._lcd_show_task = True
        self._lcd_cycle_timer.stop()
        self.lbl_status.setText(self._task_status_text)

    def _update_task_lcd(self, text: str, force: bool = False) -> None:
        """Update current task status message on LCD display."""
        self._task_status_text = text
        if force:
            self._lcd_show_task = True
            self._lcd_cycle_timer.stop()
        if self._lcd_show_task:
            self.lbl_status.setText(self._task_status_text)
            self.lbl_status.update()

    def _update_lcd(self, text: str | None = None) -> None:
        """Compatibility helper to update LCD display with task status text."""
        if text is not None:
            self._update_task_lcd(text)
        elif getattr(self, "_task_status_text", None):
            self._update_task_lcd(self._task_status_text)

    def _flash_player_action(self, text: str | None = None, duration_ms: int = 2000) -> None:
        """
        Temporarily display player action (e.g. PLAYING, PAUSED, STOPPED) on LCD
        for duration_ms before returning to the active background task progress.
        """
        if not self._active_task:
            return
        if text is None:
            text = self._get_player_status_text()
        self._lcd_show_task = False
        self.lbl_status.setText(text)
        self._lcd_cycle_timer.stop()
        self._lcd_cycle_timer.start(duration_ms)

    def _on_lcd_cycle_tick(self) -> None:
        """
        Timer callback that fires after a temporary player action flash (2.0s).
        Returns the LCD to the active task status.
        """
        if not self._active_task:
            return
        self._lcd_show_task = True
        self.lbl_status.setText(self._task_status_text)

    def _stop_task_lcd(self) -> None:
        """Stop background task LCD display and return LCD to current player state."""
        self._active_task = None
        self._task_status_text = ""
        self._lcd_show_task = True
        self._lcd_cycle_timer.stop()
        self.lbl_status.setText(self._get_player_status_text())

    def _refresh_voices(self) -> None:
        """
        Scan available voice models and populate the voice selection dropdown.

        Purpose:
            Discovers Piper and Sherpa voice models from disk or fallback system voices
            and populates the combobox with voices matching the current language.

        Usage:
            self._refresh_voices()
        """
        from readgoblin.speech.piper_engine import piper_available

        all_piper = scan_piper_dir()
        self._piper_missing = bool(all_piper and not any(v.available for v in all_piper) and not piper_available())
        if self._piper_missing:
            self.voice_combo.setToolTip("PIPER ENGINE MISSING")
        else:
            self.voice_combo.setToolTip("")

        self.voices = [v for v in all_piper if v.available]
        self.voices += [v for v in list_all_voices(self.sherpa, self.fallback) if v.available]

        # Dynamically refresh languages in lang_combo while preserving selection
        current_lang = self.lang_combo.currentText()
        langs = supported_codes()
        for v in self.voices:
            if v.language and v.language not in langs and v.language.lower() != "all":
                langs.append(v.language)

        self.lang_combo.blockSignals(True)
        self.lang_combo.clear()
        for _code in langs:
            self.lang_combo.addItem(_code, _code)
        idx = self.lang_combo.findText(current_lang)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        else:
            self.lang_combo.setCurrentIndex(0)
        self.lang_combo.blockSignals(False)

        self._populate_voice_combo_for_current_language()

    def _populate_voice_combo_for_current_language(self) -> None:
        """
        Populate voice_combo with voices matching the currently selected language,
        or all available voices if 'All' is selected.
        """
        current_lang = self.lang_combo.currentText()
        if current_lang.lower() == "all":
            filtered = list(self.voices)
        else:
            filtered = [
                v for v in self.voices
                if v.language == current_lang
                or v.language.startswith(f"{current_lang}_")
                or v.language.startswith(f"{current_lang}-")
            ]

        raw_prev = self.voice_combo.currentData()
        prev_voice = raw_prev if hasattr(raw_prev, "id") and hasattr(raw_prev, "language") else None
        if prev_voice is not None and not (
            current_lang.lower() == "all"
            or prev_voice.language == current_lang
            or prev_voice.language.startswith(f"{current_lang}_")
            or prev_voice.language.startswith(f"{current_lang}-")
        ):
            prev_voice = None

        self.voice_combo.blockSignals(True)
        self.voice_combo.clear()

        if not filtered:
            self.voice_combo.addItem(f"no {current_lang} voices — check models", None)
            self.voice_combo.blockSignals(False)
            return

        selected_idx = 0
        settings = app_settings()
        saved_voice_id = str(settings.value(f"preferences/voice_{current_lang}", "")).strip()

        # If no saved preference, default to flagship voices (the bundled LJSpeech for English, Claude for Spanish)
        preferred_candidates: list[str] = []
        if current_lang.lower().startswith("en"):
            preferred_candidates = ["ljspeech-medium", "ljspeech"]  # the bundled voice; Lessac/Ryan are never preferred
        elif current_lang.lower().startswith("es"):
            preferred_candidates = ["claude-high", "claude", "ald-medium", "davefx-medium"]

        matched_pref_rank = 999
        for idx, v in enumerate(filtered):
            label = f"{v.name} [{v.language}]"
            self.voice_combo.addItem(label, v)
            if prev_voice is not None and v.id == prev_voice.id or prev_voice is None and saved_voice_id and v.id == saved_voice_id:
                selected_idx = idx
            elif not saved_voice_id and prev_voice is None and preferred_candidates:
                v_low = v.id.lower()
                for rank, cand in enumerate(preferred_candidates):
                    if cand in v_low and rank < matched_pref_rank:
                        selected_idx = idx
                        matched_pref_rank = rank
                        break

        self.voice_combo.setCurrentIndex(selected_idx)
        self.voice_combo.blockSignals(False)

    def _on_language_changed(self) -> None:
        """
        Handle user selection change in the language dropdown.

        Purpose:
            Updates the document's selected language in the coordinator and
            refreshes the voice dropdown to display only the voices for that language.

        Usage:
            Connected to lang_combo.currentIndexChanged signal.
        """
        lang = self.lang_combo.currentText()
        settings = app_settings()
        settings.setValue("preferences/last_language", lang)
        if self.coord.extracted is not None:
            import dataclasses

            self.coord.extracted = dataclasses.replace(
                self.coord.extracted,
                selected_language=lang,
            )
        self._populate_voice_combo_for_current_language()
        if getattr(self, "_is_tab_syncing", False):
            return
        if self.coord.state.state == AppState.PLAYING:
            if self.worker is not None:
                voice = self._current_voice()
                if voice is None or not voice.available:
                    voice = self._pick_available(lang)
                if voice is not None and voice.available:
                    phrase_idx = self.active_phrase_idx
                    word_idx = 0
                    if hasattr(self.preview, "get_current_word_index"):
                        word_idx = self.preview.get_current_word_index()
                    if word_idx == 0 and getattr(self.preview, "_last_word_idx", 0) > 0:
                        word_idx = self.preview._last_word_idx
                    self._stop_worker()
                    self._launch_worker(voice, start_phrase_idx=phrase_idx, start_word_idx=word_idx)
                    self._refresh()
                else:
                    self.on_pause()
            else:
                self.on_pause()

    def _current_voice(self):
        """Retrieve the currently active voice selection."""
        return self._playback_ctl.current_voice()

    def _pick_available(self, lang: str):
        """Pick an available voice model for the specified language."""
        return self._playback_ctl.pick_available(lang)

    def _engine_factory_for(self, voice, for_export: bool = False):
        """Create a zero-argument callable that initializes the appropriate TTS engine."""
        return self._playback_ctl.engine_factory_for(voice, for_export)

    def _setup_menu_bar(self) -> None:
        """Build and configure the main window menu bar via MenuController."""
        self.menu_ctl.setup_menu_bar()

    def _load_recent_files(self) -> list[str]:
        """Load stored recent document file paths via MenuController."""
        return self.menu_ctl.load_recent_files()

    def _save_recent_file(self, path: str | Path) -> None:
        """Add a valid document path to the recent files list via MenuController."""
        self.menu_ctl.save_recent_file(path)

    def _clear_recent_files(self) -> None:
        """Clear all stored recent document file paths via MenuController."""
        self.menu_ctl.clear_recent_files()

    def _rebuild_recent_menu(self) -> None:
        """Rebuild the Recent Documents submenu items via MenuController."""
        self.menu_ctl.rebuild_recent_menu()

    def _open_recent_path(self, path: str) -> None:
        """Open a document from the Recent Documents menu via MenuController."""
        self.menu_ctl.open_recent_path(path)

    def _load_user_preferences(self) -> None:
        """Load and apply persistent user settings from QSettings."""
        settings = app_settings()

        # 1. Theme (default: True = dark)
        self.theme_ctl.load_theme_preference()

        # 2. Volume (default: 100)
        try:
            val_vol = int(settings.value("preferences/volume", 100))
            val_vol = max(0, min(100, val_vol))
        except (ValueError, TypeError):
            val_vol = 100
        self.vol_slider.blockSignals(True)
        self.vol_slider.setValue(val_vol)
        self.vol_slider.blockSignals(False)
        self.volume = val_vol / 100.0
        self.lbl_volume.setText(f"{val_vol}%")
        try:
            from readgoblin.speech.audio import set_process_audio_volume

            set_process_audio_volume(self.volume)
        except Exception:
            pass

        # 3. Speed (default: 10 = 1.0x)
        try:
            val_spd = int(settings.value("preferences/speed", 10))
            val_spd = max(5, min(20, val_spd))
        except (ValueError, TypeError):
            val_spd = 10
        self.slider.blockSignals(True)
        self.slider.setValue(val_spd)
        self.slider.blockSignals(False)
        self.coord.set_speed(val_spd / 10.0)
        self.lbl_speed.setText(f"{val_spd / 10.0:.1f}x")

        # 4. Font Size (default: 13)
        try:
            val_font = int(settings.value("preferences/font_size", 13))
            val_font = max(8, min(28, val_font))
        except (ValueError, TypeError):
            val_font = 13
        self.preview.set_font_size(val_font)

        # 5. Language filter (default on first run: the system's language when it has voices, else English)
        last_lang = str(settings.value("preferences/last_language", "") or "").strip() or (
            system_secondary_language() or "en"
        )
        all_langs = [self.lang_combo.itemText(i) for i in range(self.lang_combo.count())]
        if last_lang in all_langs:
            self.lang_combo.blockSignals(True)
            self.lang_combo.setCurrentText(last_lang)
            self.lang_combo.blockSignals(False)

    def _save_user_preferences(self) -> None:
        """Persist current UI settings to QSettings."""
        settings = app_settings()
        settings.setValue("preferences/is_dark_theme", self.is_dark_theme)
        settings.setValue("preferences/volume", self.vol_slider.value())
        settings.setValue("preferences/speed", self.slider.value())
        settings.setValue("preferences/font_size", self.preview.get_font_size())
        current_lang = self.lang_combo.currentText()
        settings.setValue("preferences/last_language", current_lang)
        voice = self.voice_combo.currentData()
        if voice is not None and getattr(voice, "id", None):
            settings.setValue(f"preferences/voice_{current_lang}", voice.id)

    def _on_font_size_changed(self, size: int) -> None:
        """Persist font size change to QSettings."""
        settings = app_settings()
        settings.setValue("preferences/font_size", size)

    def _open_voices_folder(self) -> None:
        """Open the local voice models directory in the Windows file explorer."""
        from readgoblin.speech.voices import get_voices_dir
        voices_dir = get_voices_dir()
        voices_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(voices_dir)))

    def _open_voice_manager(self) -> None:
        """Open the Voice Manager & Downloader dialog via MenuController."""
        self.menu_ctl.open_voice_manager()

    def _on_translation_download_finished(self, from_code: str, to_code: str, success: bool, error: str) -> None:
        """A translation model finished downloading in the background (the manager window may be closed)."""
        from readgoblin.ui.translation_download import CANCELLED

        self.translation_ctl.on_translation_models_updated()
        if error == CANCELLED or self._active_task is not None:
            return
        self._start_task_lcd("model_download", "MODEL INSTALLED" if success else "DOWNLOAD FAILED")
        QTimer.singleShot(3500, lambda: self._stop_task_lcd() if self._active_task == "model_download" else None)

    def _on_voice_download_completed(self, voice_id: str, success: bool, error_message: str) -> None:
        """Handle background voice model download completion."""
        if success:
            self._refresh_voices()
            # If currently playing or paused, keep the current voice and speech synthesis intact
            is_active_playback = (
                self.coord.state.state in (AppState.PLAYING, AppState.PAUSED)
                or self.worker is not None
            )
            if not is_active_playback:
                # If the downloaded voice is found, make sure it is visible and selected when idle
                target_voice = next((v for v in self.voices if voice_id in v.id or Path(v.id).stem == voice_id), None)
                if target_voice is not None:
                    current_lang = self.lang_combo.currentText()
                    if (
                        current_lang.lower() != "all"
                        and target_voice.language != current_lang
                        and not target_voice.language.startswith(f"{current_lang}_")
                    ):
                        idx = self.lang_combo.findText(target_voice.language)
                        if idx >= 0:
                            self.lang_combo.setCurrentIndex(idx)

                    for i in range(self.voice_combo.count()):
                        v_data = self.voice_combo.itemData(i)
                        if v_data is not None and (v_data.id == target_voice.id or voice_id in v_data.id):
                            self.voice_combo.setCurrentIndex(i)
                            break

            if self._active_task is None:
                self._start_task_lcd("voice_download", "VOICE INSTALLED")
                QTimer.singleShot(3500, lambda: self._stop_task_lcd() if self._active_task == "voice_download" else None)
        else:
            if self._active_task is None and error_message != "Download cancelled by user.":
                self._start_task_lcd("voice_download", "DOWNLOAD FAILED")
                QTimer.singleShot(3500, lambda: self._stop_task_lcd() if self._active_task == "voice_download" else None)

    def _show_shortcuts_dialog(self) -> None:
        """Display a reference dialog summarizing application keyboard shortcuts via MenuController."""
        self.menu_ctl.show_shortcuts_dialog()

    def _show_about_dialog(self) -> None:
        """Display the About dialog via MenuController."""
        self.menu_ctl.show_about_dialog()

    def _apply_role_fonts(self) -> None:
        """
        Assign bundled Forge fonts by role and the letter spacing QSS cannot express.

        Family and size come from the stylesheet; this sets the base QFont so the
        letter spacing survives stylesheet re-polish on theme switches.
        """
        def spaced(widget: QWidget, role: str, percent: float, bold: bool = True) -> None:
            font = QFont(font_family(role))
            font.setBold(bold)
            font.setLetterSpacing(QFont.PercentageSpacing, percent)
            widget.setFont(font)

        spaced(self.lbl_app_title, "brand", 106.0)
        for lbl in (self.lbl_pos_title, self.lbl_vol_title, self.lbl_lang_title,
                    self.lbl_voice_title, self.lbl_speed_title):
            spaced(lbl, "ui", 106.0)
        spaced(self.preview.tabBar(), "ui", 104.0, bold=False)

    def _find_resource(self, relative_subpath: str) -> Path | None:
        """
        Resolve a relative resource path dynamically without hardcoding absolute paths.

        Supports development from repository root, installed package layout, or PyInstaller frozen bundle.
        """
        # 1. PyInstaller frozen bundle (_MEIPASS)
        if hasattr(sys, "_MEIPASS"):
            p = Path(sys._MEIPASS) / relative_subpath
            if p.exists():
                return p
        # 1b. Frozen exe directory
        if getattr(sys, "frozen", False):
            p = Path(sys.executable).resolve().parent / relative_subpath
            if p.exists():
                return p
        # 2. Repo root (parents[3] from src/readgoblin/ui/main_window.py)
        repo_root = Path(__file__).resolve().parents[3]
        p = repo_root / relative_subpath
        if p.exists():
            return p
        # 3. Source tree fallback (parents[2])
        p = Path(__file__).resolve().parents[2] / relative_subpath
        if p.exists():
            return p
        # 4. Current working directory fallback
        p = Path.cwd() / relative_subpath
        if p.exists():
            return p
        return None

    @property
    def is_dark_theme(self) -> bool:
        """Return True if Dark Mode is active, False for Light Mode."""
        return self.theme_ctl.is_dark

    @is_dark_theme.setter
    def is_dark_theme(self, val: bool) -> None:
        self.theme_ctl.is_dark = val

    def toggle_theme(self) -> None:
        """Toggle between dark and light UI themes via ThemeController."""
        self.theme_ctl.toggle_theme()

    @property
    def _mascot_normal_path(self) -> Path | None:
        return self.mascot_ctl._mascot_normal_path

    @property
    def _mascot_flare_path(self) -> Path | None:
        return self.mascot_ctl._mascot_flare_path

    @property
    def _mascot_wink_path(self) -> Path | None:
        return self.mascot_ctl._mascot_wink_path

    @property
    def _flare_sound_path(self) -> Path | None:
        return self.mascot_ctl._flare_sound_path

    @property
    def _wink_sound_path(self) -> Path | None:
        return self.mascot_ctl._wink_sound_path

    @property
    def _pending_mascot_action(self) -> str:
        return self.mascot_ctl._pending_mascot_action

    @_pending_mascot_action.setter
    def _pending_mascot_action(self, val: str) -> None:
        self.mascot_ctl._pending_mascot_action = val

    @property
    def _mascot_click_timer(self) -> QTimer:
        return self.mascot_ctl.click_timer

    @property
    def _mascot_revert_timer(self) -> QTimer:
        return self.mascot_ctl.revert_timer

    def _on_mascot_pressed(self, event) -> None:
        self.mascot_ctl.on_mascot_pressed(event)

    def _on_title_pressed(self, event) -> None:
        self.mascot_ctl.on_title_pressed(event)

    def _on_mascot_double_click(self, event) -> None:
        self.mascot_ctl.on_mascot_double_click(event)

    def _on_mascot_single_click(self) -> None:
        self.mascot_ctl.on_mascot_single_click()

    def _revert_mascot_icon(self) -> None:
        self.mascot_ctl.revert_mascot_icon()

    def _play_sound(self, sound_path: Path | None) -> None:
        self.mascot_ctl.play_sound(sound_path)

    def _play_wink_sound(self) -> None:
        self._play_sound(self._wink_sound_path)

    def _open_github_repo(self) -> None:
        """Open the ReadGoblin repository on GitHub in the default browser."""
        QDesktopServices.openUrl(QUrl("https://github.com/wallacejay/ReadGoblin"))

    def _toggle_plain_text_tab(self, checked: bool) -> None:
        """
        Toggle visibility of the plain text ('Texto Plano (Lectura)') tab in the preview widget.

        Args:
            checked: True to show the plain text tab, False to hide it.
        """
        self.preview.set_plain_text_tab_visible(checked)
        if hasattr(self, "action_show_plain_text") and self.action_show_plain_text is not None:
            if self.action_show_plain_text.isChecked() != checked:
                self.action_show_plain_text.blockSignals(True)
                self.action_show_plain_text.setChecked(checked)
                self.action_show_plain_text.blockSignals(False)

    def _on_action_find(self) -> None:
        """
        Open and focus the document search bar overlay.

        Purpose:
            Provides a case/accent-insensitive search bar for finding terms across the active document.

        Usage:
            Triggered by Ctrl+F shortcut or Edit -> Find in Document menu action.
        """
        self.preview.show_search()

    def _confirm_cancel_active_task(self, action_description: str = "opening a new document") -> bool:
        """Check if an active export/translation/load task is running and prompt user."""
        return self.document_ctl.confirm_cancel_active_task(action_description)

    def on_open(self) -> None:
        """Open a file chooser dialog and load the selected document into ReadGoblin."""
        self.document_ctl.on_open()

    def _on_files_dropped(self, paths: list[str]) -> None:
        """Handle drag-and-drop of documents onto the preview area."""
        self.document_ctl.on_files_dropped(paths)

    def open_path(self, path: str, sync: bool = False) -> None:
        """Open and parse a document file from the specified path."""
        self.document_ctl.open_path(path, sync=sync)

    def _on_edit_attempted(self, event: object) -> None:
        """Pause speech playback and make editor editable when user attempts to edit during playback."""
        if getattr(self, "_is_file_document", False):
            return
        if self.coord.state.state == AppState.PLAYING:
            self.on_pause()

    def _on_original_text_changed(self) -> None:
        """Handle user typing or pasting text into the Original tab."""
        self.paste_ctl.on_original_text_changed()

    def _split_pasted_paragraphs(self, text: str) -> list[str]:
        """
        Split raw pasted or typed text into natural paragraph chunks for speech synthesis.
        """
        return self.paste_ctl.split_pasted_paragraphs(text)

    def _process_pasted_text(self) -> None:
        """
        Process raw pasted or typed text into an ExtractedDocument with detected language.
        """
        self.paste_ctl.process_pasted_text()

    def clear_document(self) -> None:
        """Clear the active document or pasted text and reset the Original tab to editable."""
        self.document_ctl.clear_document()

    def _toggle_play_pause(self) -> None:
        """Toggle between playing and paused states."""
        self._playback_ctl.toggle_play_pause()

    def _jump_chunk(self, delta: int) -> None:
        """Jump backward or forward by a given number of paragraphs/chunks."""
        self._playback_ctl.jump_chunk(delta)

    def _jump_sentence(self, delta: int) -> None:
        """Jump backward or forward by a sentence, crossing paragraph boundaries if needed."""
        self._playback_ctl.jump_sentence(delta)

    def _adjust_speed(self, delta: float) -> None:
        """Adjust current reading speed by a delta step and update the speed slider."""
        self._playback_ctl.adjust_speed(delta)

    def _on_action_translate_clicked(self) -> None:
        """Handle clicking the corner Translate button."""
        self.translation_ctl.on_action_translate_clicked()

    def _cancel_translate(self) -> None:
        """Cancel active translation worker and restore UI controls and LCD display."""
        self.translation_ctl.cancel_translate()

    def _open_translation_manager(self) -> None:
        """Open the Translation Model Manager dialog."""
        self.translation_ctl.open_translation_manager()

    def _on_translation_models_updated(self) -> None:
        """Update translation toggle availability and manage action labels after models update."""
        self.translation_ctl.on_translation_models_updated()

    def _prompt_download_translation_model(self) -> None:
        """Open the Translation Model Manager dialog."""
        self.translation_ctl.prompt_download_translation_model()

    def on_translate_toggle(self, checked: bool) -> None:
        """Handle toggling offline machine translation (English -> Spanish)."""
        self.translation_ctl.on_translate_toggle(checked)

    def _on_translate_progress(self, current: int, total: int) -> None:
        """Handle progress updates from the translation worker thread."""
        self.translation_ctl.on_translate_progress(current, total)

    def _stop_translate_worker(self) -> None:
        """Request cancellation and wait for any running translation worker thread."""
        self.translation_ctl.stop_translate_worker()
        self.translation_ctl.stop_dl_worker()

    def _on_translated(self, translated: str) -> None:
        """Handle successful completion of background translation."""
        self.translation_ctl.on_translated(translated)

    def _on_translate_failed(self, message: str) -> None:
        """Handle failure in the translation worker thread."""
        self.translation_ctl.on_translate_failed(message)

    def _wire_worker(self, w) -> None:
        """Connect signals from a SpeakWorker thread to handler slots."""
        self._playback_ctl.wire_worker(w)

    def _unwire_worker(self, w) -> None:
        """Disconnect all signal connections from a SpeakWorker thread safely."""
        self._playback_ctl.unwire_worker(w)

    def _on_chunk_started(self, index: int, chunk_text: str) -> None:
        """Handle notification that synthesis has begun for a chunk/paragraph."""
        self._playback_ctl.on_chunk_started(index, chunk_text)

    def _on_phrase_started(self, *args) -> None:
        """Handle phrase and word playback timing events from the speech worker."""
        self._playback_ctl.on_phrase_started(*args)

    def _on_karaoke_word_advanced(self, word_idx: int, total_words: int) -> None:
        """Handle progressive word highlight advance from karaoke timer to update seek position smoothly."""
        self._playback_ctl.on_karaoke_word_advanced(word_idx, total_words)

    def _on_preview_user_interacted(self) -> None:
        """Reset auto-return timer if user is actively interacting with a non-playback tab."""
        self.tab_sync_ctl.on_preview_user_interacted()

    def _on_tab_auto_return_timeout(self) -> None:
        """
        Handle auto-return timer timeout: if audio is still playing in another tab
        and user has been idle on the current tab, smoothly switch back to the playing tab.
        """
        self.tab_sync_ctl.on_tab_auto_return_timeout()

    def _on_preview_tab_changed(self, index: int) -> None:
        """
        Handle tab switching in the document preview widget.
        """
        self.tab_sync_ctl.on_preview_tab_changed(index)

    def _launch_worker(self, voice, start_phrase_idx: int = 0, start_word_idx: int = 0) -> bool:
        """Instantiate, wire, and start a background SpeakWorker thread."""
        return self._playback_ctl.launch_worker(voice, start_phrase_idx, start_word_idx)

    def on_start(self) -> None:
        """Begin speech playback from the current position."""
        self._playback_ctl.on_start()

    def _stop_worker(self, timeout_ms: int = 200, clear_visual: bool = True) -> None:
        """Request cancellation of active speech worker and safely disconnect it."""
        self._playback_ctl.stop_worker(timeout_ms, clear_visual)

    def _retire_worker(self, w) -> None:
        """Safely register an un-joined background worker so it stays alive until done."""
        self._playback_ctl.retire_worker(w)

    def _retire_done(self, w) -> None:
        """Clean up reference to a retired worker once it has finished terminating."""
        self._playback_ctl.retire_done(w)

    def _on_chunk_done(self, index: int) -> None:
        """Advance coordinator position and update seek UI when a chunk finishes speaking."""
        self._playback_ctl.on_chunk_done(index)

    def _on_skipped(self, indices: list) -> None:
        """Record chunk indices skipped by the synthesis worker."""
        self._playback_ctl.on_skipped(indices)

    def _on_finished(self) -> None:
        """Handle playback completion of the entire document."""
        self._playback_ctl.on_finished()

    def _refresh_seek(self) -> None:
        """Synchronize seek slider range, sections, and current value with document state."""
        self._playback_ctl.refresh_seek()

    def _update_seek_label(self) -> None:
        """Format and update the seek position label showing percentage."""
        self._playback_ctl.update_seek_label()

    def _on_seek_moved(self, value: int) -> None:
        """Update seek percentage and label while the user is actively dragging the slider."""
        self._playback_ctl.on_seek_moved(value)

    def _on_seek_released(self) -> None:
        """Seek to chunk and phrase position corresponding to slider value upon mouse release."""
        self._playback_ctl.on_seek_released()

    def _on_voice_changed(self) -> None:
        """Restart playback with the newly selected voice if currently playing."""
        self._playback_ctl.on_voice_changed()

    def _on_worker_failed(self, message: str) -> None:
        """Handle speech worker failure."""
        self._playback_ctl.on_worker_failed(message)

    def on_pause(self) -> None:
        """Pause speech playback."""
        self._playback_ctl.on_pause()

    def on_resume(self) -> None:
        """Resume speech playback from the paused word and phrase."""
        self._playback_ctl.on_resume()

    def on_stop(self) -> None:
        """Stop speech playback and reset position to start of document."""
        self._playback_ctl.on_stop()

    def on_speed(self, v: int) -> None:
        """Handle user adjustment of playback speed slider."""
        self._playback_ctl.on_speed(v)

    def _on_speed_slider_released(self) -> None:
        """Handle speed slider release with immediate live playback update at new speed."""
        self._playback_ctl.on_speed_slider_released()

    def _apply_live_speed(self) -> None:
        """Apply speed change live to the coordinator and running worker smoothly."""
        self._playback_ctl.apply_live_speed()

    def on_volume(self, val: int) -> None:
        """Handle user adjustment of volume slider."""
        self._playback_ctl.on_volume(val)

    def _on_volume_slider_released(self) -> None:
        """Save volume preference when user releases the slider."""
        self._playback_ctl.on_volume_slider_released()

    def _adjust_volume(self, delta: int) -> None:
        """Adjust volume by delta percentage points via keyboard shortcut."""
        self._playback_ctl.adjust_volume(delta)

    def seek_to_chunk(self, chunk_idx: int, phrase_idx: int = 0) -> None:
        """Seek to a specific chunk/paragraph and phrase."""
        self._playback_ctl.seek_to_chunk(chunk_idx, phrase_idx)

    def seek_to_phrase(self, chunk_idx: int, phrase_idx: int = 0, word_idx: int = 0) -> None:
        """Seek playback to an exact chunk, sentence, and word position."""
        self._playback_ctl.seek_to_phrase(chunk_idx, phrase_idx, word_idx)

    def _on_cancel_task_clicked(self) -> None:
        """Handle clicking the header Cancel button."""
        if getattr(self, "load_worker", None) is not None:
            self._cancel_load()
        elif self.export_worker is not None:
            self.export_ctl.cancel_export(notify=True)
        elif self.translate_worker is not None:
            self._cancel_translate()

    def _cancel_load(self) -> None:
        """Cancel active document extraction worker and restore buttons and LCD display."""
        self.document_ctl.cancel_load()

    def _on_action_export_clicked(self) -> None:
        """Handle clicking the corner Export button."""
        self.export_ctl.on_action_export_clicked()

    def _cancel_export(self) -> None:
        """Cancel active audio export worker and restore buttons and LCD display."""
        self.export_ctl.cancel_export()

    def on_export_audio(self) -> None:
        """Export document audio (original or translated) to an MP3 file non-modally."""
        self.export_ctl.export_audio()

    def closeEvent(self, event) -> None:
        """
        Handle window close event for clean shutdown.

        Purpose:
            Stops all active/retired worker threads, cancels background translation,
            restores system playback volume, and closes the window.

        Usage:
            Invoked automatically by Qt when the window is closed.

        Args:
            event: QCloseEvent instance.
        """
        try:
            import logging
            logging.getLogger("readgoblin").info("Application close requested. Cleaning up background tasks.")
        except Exception:
            pass
        try:
            if hasattr(self, "_first_run_timer") and self._first_run_timer.isActive():
                self._first_run_timer.stop()
            if getattr(self, "_first_run_dlg", None) is not None:
                self._first_run_dlg.reject()
        except Exception:
            pass
        try:
            # After a factory reset of the settings, closing must not write the old preferences back.
            if not getattr(self, "_skip_save_preferences", False):
                self._save_user_preferences()
        except Exception:
            pass
        self._stop_worker(timeout_ms=1000)
        self._playback_ctl.worker_manager.shutdown_all(timeout_ms=500)
        if getattr(self, "load_worker", None) is not None:
            self._cancel_load()
        self._stop_translate_worker()
        if hasattr(self, "_translation_ctl"):
            self._translation_ctl.stop_dl_worker(timeout_ms=500)
        if self.export_worker is not None:
            try:
                self.export_worker.request_stop()
                if not self.export_worker.wait(1000):
                    if hasattr(self.export_worker, "force_shutdown_engine"):
                        self.export_worker.force_shutdown_engine()
                    self.export_worker.wait(500)
            except Exception:
                pass
        self._stop_task_lcd()
        try:
            from readgoblin.ui.voice_manager_dialog import get_voice_download_manager

            get_voice_download_manager().cancel_all(timeout_ms=1000)
        except Exception:
            pass
        try:
            from readgoblin.ui.translation_download import get_translation_download_manager

            get_translation_download_manager().shutdown(timeout_ms=1000)
        except Exception:
            pass
        try:
            from readgoblin.speech.audio import restore_playback_volume

            restore_playback_volume()
        except Exception:
            pass
        super().closeEvent(event)


def _qt_message_filter(mode, context, message: str) -> None:
    """Filter out harmless cosmetic Qt C++ internal warnings (such as point size <= 0, DirectWrite, or thread teardown timer warnings)."""
    if (
        "Point size <= 0" in message
        or "CreateFontFaceFromHDC" in message
        or "DirectWrite" in message
        or "QBasicTimer" in message
    ):
        return
    import logging

    from PySide6.QtCore import QtMsgType

    if mode in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
        try:
            logging.getLogger("qt").warning(message)
        except Exception:
            sys.stderr.write(f"{message}\n")


def run() -> int:
    """
    Launch the ReadGoblin desktop graphical application.

    Purpose:
        Initializes the Qt QApplication, instantiates the MainWindow,
        displays it, and executes the Qt event loop.

    Usage:
        exit_code = run()

    Returns:
        int: Application exit code returned by Qt.
    """
    import logging

    from readgoblin.app.logging_config import install_exception_handler, setup_logging

    setup_logging()
    install_exception_handler(show_dialog=True)

    logger = logging.getLogger("readgoblin")
    logger.info("Starting ReadGoblin (platform=%s, python=%s)", sys.platform, sys.version.split()[0])

    try:
        from PySide6.QtCore import qInstallMessageHandler
        qInstallMessageHandler(_qt_message_filter)
        app = QApplication.instance() or QApplication([])
    except ImportError as e:
        logger.critical("PySide6 not installed: %s", e)
        print(f"PySide6 not installed: {e}", file=sys.stderr)
        return 1
    from readgoblin.app.fonts import load_bundled_fonts

    load_bundled_fonts()
    w = MainWindow(testing_mode=False)
    w.show()
    exit_code = app.exec()
    logger.info("ReadGoblin exited with code %s", exit_code)
    return exit_code
