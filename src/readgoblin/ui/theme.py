"""
Forge theme stylesheet for ReadGoblin (dark and light).

The stylesheet is generated from a single QSS template filled with the
tokens of the active theme (see theme_tokens.py), so both themes share
every rule and no color is written by hand outside the token tables.
"""

from __future__ import annotations

from pathlib import Path
from string import Template

from PySide6.QtGui import QColor

from readgoblin.app.fonts import font_family
from readgoblin.app.paths import find_resource
from readgoblin.ui.theme_tokens import DARK, LIGHT, get_tokens, qcolor, qss

# Paragraph highlight used by the reading views (token: paraHl).
PARAGRAPH_HIGHLIGHT_DARK: QColor = qcolor(DARK["paraHl"])
PARAGRAPH_HIGHLIGHT_LIGHT: QColor = qcolor(LIGHT["paraHl"])
# Paragraph text color while highlighted (token: paraText).
PARAGRAPH_TEXT_DARK: QColor = qcolor(DARK["paraText"])
PARAGRAPH_TEXT_LIGHT: QColor = qcolor(LIGHT["paraText"])

# Gradient tokens rendered as radial gradients in QSS.
_RADIAL_KEYS = frozenset({"screwPlay", "screwStop"})


def _get_checkmark_url(is_dark: bool = True) -> str:
    """Resolve the URL or file path to the checkmark SVG icon."""
    import sys
    filename = "checkmark_dark.svg" if is_dark else "checkmark_light.svg"
    if hasattr(sys, "_MEIPASS"):
        for sub in ("resources/icons", "src/readgoblin/resources/icons"):
            p = Path(sys._MEIPASS) / sub / filename
            if p.exists():
                return p.as_posix()
    if getattr(sys, "frozen", False):
        exe_parent = Path(sys.executable).resolve().parent
        p = exe_parent / "resources" / "icons" / filename
        if p.exists():
            return p.as_posix()
    here = Path(__file__).resolve()
    for parent in here.parents:
        p = parent / "resources" / "icons" / filename
        if p.exists():
            return p.as_posix()
        p2 = parent / "src" / "readgoblin" / "resources" / "icons" / filename
        if p2.exists():
            return p2.as_posix()
    return f"resources/icons/{filename}"


def _get_combobox_arrow_url(is_dark: bool = True) -> str:
    """Resolve the URL or file path to the sleek combobox downward arrow SVG icon."""
    import sys
    filename = "combobox_arrow.svg" if is_dark else "combobox_arrow_dark.svg"
    if hasattr(sys, "_MEIPASS"):
        for sub in ("resources/icons", "src/readgoblin/resources/icons"):
            p = Path(sys._MEIPASS) / sub / filename
            if p.exists():
                return p.as_posix()
    if getattr(sys, "frozen", False):
        exe_parent = Path(sys.executable).resolve().parent
        p = exe_parent / "resources" / "icons" / filename
        if p.exists():
            return p.as_posix()
    here = Path(__file__).resolve()
    for parent in here.parents:
        p = parent / "resources" / "icons" / filename
        if p.exists():
            return p.as_posix()
        p2 = parent / "src" / "readgoblin" / "resources" / "icons" / filename
        if p2.exists():
            return p2.as_posix()
    return f"resources/icons/{filename}"


def _theme_image_url(filename: str) -> str:
    """Resolve a theme image in resources/theme for use in a QSS url()."""
    p = find_resource(f"resources/theme/{filename}")
    return p.as_posix() if p is not None else f"resources/theme/{filename}"


