"""The keyboard shortcuts, listed once for the Settings > Keyboard Shortcuts tab (also opened with F1)."""

from __future__ import annotations

# (keys, what they do), in the order they are shown.
SHORTCUTS: tuple[tuple[str, str], ...] = (
    ("Space", "Play / Pause reading"),
    ("Left Arrow", "Previous sentence"),
    ("Right Arrow", "Next sentence"),
    ("+ / =", "Increase speed (+0.1x)"),
    ("-", "Decrease speed (-0.1x)"),
    ("Ctrl+Up", "Increase volume (+10%)"),
    ("Ctrl+Down", "Decrease volume (-10%)"),
    ("Ctrl+O", "Open document"),
    ("Ctrl+W", "Clear document"),
    ("Ctrl+F", "Find in document"),
    ("Ctrl+E", "Export audio (.mp3)"),
    ("Ctrl+T", "Translate document"),
    ("Ctrl++ / Ctrl+-", "Increase / decrease font size"),
    ("Ctrl+M", "Toggle Dark / Light Mode"),
    ("Ctrl+,", "Settings"),
    ("F1", "Keyboard shortcuts"),
    ("Alt+F4", "Exit"),
)


def shortcuts_table_html() -> str:
    """The shortcuts as an HTML table (no heading)."""
    rows = "".join(f"<tr><td><b>{keys}</b></td><td>{action}</td></tr>" for keys, action in SHORTCUTS)
    return f"<table border='0' cellpadding='4' cellspacing='0'>{rows}</table>"
