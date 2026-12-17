"""Tests for bundled Forge fonts and theme image resources (offline, no real voices)."""

from __future__ import annotations

import pytest

from readgoblin.app import fonts
from readgoblin.app.paths import find_resource

EXPECTED = {
    "lcd": "VT323",
    "brand": "Silkscreen",
    "ui": "Share Tech Mono",
    "reading": "Literata",
}
# System-font roles: the family depends on the OS, so only the fallback list is checked.
SYSTEM_ROLES = {"control": "Segoe UI", "mono": "Consolas"}


def test_bundled_fonts_load_all_roles(qapp):
    result = fonts.load_bundled_fonts(force=True)
    assert set(result) == set(EXPECTED) | set(SYSTEM_ROLES)
    for role, family in EXPECTED.items():
        assert result[role] == family, f"{role} fell back to {result[role]!r}"
    for role in SYSTEM_ROLES:
        assert result[role] in fonts.FONT_ROLES[role][2], (role, result[role])


def test_font_files_and_licenses_are_bundled():
    for files, _family, _fb in fonts.FONT_ROLES.values():
        for fname in files:
            assert find_resource(f"resources/fonts/{fname}") is not None, fname
    for lic in ("OFL-VT323.txt", "OFL-Silkscreen.txt", "OFL-ShareTechMono.txt", "OFL-Literata.txt"):
        path = find_resource(f"resources/fonts/{lic}")
        assert path is not None, lic
        assert "SIL Open Font License" in path.read_text(encoding="utf-8")


def test_missing_font_files_fall_back_without_exception(qapp, monkeypatch):
    monkeypatch.setattr(fonts, "find_resource", lambda _rel: None)
    result = fonts.load_bundled_fonts(force=True)
    assert set(result) == set(EXPECTED) | set(SYSTEM_ROLES)
    for role, family in result.items():
        assert family in fonts.FONT_ROLES[role][2], (role, family)
    monkeypatch.undo()  # the patch must be gone before reloading, or the fallback families stay cached
    fonts.load_bundled_fonts(force=True)  # restore real families for later tests


def test_rejected_font_file_falls_back(qapp, monkeypatch, tmp_path):
    bogus = tmp_path / "broken.ttf"
    bogus.write_bytes(b"not a font")
    monkeypatch.setattr(fonts, "find_resource", lambda _rel: bogus)
    result = fonts.load_bundled_fonts(force=True)
    assert result["lcd"] in fonts.FONT_ROLES["lcd"][2]
    monkeypatch.undo()  # restore find_resource first, then reload the real families for later tests
    fonts.load_bundled_fonts(force=True)


@pytest.mark.parametrize(
    "name", ["knob_dark.svg", "knob_light.svg", "dots_dark.png", "dots_light.png"]
)
def test_theme_images_are_bundled_and_valid(qapp, name):
    from PySide6.QtGui import QImage

    path = find_resource(f"resources/theme/{name}")
    assert path is not None, name
    img = QImage(str(path))
    assert not img.isNull(), name
    expected = {"knob": (12, 18), "dots_dark": (20, 20), "dots_light": (16, 16)}
    key = "knob" if name.startswith("knob") else name.rsplit(".", 1)[0]
    assert (img.width(), img.height()) == expected[key]


def test_font_family_without_qapp_does_not_touch_font_database(monkeypatch):
    from PySide6.QtGui import QGuiApplication

    monkeypatch.setattr(fonts, "_loaded", None)
    monkeypatch.setattr(QGuiApplication, "instance", staticmethod(lambda: None))
    assert fonts.font_family("lcd") == "VT323"
    assert fonts.load_bundled_fonts(force=True)["reading"] == "Literata"
    assert fonts._loaded is None
