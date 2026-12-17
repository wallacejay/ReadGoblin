"""
Bundled font loading for the Forge UI.

Registers the OFL fonts shipped in resources/fonts with Qt's application font
database and returns the family to use for each UI role. A missing or broken
font file never raises: the role falls back to a system family instead.

Roles:
    lcd      VT323            LCD display and value readouts
    brand    Silkscreen       "READGOBLIN" wordmark
    ui       Share Tech Mono  labels, menus, tabs
    reading  Literata         document text
    control  Segoe UI         buttons (system font, never bundled)
    mono     Consolas         combo boxes and their lists (system font, never bundled)
"""

from __future__ import annotations

import logging

from readgoblin.app.paths import find_resource

logger = logging.getLogger(__name__)

FONTS_SUBDIR = "resources/fonts"

# role -> (font files, expected family, fallback families in priority order)
FONT_ROLES: dict[str, tuple[tuple[str, ...], str, tuple[str, ...]]] = {
    "lcd": (("VT323-Regular.ttf",), "VT323", ("Consolas", "DejaVu Sans Mono", "Monospace")),
    "brand": (("Silkscreen-Regular.ttf", "Silkscreen-Bold.ttf"), "Silkscreen",
              ("Consolas", "DejaVu Sans Mono", "Monospace")),
    "ui": (("ShareTechMono-Regular.ttf",), "Share Tech Mono",
           ("Segoe UI", "DejaVu Sans", "Sans Serif")),
    "reading": (("Literata-Regular.ttf", "Literata-Medium.ttf"), "Literata",
                ("Georgia", "DejaVu Serif", "Serif")),
    "control": ((), "Segoe UI", ("Segoe UI", "Arial", "DejaVu Sans", "Sans Serif")),
    "mono": ((), "Consolas", ("Consolas", "Lucida Console", "DejaVu Sans Mono", "Courier New", "Monospace")),
}

_loaded: dict[str, str] | None = None


def _fallback_family(candidates: tuple[str, ...]) -> str:
    try:
        from PySide6.QtGui import QFontDatabase

        available = set(QFontDatabase.families())
        for fam in candidates:
            if fam in available:
                return fam
    except Exception as e:  # noqa: BLE001 - font DB unavailable (no QGuiApplication)
        logger.debug("Font database unavailable for fallback lookup: %s", e)
    return candidates[0]


def load_bundled_fonts(force: bool = False) -> dict[str, str]:
    """
    Register bundled fonts and return a role -> family mapping.

    Requires an existing QGuiApplication. Safe to call more than once; the
    result is cached unless force=True. Never raises.
    """
    global _loaded
    if _loaded is not None and not force:
        return dict(_loaded)

    from PySide6.QtGui import QFontDatabase, QGuiApplication

    if QGuiApplication.instance() is None:
        logger.warning("load_bundled_fonts() called before QGuiApplication; using family names only")
        return {role: spec[1] for role, spec in FONT_ROLES.items()}

    result: dict[str, str] = {}
    for role, (files, family, fallbacks) in FONT_ROLES.items():
        if not files:  # system-font role: first installed family wins, nothing to register
            result[role] = _fallback_family(fallbacks)
            continue
        ok = False
        for fname in files:
            path = find_resource(f"{FONTS_SUBDIR}/{fname}")
            if path is None:
                logger.warning("Bundled font missing: %s", fname)
                continue
            try:
                font_id = QFontDatabase.addApplicationFont(str(path))
            except Exception as e:  # noqa: BLE001
                logger.warning("Could not register font %s: %s", path, e)
                continue
            if font_id < 0:
                logger.warning("Qt rejected font file: %s", path)
                continue
            if family in QFontDatabase.applicationFontFamilies(font_id):
                ok = True
        result[role] = family if ok else _fallback_family(fallbacks)
        if not ok:
            logger.info("Font role %r falls back to %r", role, result[role])

    _loaded = result
    return dict(result)


def font_family(role: str) -> str:
    """
    Return the family registered for a role (loads fonts on first use).

    Without a QGuiApplication the font database is unusable, so the bundled
    family name is returned as-is (Qt substitutes it once an app exists).
    """
    if _loaded is None:
        from PySide6.QtGui import QGuiApplication

        if QGuiApplication.instance() is None:
            return FONT_ROLES[role][1]
        load_bundled_fonts()
    fams = _loaded or {}
    return fams.get(role) or FONT_ROLES[role][2][0]
