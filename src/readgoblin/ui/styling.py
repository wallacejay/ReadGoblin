"""Small helpers to style widgets through the Forge stylesheet instead of inline QSS."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget


def set_prop(widget: QWidget, **props: str) -> None:
    """Set dynamic properties (role, variant, state) and re-polish so the QSS re-applies."""
    for key, value in props.items():
        widget.setProperty(key, value)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()