# Single QSS template for both themes. ${token} placeholders are filled from
# theme_tokens; ${f_*} are font families by role; ${u_*} are resource URLs.
QSS_TEMPLATE = Template(r"""
/* ---------- Base ---------- */
QWidget {
    color: ${text};
    font-family: "${f_ui}";
    font-size: 13px;
}
QMainWindow, QDialog, QMessageBox {
    background: ${panelBg};
}
QWidget#central_widget {
    background: ${chassisBg};
    border-top: 3px solid ${chassisHi};
    border-left: 3px solid ${chassisHi};
    border-right: 3px solid ${chassisLo};
    border-bottom: 3px solid ${chassisLo};
}
QLabel {
    color: ${text};
    background: transparent;
}
QMessageBox QLabel {
    color: ${text};
}
QScrollArea, QScrollArea > QWidget > QWidget, QStackedWidget {
    background: transparent;
}

/* ---------- Raised panels ---------- */
QFrame#header_deck, QFrame#controls_deck {
    background: ${panelBg};
    border-top: 2px solid ${panelHi};
    border-left: 2px solid ${panelHi};
    border-right: 6px solid ${panelLo};
    border-bottom: 6px solid ${panelLo};
}

/* ---------- Tooltips ---------- */
QToolTip {
    background-color: ${tooltipBg};
    color: ${tooltipText};
    border: 1px solid ${tooltipBorder};
    padding: 4px 8px;
    font-family: "${f_ui}";
    font-size: 12px;
}

/* ---------- Menu bar and menus ---------- */
QMenuBar {
    background: ${panelBg};
    color: ${menuText};
    border-bottom: 2px solid ${panelLo};
    padding: 2px 4px;
}
QMenuBar::item {
    background: transparent;
    padding: 4px 10px;
    margin: 1px 2px;
}
QMenuBar::item:selected {
    background-color: ${menuHoverBg};
    color: ${menuHoverText};
}
QMenuBar::item:pressed {
    background-color: ${menuHoverBg};
    color: ${menuHoverText};
}
QMenu {
    background: ${menuBg};
    color: ${menuText};
    border-top: 2px solid ${menuHi};
    border-left: 2px solid ${menuHi};
    border-right: 4px solid ${menuLo};
    border-bottom: 4px solid ${menuLo};
    padding: 4px;
    font-family: "${f_ui}";
    font-size: 14px;
}
QMenu::item {
    background: transparent;
    padding: 8px 28px 8px 12px;
    margin: 0px;
}
QMenu::item:selected {
    background-color: ${menuHoverBg};
    color: ${menuHoverText};
}
QMenu::item:disabled {
    background: transparent;
    color: ${menuDim};
}
QMenu::separator {
    height: 2px;
    margin: 4px 6px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 ${sepTop}, stop:0.5 ${sepTop}, stop:0.51 ${sepBottom}, stop:1 ${sepBottom});
}

/* ---------- Header ---------- */
QLabel#lbl_app_title {
    color: ${brandText};
    font-family: "${f_brand}";
    font-weight: bold;
    font-size: 18px;
}

QLabel#lbl_doc_name {
    color: ${docText};
    font-size: 14px;
    padding-left: 2px;
}

/* ---------- Reading area ---------- */
QTabWidget::pane {
    background-color: ${sheetColor};
    border-top: 5px solid ${sheetHi};
    border-left: 5px solid ${sheetHi};
    border-right: 2px solid ${sheetLo};
    border-bottom: 2px solid ${sheetLo};
    top: 0px;
}
QTabBar::tab {
    background: transparent;
    color: ${tabInactiveText};
    padding: 6px 14px;
    margin-right: 4px;
    border: none;
    font-family: "${f_ui}";
    font-size: 14px;
}
QTabBar::tab:selected {
    background-color: ${tabActiveBg};
    color: ${tabActiveText};
    font-weight: bold;
    padding: 6px 16px;
    border-top: 2px solid ${tabActiveHi};
    border-left: 2px solid ${tabActiveHi};
    border-right: 2px solid ${tabActiveLo};
}
QTabBar::tab:hover {
    color: ${tabHoverText};
}
QTextEdit {
    background-color: ${sheetBg};
    background-image: url("${u_dots}");
    color: ${sheetText};
    font-family: "${f_reading}";
    border-top: 5px solid ${sheetHi};
    border-left: 5px solid ${sheetHi};
    border-right: 2px solid ${sheetLo};
    border-bottom: 2px solid ${sheetLo};
    padding: 14px 18px;
    selection-background-color: ${sheetSelBg};
    selection-color: ${sheetSelText};
}
QTabWidget QTextEdit {
    border: none;
}

/* ---------- Buttons ---------- */
QPushButton {
    background: ${openBg};
    color: ${openText};
    border-top: 2px solid ${openHi};
    border-left: 2px solid ${openHi};
    border-right: 2px solid ${openLo};
    border-bottom: 2px solid ${openLo};
    border-radius: 2px;
    padding: 5px 14px;
    font-family: "${f_control}";
    font-weight: bold;
}
QPushButton:hover {
    background: ${openHoverBg};
}
QPushButton:pressed {
    background: ${openBg};
    border-top: 2px solid ${openLo};
    border-left: 2px solid ${openLo};
    border-right: 2px solid ${openHi};
    border-bottom: 2px solid ${openHi};
    padding-top: 6px;
    padding-bottom: 4px;
}
QPushButton:disabled {
    background: ${disabledBg};
    color: ${disabledText};
    border: 2px solid ${disabledBorder};
}
QPushButton#btn_theme {
    color: ${openText};
}
QPushButton#btn_theme:hover {
    color: ${openText};
}
QPushButton#btn_theme:pressed {
    color: ${openText};
}
QPushButton#btn_open {
    color: ${openText};
    font-size: 14px;
    padding: 9px 14px;
}
QPushButton#btn_open:hover {
    color: ${openText};
}
QPushButton#btn_open:pressed {
    color: ${openText};
    padding-top: 10px;
    padding-bottom: 8px;
}
QPushButton#btn_open:disabled {
    background: ${disabledBg};
    color: ${disabledText};
    border: 2px solid ${disabledBorder};
}
QPushButton#btn_menu {
    background: ${menuBtnBg};
    color: ${menuBtnText};
    border-top: 2px solid ${menuBtnHi};
    border-left: 2px solid ${menuBtnHi};
    border-right: 2px solid ${menuBtnLo};
    border-bottom: 2px solid ${menuBtnLo};
    font-size: 14px;
    padding: 9px 14px;
}
QPushButton#btn_menu:hover {
    background: ${menuBtnHoverBg};
}
QPushButton#btn_menu:pressed {
    background: ${menuBtnBg};
    border-top: 2px solid ${menuBtnLo};
    border-left: 2px solid ${menuBtnLo};
    border-right: 2px solid ${menuBtnHi};
    border-bottom: 2px solid ${menuBtnHi};
    padding-top: 10px;
    padding-bottom: 8px;
}
QPushButton#btn_clear_doc {
    background: ${clearBg};
    color: ${clearText};
    border-top: 1px solid ${clearHi};
    border-left: 1px solid ${clearHi};
    border-right: 1px solid ${clearLo};
    border-bottom: 1px solid ${clearLo};
    border-radius: 2px;
    padding: 2px 8px;
    font-size: 12px;
    font-weight: normal;
}
QPushButton#btn_clear_doc:hover {
    background: ${clearHoverBg};
}
QPushButton#btn_clear_doc:pressed {
    background: ${clearBg};
    border-top: 1px solid ${clearLo};
    border-left: 1px solid ${clearLo};
    border-right: 1px solid ${clearHi};
    border-bottom: 1px solid ${clearHi};
}
QPushButton::menu-indicator {
    width: 0px;
    image: none;
}

/* ---------- Spin boxes (same look as the combo boxes) ---------- */
QSpinBox {
    background: ${selectBg};
    color: ${selectText};
    font-family: "${f_mono}";
    font-size: 13px;
    border-top: 2px solid ${selectHi};
    border-left: 2px solid ${selectHi};
    border-right: 2px solid ${selectLo};
    border-bottom: 2px solid ${selectLo};
    border-radius: 2px;
    padding: 3px 8px 3px 10px;
}

/* ---------- Combo boxes ---------- */
QComboBox {
    background: ${selectBg};
    color: ${selectText};
    font-family: "${f_mono}";
    font-size: 13px;
    border-top: 2px solid ${selectHi};
    border-left: 2px solid ${selectHi};
    border-right: 2px solid ${selectLo};
    border-bottom: 2px solid ${selectLo};
    border-radius: 2px;
    padding: 3px 8px 3px 10px;
}
QComboBox:hover {
    border-right: 2px solid ${selectLo};
    border-bottom: 2px solid ${selectLo};
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 16px;
    border: none;
    background: transparent;
    margin-right: 4px;
}
QComboBox::down-arrow {
    image: url("${u_arrow}");
    width: 8px;
    height: 5px;
}
QComboBox QAbstractItemView {
    background: ${menuBg};
    color: ${selectText};
    font-family: "${f_mono}";
    font-size: 13px;
    border-top: 2px solid ${menuHi};
    border-left: 2px solid ${menuHi};
    border-right: 2px solid ${menuLo};
    border-bottom: 2px solid ${menuLo};
    selection-background-color: ${menuHoverBg};
    selection-color: ${menuHoverText};
    padding: 2px;
}

/* ---------- Line edits ---------- */
QLineEdit {
    background: ${checkBg};
    color: ${text};
    border-top: 2px solid ${selectHi};
    border-left: 2px solid ${selectHi};
    border-right: 2px solid ${selectLo};
    border-bottom: 2px solid ${selectLo};
    border-radius: 2px;
    padding: 3px 6px;
    selection-background-color: ${menuHoverBg};
    selection-color: ${menuHoverText};
}

/* ---------- Check boxes ---------- */
QCheckBox {
    color: ${text};
    font-weight: bold;
    spacing: 6px;
    background: transparent;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    background-color: ${checkBg};
    border: 1px solid ${checkBorder};
    border-radius: 2px;
}
QCheckBox::indicator:checked {
    background: ${seekFill};
    border: 1px solid ${seekBorder};
    image: url("${u_check}");
}
QCheckBox:disabled {
    color: ${disabledText};
}

/* ---------- Radio buttons (same colors as the check boxes, round) ---------- */
QRadioButton {
    color: ${text};
    font-weight: bold;
    spacing: 6px;
    background: transparent;
}
QRadioButton::indicator {
    width: 14px;
    height: 14px;
    background-color: ${checkBg};
    border: 1px solid ${checkBorder};
    border-radius: 7px;
}
QRadioButton::indicator:checked {
    background: ${seekFill};
    border: 1px solid ${seekBorder};
}

/* ---------- Option cards (export window) ---------- */
QFrame[role="option"] {
    border: 1px solid ${optionBorder};
    border-radius: 4px;
    margin: 1px;
    background: transparent;
}
QFrame[role="option"][selected="true"] {
    border: 2px solid ${optionSelectedBorder};
    margin: 0px;
}
QCheckBox::indicator:disabled {
    background-color: ${disabledBg};
    border: 1px solid ${disabledBorder};
}
QCheckBox::indicator:checked:disabled {
    background-color: ${disabledBg};
    border: 1px solid ${disabledBorder};
    image: url("${u_check}");
}

/* ---------- Sliders ---------- */
QSlider {
    background: transparent;
}
QSlider::groove:horizontal {
    height: 10px;
    background: ${grooveBg};
    border-top: 2px solid ${grooveHi};
    border-left: 2px solid ${grooveHi};
    border-right: 1px solid ${grooveLo};
    border-bottom: 1px solid ${grooveLo};
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: ${fill};
    margin: 3px 0px 3px 0px;
}
QSlider::handle:horizontal {
    image: url("${u_knob}");
    background: transparent;
    border: none;
    width: 12px;
    height: 18px;
    margin: -5px 0px;
}
QSlider::handle:horizontal:hover {
    image: url("${u_knob}");
}
QSlider#seek_slider::groove:horizontal {
    height: 16px;
}
QSlider#seek_slider::sub-page:horizontal {
    background: transparent;
    border: none;
}
QSlider#seek_slider::handle:horizontal {
    image: none;
    background: transparent;
    border: none;
    width: 26px;
    height: 26px;
    margin-top: -7px;
    margin-bottom: -7px;
}

/* ---------- Progress bars ---------- */
QProgressBar {
    background-color: ${lcdBg};
    color: ${lcdText};
    border-top: 2px solid ${lcdHi};
    border-left: 2px solid ${lcdHi};
    border-right: 2px solid ${lcdLo};
    border-bottom: 2px solid ${lcdLo};
    border-radius: 2px;
    text-align: center;
    font-family: "${f_lcd}";
    font-size: 16px;
}
QProgressBar::chunk {
    background: ${fill};
}

/* ---------- Scroll bars ---------- */
QScrollBar:vertical {
    background-color: ${scrollBg};
    width: 12px;
    margin: 0px;
    border: none;
}
QScrollBar::handle:vertical {
    background: ${scrollHandle};
    min-height: 24px;
    border-top: 1px solid ${knobHi};
    border-left: 1px solid ${knobHi};
    border-right: 1px solid ${knobLo};
    border-bottom: 1px solid ${knobLo};
}
QScrollBar::handle:vertical:hover {
    background: ${scrollHandleHover};
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background-color: ${scrollBg};
    height: 12px;
    margin: 0px;
    border: none;
}
QScrollBar::handle:horizontal {
    background: ${scrollHandle};
    min-width: 24px;
    border-top: 1px solid ${knobHi};
    border-left: 1px solid ${knobHi};
    border-right: 1px solid ${knobLo};
    border-bottom: 1px solid ${knobLo};
}
QScrollBar::handle:horizontal:hover {
    background: ${scrollHandleHover};
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}
QScrollBar::add-page, QScrollBar::sub-page {
    background: none;
}

/* ---------- Dialog roles (label role / button variant properties) ---------- */
QLabel[role="title"] { font-size: 16px; font-weight: bold; color: ${linkText}; }
QLabel[role="heading"] { font-size: 17px; font-weight: bold; }
QLabel[role="body"] { font-size: 13px; }
QLabel[role="strong"] { font-weight: bold; }
QLabel[role="hint"] { font-size: 12px; color: ${textDim}; }
QLabel[role="small"] { font-size: 11px; color: ${textDim}; }
QLabel[role="section"] { font-size: 11px; font-weight: bold; color: ${textDim}; margin-top: 4px; }
QLabel[role="bigicon"] { font-size: 34px; }
QLabel[role="ok"] { font-size: 11px; font-weight: bold; color: ${okText}; }
QLabel[role="error"] { font-size: 11px; font-weight: bold; color: ${errorText}; }
QLabel[role="progress"] { font-size: 12px; font-weight: bold; color: ${warnText}; }
QLabel[role="notice"] {
    color: ${warnText};
    background-color: ${warnBg};
    border: 1px solid ${warnBorder};
    border-radius: 4px;
    padding: 6px;
    font-size: 11px;
}
QLabel[role="card"] {
    background-color: ${cardBg};
    border: 1px solid ${cardBorder};
    border-radius: 6px;
    padding: 16px;
    font-size: 13px;
}
QLabel[role="statusbox"] {
    padding: 8px 12px;
    border-radius: 4px;
    background-color: ${neutralBg};
    border: 1px solid transparent;
    font-size: 12px;
    color: ${textDim};
}
QLabel[role="statusbox"][state="ok"] {
    background-color: ${okBg};
    border: 1px solid ${okBorder};
    color: ${okText};
    font-weight: bold;
}
QLabel[role="statusbox"][state="warn"] {
    background-color: ${warnBg};
    border: 1px solid ${warnBorder};
    color: ${warnText};
}
QLabel[role="statusbox"][state="error"] {
    background-color: ${errBg};
    border: 1px solid ${errBorder};
    color: ${errorText};
}
QLabel[role="statusbox"][state="info"] {
    background-color: ${noteBg};
    border: 1px solid ${noteBorder};
    color: ${linkInfo};
}
QCheckBox[role="small"] { font-size: 11px; font-weight: normal; color: ${textDim}; }
QCheckBox[role="body"] { font-size: 13px; }
QPushButton[variant="compact"] {
    padding: 2px 8px;
    min-height: 20px;
    max-height: 23px;
    font-size: 11px;
}
/* "Installing…" has a descender and, disabled, a 2 px border: without vertical padding the line fits. */
QPushButton[variant="compact"][installing="true"] {
    padding: 0px 8px;
}
QPushButton[variant="secondary"] {
    background: ${menuBtnBg};
    color: ${menuBtnText};
    border-top: 2px solid ${menuBtnHi};
    border-left: 2px solid ${menuBtnHi};
    border-right: 2px solid ${menuBtnLo};
    border-bottom: 2px solid ${menuBtnLo};
}
QPushButton[variant="secondary"]:hover { background: ${menuBtnHoverBg}; }
QPushButton[variant="danger"] {
    background: ${clearBg};
    color: ${clearText};
    border-top: 2px solid ${clearHi};
    border-left: 2px solid ${clearHi};
    border-right: 2px solid ${clearLo};
    border-bottom: 2px solid ${clearLo};
}
QPushButton[variant="danger"]:hover { background: ${clearHoverBg}; }
QPushButton[variant="danger"]:disabled {
    background: ${disabledBg};
    color: ${disabledText};
    border: 2px solid ${disabledBorder};
}
QPushButton[variant="pill-ok"], QPushButton[variant="pill-off"] {
    border-radius: 4px;
    font-size: 11px;
    padding: 2px 6px;
    background-color: ${neutralBg};
    color: ${textDim};
    border: 1px solid ${neutralBorder};
    font-weight: normal;
}
QPushButton[variant="pill-ok"] {
    background-color: ${okBg};
    color: ${okText};
    border: 1px solid ${okBorder};
    font-weight: bold;
}
QPushButton[variant="pill-ok"]:hover { background-color: ${okBorder}; }
QPushButton[variant="pill-off"]:hover { background-color: ${neutralBorder}; }
QPushButton[variant="icon-danger"], QPushButton[variant="icon-off"] {
    padding: 0px;
    margin: 0px;
    min-width: 20px;
    max-width: 20px;
    min-height: 20px;
    max-height: 20px;
    border-radius: 4px;
    font-size: 11px;
    font-weight: bold;
    color: ${errorText};
    background-color: ${errBg};
    border: 1px solid ${errBorder};
}
QPushButton[variant="icon-danger"]:hover {
    color: ${errHoverText};
    background-color: ${errHoverBg};
    border: 1px solid ${errHoverBorder};
}
QPushButton[variant="icon-danger"]:pressed { background-color: ${errPressBg}; }
QPushButton[variant="icon-off"] {
    color: ${disabledText};
    background-color: ${neutralBg};
    border: 1px solid ${neutralBorder};
}
QPushButton[variant="tint-danger"] {
    padding: 2px 6px;
    min-height: 20px;
    max-height: 23px;
    font-size: 11px;
    color: ${errorText};
    background-color: ${errBg};
    border: 1px solid ${errBorder};
    border-radius: 4px;
}
QPushButton[variant="tint-danger"]:hover {
    color: ${errHoverText};
    background-color: ${errHoverBg};
}

/* ---------- Search bar ---------- */
QWidget#search_bar_widget {
    background: ${panelBg};
    border-top: 2px solid ${panelHi};
    border-left: 2px solid ${panelHi};
    border-right: 2px solid ${panelLo};
    border-bottom: 2px solid ${panelLo};
    border-radius: 2px;
}
QLineEdit#edit_search_input { font-size: 13px; }
QLabel#lbl_search_counter {
    background: transparent;
    color: ${textDim};
    font-size: 11px;
    font-weight: bold;
    padding: 0 4px;
}
QToolButton#btn_search_nav {
    background: ${openBg};
    color: ${openText};
    border-top: 1px solid ${openHi};
    border-left: 1px solid ${openHi};
    border-right: 1px solid ${openLo};
    border-bottom: 1px solid ${openLo};
    border-radius: 2px;
    font-size: 11px;
    font-weight: bold;
}
QToolButton#btn_search_nav:hover { background: ${openHoverBg}; }
QToolButton#btn_search_nav:pressed {
    border-top: 1px solid ${openLo};
    border-left: 1px solid ${openLo};
    border-right: 1px solid ${openHi};
    border-bottom: 1px solid ${openHi};
}
QToolButton#btn_search_close {
    background: ${clearBg};
    color: ${clearText};
    border-top: 1px solid ${clearHi};
    border-left: 1px solid ${clearHi};
    border-right: 1px solid ${clearLo};
    border-bottom: 1px solid ${clearLo};
    border-radius: 2px;
    font-size: 11px;
    font-weight: bold;
}
QToolButton#btn_search_close:hover { background: ${clearHoverBg}; }
QToolButton#btn_search_close:pressed {
    border-top: 1px solid ${clearLo};
    border-left: 1px solid ${clearLo};
    border-right: 1px solid ${clearHi};
    border-bottom: 1px solid ${clearHi};
}

/* ---------- LCD readouts ---------- */
QFrame#lcd_frame {
    background-color: ${lcdBg};
    border-top: 2px solid ${lcdHi};
    border-left: 2px solid ${lcdHi};
    border-right: 2px solid ${lcdLo};
    border-bottom: 2px solid ${lcdLo};
    border-radius: 2px;
}
QLabel#lcd_display, QLabel#lcd_clock {
    background: transparent;
    color: ${lcdText};
}
QLabel#lcd_seek {
    background-color: ${lcdBg};
    color: ${lcdText};
    font-family: "${f_lcd}";
    font-size: 20px;
    border-top: 2px solid ${lcdHi};
    border-left: 2px solid ${lcdHi};
    border-right: 2px solid ${lcdLo};
    border-bottom: 2px solid ${lcdLo};
    border-radius: 1px;
    padding: 0px 4px;
    min-width: 66px;
    max-width: 66px;
    min-height: 26px;
}
QLabel#lcd_mini {
    background-color: ${lcdBg};
    color: ${lcdText};
    font-family: "${f_lcd}";
    font-size: 20px;
    border-top: 2px solid ${lcdHi};
    border-left: 2px solid ${lcdHi};
    border-right: 2px solid ${lcdLo};
    border-bottom: 2px solid ${lcdLo};
    border-radius: 1px;
    padding: 0px 6px;
    min-width: 56px;
    min-height: 26px;
}

/* ---------- Control labels ---------- */
QLabel#lbl_ctrl_pos,
QLabel#lbl_ctrl_vol,
QLabel#lbl_ctrl_lang,
QLabel#lbl_ctrl_voice,
QLabel#lbl_ctrl_speed,
QLabel#lbl_vol_title,
QLabel#lbl_speed_title,
QLabel#lbl_trans_mode_title {
    font-family: "${f_ui}";
    font-weight: bold;
    font-size: 13px;
    color: ${label};
}

/* ---------- Translation manager ---------- */
QLabel#lbl_trans_title {
    font-size: 16px;
    font-weight: bold;
    color: ${accentText};
}
QLabel#lbl_trans_subtitle {
    color: ${textDim};
    font-size: 12px;
}
QLabel#lbl_trans_mode_info {
    background: ${infoBg};
    border: 1px solid ${infoBorder};
    border-radius: 2px;
    padding: 6px 10px;
    color: ${infoText};
    font-size: 11px;
}

/* ---------- Transport ---------- */
QWidget#transport_panel {
    background: transparent;
    border: none;
}
QPushButton#btn_play_pause, QPushButton#btn_stop, QPushButton#btn_prev, QPushButton#btn_next {
    font-family: "${f_ui}";
    font-size: 15px;
    font-weight: bold;
    min-height: 46px;
    margin-top: 12px;
    border-radius: 2px;
}
QPushButton#btn_prev, QPushButton#btn_next {
    background: ${prevBg};
    color: ${prevText};
    border-top: 2px solid ${prevHi};
    border-left: 2px solid ${prevHi};
    border-right: 2px solid ${prevLo};
    border-bottom: 2px solid ${prevLo};
    padding: 6px 18px;
    min-width: 80px;
}
QPushButton#btn_prev:hover, QPushButton#btn_next:hover {
    background: ${prevHoverBg};
    color: ${prevText};
}
QPushButton#btn_prev:pressed, QPushButton#btn_next:pressed {
    background: ${prevBg};
    border-top: 2px solid ${prevLo};
    border-left: 2px solid ${prevLo};
    border-right: 2px solid ${prevHi};
    border-bottom: 2px solid ${prevHi};
    padding-top: 8px;
    padding-bottom: 4px;
}
QPushButton#btn_play_pause {
    background: ${playBg};
    color: ${playText};
    font-size: 17px;
    border-top: 2px solid ${playHi};
    border-left: 2px solid ${playHi};
    border-right: 2px solid ${playLo};
    border-bottom: 2px solid ${playLo};
    padding: 6px 24px;
    min-width: 115px;
}
QPushButton#btn_play_pause:hover {
    background: ${playHoverBg};
    color: ${playText};
}
QPushButton#btn_play_pause[playing="true"] {
    background: ${playBg};
    border-top: 2px solid ${playHi};
    border-left: 2px solid ${playHi};
    border-right: 2px solid ${playLo};
    border-bottom: 2px solid ${playLo};
}
QPushButton#btn_play_pause[playing="true"]:hover {
    background: ${playHoverBg};
}
QPushButton#btn_play_pause:pressed {
    background: ${playBg};
    border-top: 2px solid ${playLo};
    border-left: 2px solid ${playLo};
    border-right: 2px solid ${playHi};
    border-bottom: 2px solid ${playHi};
    padding-top: 8px;
    padding-bottom: 4px;
}
QPushButton#btn_stop {
    background: ${stopBg};
    color: ${stopText};
    font-size: 16px;
    border-top: 2px solid ${stopHi};
    border-left: 2px solid ${stopHi};
    border-right: 2px solid ${stopLo};
    border-bottom: 2px solid ${stopLo};
    padding: 6px 18px;
    min-width: 80px;
}
QPushButton#btn_stop:hover {
    background: ${stopHoverBg};
    color: ${stopText};
}
QPushButton#btn_stop:pressed {
    background: ${stopBg};
    border-top: 2px solid ${stopLo};
    border-left: 2px solid ${stopLo};
    border-right: 2px solid ${stopHi};
    border-bottom: 2px solid ${stopHi};
    padding-top: 8px;
    padding-bottom: 4px;
}

/* ---------- Secondary action buttons ---------- */
QPushButton#btn_manage_voices {
    padding: 1px 2px;
    font-size: 13px;
    min-width: 26px;
    max-width: 28px;
    min-height: 24px;
    max-height: 26px;
}
QPushButton#btn_corner_action {
    background: ${openBg};
    color: ${openText};
    border-top: 2px solid ${openHi};
    border-left: 2px solid ${openHi};
    border-right: 2px solid ${openLo};
    border-bottom: 2px solid ${openLo};
    border-radius: 2px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: bold;
}
QPushButton#btn_corner_action:hover {
    background: ${openHoverBg};
    color: ${openText};
}
QPushButton#btn_corner_action:pressed {
    background: ${openBg};
    border-top: 2px solid ${openLo};
    border-left: 2px solid ${openLo};
    border-right: 2px solid ${openHi};
    border-bottom: 2px solid ${openHi};
}
QPushButton#btn_corner_action:disabled {
    background: ${disabledBg};
    color: ${disabledText};
    border: 2px solid ${disabledBorder};
}
QPushButton#btn_action_cancel {
    background: ${stopBg};
    color: ${stopText};
    border-top: 2px solid ${stopHi};
    border-left: 2px solid ${stopHi};
    border-right: 2px solid ${stopLo};
    border-bottom: 2px solid ${stopLo};
    border-radius: 2px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: bold;
}
QPushButton#btn_action_cancel:hover {
    background: ${stopHoverBg};
    color: ${stopText};
}
QPushButton#btn_action_cancel:pressed {
    background: ${stopBg};
    border-top: 2px solid ${stopLo};
    border-left: 2px solid ${stopLo};
    border-right: 2px solid ${stopHi};
    border-bottom: 2px solid ${stopHi};
}

/* ---------- Tables ---------- */
QTableWidget, QTableView {
    background-color: ${tableBg};
    color: ${text};
    gridline-color: ${tableGrid};
    border-top: 2px solid ${sheetHi};
    border-left: 2px solid ${sheetHi};
    border-right: 2px solid ${sheetLo};
    border-bottom: 2px solid ${sheetLo};
    selection-background-color: ${menuHoverBg};
    selection-color: ${menuHoverText};
}
QHeaderView::section {
    background: ${panelBg};
    color: ${headerText};
    font-weight: bold;
    font-size: 12px;
    padding: 5px 8px;
    border-top: 1px solid ${panelHi};
    border-left: 1px solid ${panelHi};
    border-right: 1px solid ${panelLo};
    border-bottom: 2px solid ${panelLo};
}
""")


def get_theme_stylesheet(is_dark: bool) -> str:
    """
    Generate the complete Forge QSS for the application.

    Args:
        is_dark: True for the dark theme, False for the light theme.

    Returns:
        QSS string for QApplication.setStyleSheet.
    """
    tokens = get_tokens(is_dark)
    values: dict[str, str] = {k: qss(v, radial=k in _RADIAL_KEYS) for k, v in tokens.items()}
    values.update(
        f_ui=font_family("ui"),
        f_control=font_family("control"),
        f_mono=font_family("mono"),
        f_lcd=font_family("lcd"),
        f_brand=font_family("brand"),
        f_reading=font_family("reading"),
        u_arrow=_get_combobox_arrow_url(is_dark=is_dark),
        u_check=_get_checkmark_url(is_dark=is_dark),
        u_knob=_theme_image_url("knob_dark.svg" if is_dark else "knob_light.svg"),
        u_dots=_theme_image_url("dots_dark.png" if is_dark else "dots_light.png"),
    )
    return QSS_TEMPLATE.substitute(values)
