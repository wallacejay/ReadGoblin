"""
Unit tests for user preferences memory and session persistence (QSettings):
- Dark Mode / Light Mode persistence
- Volume slider level persistence
- Speed slider level persistence
- Font size / zoom persistence
- Selected language persistence
- Voice memory per language (saving & restoring specific voice for ES vs EN)
- Graceful fallback when a saved voice is not available
"""

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from readgoblin.speech.base import Voice
from readgoblin.ui.main_window import MainWindow



@pytest.fixture(autouse=True)
def clean_preferences():
    """Ensure clean preferences in QSettings before and after each test."""
    settings = QSettings("ReadGoblin", "ReadGoblin")
    settings.remove("preferences")
    settings.sync()
    yield
    settings.remove("preferences")
    settings.sync()


def test_theme_persistence(qapp):
    """Test that toggling theme persists to QSettings and restores on reload."""
    w1 = MainWindow()
    assert w1.is_dark_theme is True

    # Toggle to Light Mode
    w1.toggle_theme()
    assert w1.is_dark_theme is False

    settings = QSettings("ReadGoblin", "ReadGoblin")
    assert settings.value("preferences/is_dark_theme") is False or settings.value("preferences/is_dark_theme") == "false"

    # Next instance should restore Light Mode
    w2 = MainWindow()
    assert w2.is_dark_theme is False
    assert "Dark Mode" in w2.btn_theme.text()

    # Toggle back to Dark Mode
    w2.toggle_theme()
    assert w2.is_dark_theme is True

    w3 = MainWindow()
    assert w3.is_dark_theme is True
    assert "Light Mode" in w3.btn_theme.text()


def test_volume_and_speed_persistence(qapp):
    """Test that volume and speed slider adjustments persist and reload properly."""
    w1 = MainWindow()

    # Change volume to 65% and speed to 1.5x (value 15)
    w1.vol_slider.setValue(65)
    w1.vol_slider.sliderReleased.emit()
    assert w1.volume == pytest.approx(0.65)
    assert w1.lbl_volume.text() == "65%"

    w1.slider.setValue(15)
    w1.slider.sliderReleased.emit()
    assert w1.slider.value() == 15
    assert w1.lbl_speed.text() == "1.5x"

    settings = QSettings("ReadGoblin", "ReadGoblin")
    assert int(settings.value("preferences/volume")) == 65
    assert int(settings.value("preferences/speed")) == 15

    # Second window loads stored volume and speed
    w2 = MainWindow()
    assert w2.vol_slider.value() == 65
    assert w2.volume == pytest.approx(0.65)
    assert w2.lbl_volume.text() == "65%"

    assert w2.slider.value() == 15
    assert w2.lbl_speed.text() == "1.5x"


def test_font_size_persistence(qapp):
    """Test that font size zoom changes are remembered across sessions."""
    w1 = MainWindow()
    initial_font_size = w1.preview.get_font_size()

    # Zoom in twice
    w1.preview.zoom_in()
    w1.preview.zoom_in()
    new_size = w1.preview.get_font_size()
    assert new_size == initial_font_size + 2

    settings = QSettings("ReadGoblin", "ReadGoblin")
    assert int(settings.value("preferences/font_size")) == new_size

    # Reload window, verify restored font size
    w2 = MainWindow()
    assert w2.preview.get_font_size() == new_size


def test_voice_memory_per_language(qapp):
    """Test that ReadGoblin remembers the distinct voice selected for each language."""
    v_es1 = Voice(id="piper:es_1", name="Carlos", language="es", available=True, engine="piper")
    v_es2 = Voice(id="piper:es_2", name="Dave", language="es", available=True, engine="piper")
    v_en1 = Voice(id="piper:en_1", name="Ryan", language="en", available=True, engine="piper")
    v_en2 = Voice(id="piper:en_2", name="Lessac", language="en", available=True, engine="piper")

    w1 = MainWindow()
    w1.voices = [v_es1, v_es2, v_en1, v_en2]

    # Select Spanish language, select second Spanish voice (Dave)
    w1.lang_combo.setCurrentText("es")
    w1._populate_voice_combo_for_current_language()
    assert w1.voice_combo.count() == 2
    w1.voice_combo.setCurrentIndex(1)  # v_es2
    w1._on_voice_changed()

    settings = QSettings("ReadGoblin", "ReadGoblin")
    assert settings.value("preferences/voice_es") == "piper:es_2"

    # Switch to English, select second English voice (Lessac)
    w1.lang_combo.setCurrentText("en")
    w1._populate_voice_combo_for_current_language()
    assert w1.voice_combo.count() == 2
    w1.voice_combo.setCurrentIndex(1)  # v_en2
    w1._on_voice_changed()

    assert settings.value("preferences/voice_en") == "piper:en_2"
    assert settings.value("preferences/last_language") == "en"

    # Switch back to Spanish: it should automatically restore v_es2 (Dave)
    w1.lang_combo.setCurrentText("es")
    w1._populate_voice_combo_for_current_language()
    curr_voice = w1.voice_combo.currentData()
    assert curr_voice is not None
    assert curr_voice.id == "piper:es_2"

    # Switch back to English: it should automatically restore v_en2 (Lessac)
    w1.lang_combo.setCurrentText("en")
    w1._populate_voice_combo_for_current_language()
    curr_voice_en = w1.voice_combo.currentData()
    assert curr_voice_en is not None
    assert curr_voice_en.id == "piper:en_2"


def test_fallback_when_saved_voice_missing(qapp):
    """Test that if a saved voice ID is missing, a safe fallback available voice is selected."""
    settings = QSettings("ReadGoblin", "ReadGoblin")
    settings.setValue("preferences/last_language", "es")
    settings.setValue("preferences/voice_es", "non_existent_voice_id")

    v_es1 = Voice(id="piper:es_valid", name="Valid Voice", language="es", available=True, engine="piper")
    w = MainWindow()
    w.voices = [v_es1]
    w._populate_voice_combo_for_current_language()

    assert w.voice_combo.count() == 1
    selected = w.voice_combo.currentData()
    assert selected is not None
    assert selected.id == "piper:es_valid"
    w.close()


def test_default_flagship_voice_is_the_bundled_one_for_english(qapp):
    """Test that when no user voice preference exists, the bundled LJSpeech voice is the default English voice."""
    v_ryan = Voice(id="en_US-ryan-medium", name="Ryan (Medium)", language="en", available=True, engine="piper")
    v_amy = Voice(id="en_US-amy-medium", name="Amy (Medium)", language="en", available=True, engine="piper")
    v_lessac = Voice(id="en_US-lessac-medium", name="Lessac (Medium)", language="en", available=True, engine="piper")
    v_lj = Voice(id="en_US-ljspeech-medium", name="LJSpeech (Medium)", language="en", available=True, engine="piper")

    w = MainWindow()
    w.voices = [v_ryan, v_lessac, v_amy, v_lj]
    w.lang_combo.setCurrentText("en")
    # Start from an empty list: a voice installed on this machine, selected while the window was built,
    # would otherwise be kept as the previous selection and the default rule would not be exercised.
    w.voice_combo.clear()
    w._populate_voice_combo_for_current_language()

    selected = w.voice_combo.currentData()
    assert selected is not None
    assert selected.id == "en_US-ljspeech-medium", "Default English voice should be the bundled LJSpeech (Medium)"
    w.close()
