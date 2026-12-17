"""
Single entry point for the application's persistent settings.

Every module reads and writes its preferences through ``app_settings()`` so the organization and
application names live in one place (portable mode redirects ``QSettings`` storage globally).
"""

from __future__ import annotations

from PySide6.QtCore import QSettings

ORGANIZATION = "ReadGoblin"
APPLICATION = "ReadGoblin"


def app_settings() -> QSettings:
    """Return a QSettings handle for the ReadGoblin application."""
    return QSettings(ORGANIZATION, APPLICATION)
