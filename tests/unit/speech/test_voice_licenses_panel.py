"""The Voice Manager marks voices whose lineage has a documented license restriction."""

from __future__ import annotations

from PySide6.QtCore import Qt

from readgoblin.speech import voice_licenses as vl
from readgoblin.speech.voice_catalog import DEFAULT_VOICE_CATALOG
from readgoblin.ui.voice_manager_dialog import VoiceManagerDialog


def _rows(dlg):
    out = {}
    for r in range(dlg.table.rowCount()):
        item = dlg.table.item(r, 0)
        out[item.data(Qt.UserRole).id] = item
    return out


def test_restricted_voices_carry_a_warning_marker_and_note(qapp, tmp_path):
    dlg = VoiceManagerDialog(voices_dir=tmp_path)
    lessac = _rows(dlg)["en_US-lessac-medium"]
    assert lessac.text().startswith("⚠")
    assert "Lessac Blizzard 2013" in lessac.toolTip()
    assert "MODEL_CARD" in lessac.toolTip()
    dlg.close()


def test_open_voices_have_no_marker(qapp, tmp_path):
    dlg = VoiceManagerDialog(voices_dir=tmp_path)
    kristin = _rows(dlg)["en_US-kristin-medium"]
    assert not kristin.text().startswith("⚠")
    assert "Permissive license" in kristin.toolTip()
    dlg.close()


def test_the_starter_voices_are_shown_with_their_notice(qapp, tmp_path):
    dlg = VoiceManagerDialog(voices_dir=tmp_path)
    rows = _rows(dlg)
    assert rows["en_US-amy-medium"].text().startswith("⚠")
    assert "Newer upstream revision" in rows["en_US-amy-medium"].toolTip()
    assert not rows["es_MX-claude-high"].text().startswith("⚠")
    assert "does not identify the base voice" in rows["es_MX-claude-high"].toolTip()
    dlg.close()


def test_every_restricted_voice_is_marked_in_the_table(qapp, tmp_path):
    dlg = VoiceManagerDialog(voices_dir=tmp_path)
    rows = _rows(dlg)
    restricted = {v.id for v in DEFAULT_VOICE_CATALOG if vl.get_license_info(v).restricted}
    assert restricted
    assert all(rows[i].text().startswith("⚠") for i in restricted)
    dlg.close()
