"""The voice and language lists always open above the combo, at default and at large window sizes,
and is placed before it is shown (it must never appear below first and then jump)."""
import pytest
from PySide6.QtCore import QEvent, QObject, QPoint
from PySide6.QtWidgets import QApplication

from readgoblin.ui.main_window import MainWindow


class _MoveLog(QObject):
    """Records every Move of the popup window and whether its native window was already shown."""

    def __init__(self) -> None:
        super().__init__()
        self.moves: list[tuple[int, bool]] = []

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Move and obj is obj.window():
            handle = obj.windowHandle()
            self.moves.append((obj.geometry().top(), bool(handle and handle.isVisible())))
        return False


@pytest.mark.parametrize("combo_name", ["voice_combo", "lang_combo"])
@pytest.mark.parametrize("size", [(1180, 680), (1700, 1000)], ids=["default", "large"])
def test_combo_list_opens_upward_without_jumping(qtbot, size, combo_name):
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    w.voice_combo.clear()
    w.voice_combo.addItems(["en_US-lessac-medium", "es_MX-claude-high", "es_ES-davefx-medium"])
    w.resize(*size)
    w.move(0, 40)  # leave room above the combo on the screen
    w.show()
    for _ in range(6):
        QApplication.processEvents()

    combo = getattr(w, combo_name)
    popup = combo.view().window()
    log = _MoveLog()
    popup.installEventFilter(log)
    combo.showPopup()
    for _ in range(6):
        QApplication.processEvents()
    top_left = combo.mapToGlobal(QPoint(0, 0))
    try:
        # the list ends where the field begins
        assert popup.geometry().bottom() <= top_left.y() + 1, (popup.geometry(), top_left)
        assert popup.geometry().left() == top_left.x()
        # placed before the native window was shown: no move after it became visible
        assert log.moves, "the list was never positioned"
        assert not any(shown for _, shown in log.moves), f"list moved after being shown: {log.moves}"
    finally:
        combo.hidePopup()


@pytest.fixture
def windows_like_animations():
    """Windows animates combo lists by default; the offscreen platform does not."""
    from PySide6.QtCore import Qt

    general = QApplication.isEffectEnabled(Qt.UI_General)
    combo = QApplication.isEffectEnabled(Qt.UI_AnimateCombo)
    QApplication.setEffectEnabled(Qt.UI_General, True)
    QApplication.setEffectEnabled(Qt.UI_AnimateCombo, True)
    yield
    QApplication.setEffectEnabled(Qt.UI_AnimateCombo, combo)
    QApplication.setEffectEnabled(Qt.UI_General, general)


def test_voice_list_skips_qt_scroll_animation(qtbot, windows_like_animations):
    """Qt's scroll animation draws a temporary window below the field before the real list shows
    above it (the list appeared below first and then jumped). The voice list must not use it."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QComboBox

    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    w.voice_combo.clear()
    w.voice_combo.addItems(["en_US-lessac-medium", "es_MX-claude-high"])
    # Windows-like list: not the overlay mode some platform styles use (that mode is never animated).
    w.voice_combo.setStyleSheet("QComboBox { combobox-popup: 0; }")
    w.resize(1180, 680)
    w.move(0, 40)
    w.show()
    for _ in range(6):
        QApplication.processEvents()

    def animation_windows():
        return [
            t for t in QApplication.topLevelWidgets()
            if t.metaObject().className() == "QRollEffect" and t.isVisible()
        ]

    def watch(ms=150):
        seen = False
        for _ in range(ms // 15):
            seen = seen or bool(animation_windows())
            QTest.qWait(15)
        return seen

    # Control: plain Qt does animate this list, so the check below can fail.
    QComboBox.showPopup(w.voice_combo)
    assert watch(), "test setup: plain Qt should show its scroll animation"
    QTest.qWait(400)  # let the animation finish before closing the list
    w.voice_combo.hidePopup()
    QTest.qWait(200)

    w.voice_combo.showPopup()
    popup = w.voice_combo.view().window()
    top = w.voice_combo.mapToGlobal(QPoint(0, 0)).y()
    assert popup.isVisible()  # shown at once, no animation phase first
    assert popup.geometry().bottom() <= top + 1
    assert not watch(), "the voice list must not use Qt's scroll animation"
    assert QApplication.isEffectEnabled(Qt.UI_AnimateCombo)  # restored for every other combo
    w.voice_combo.hidePopup()
