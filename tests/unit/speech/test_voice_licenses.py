"""Tests for the voice license lineage notices (data read from the MODEL_CARD files)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from readgoblin.speech import voice_licenses as vl
from readgoblin.speech.voice_catalog import DEFAULT_VOICE_CATALOG

_IDS = [v.id for v in DEFAULT_VOICE_CATALOG]


def _voice(vid="en_US-amy-medium", url=None, lic="MIT"):
    url = url or f"https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/medium/{vid}.onnx"
    return SimpleNamespace(id=vid, onnx_url=url, license=lic)


def _info(voice_id):
    return vl.get_license_info(next(v for v in DEFAULT_VOICE_CATALOG if v.id == voice_id))


def test_card_data_and_repackaged_ids_exist_in_the_catalog():
    assert set(vl.CARD_DATA) <= set(_IDS)
    assert set(vl.REPACKAGED_RESTRICTED) <= set(_IDS)


def test_every_piper_voice_has_card_data():
    missing = [i for i in _IDS if "sherpa" not in i and i not in vl.CARD_DATA]
    assert missing == []


def test_catalog_is_not_trimmed_by_the_notices():
    # The intermediate policy warns; it never removes voices from the catalog. Dropping a voice that has
    # card data fails test_card_data_and_repackaged_ids_exist_in_the_catalog; these cover the rest.
    from readgoblin.text.languages import LANGUAGES

    assert len(set(_IDS)) == len(_IDS)
    for code, lang in LANGUAGES.items():
        assert any(v.language == code for v in DEFAULT_VOICE_CATALOG), f"no voice for {code}"
        assert lang.starter_voice_id in _IDS, f"starter voice of {code} is not in the catalog"


@pytest.mark.parametrize(
    ("voice_id", "status"),
    [
        ("en_US-lessac-medium", vl.STATUS_RESTRICTED),  # research-only recordings
        ("en_US-ryan-high", vl.STATUS_RESTRICTED),  # own license is non-commercial
        ("en_US-hfc_male-medium", vl.STATUS_RESTRICTED),  # NC-SA and Lessac base
        ("en_US-amy-medium", vl.STATUS_RESTRICTED),  # fine-tuned from Lessac at the pinned revision
        ("es_ES-mls_9972-low", vl.STATUS_RESTRICTED),  # fine-tuned from Ryan
        ("es_MX-ald-medium", vl.STATUS_RESTRICTED),  # fine-tuned from davefx (Lessac)
        ("es_ES-carlfm-x_low", vl.STATUS_OPEN),
        ("en_US-kristin-medium", vl.STATUS_OPEN),
        ("en_US-john-medium", vl.STATUS_OPEN),  # fine-tuned from kristin (public domain)
        ("es_MX-claude-high", vl.STATUS_UNCLEAR),  # base voice not identified
        ("en_US-bryce-medium", vl.STATUS_OPEN),  # author's own public-domain voice
        ("es_MX-ald-x_low", vl.STATUS_UNCLEAR),
        ("fr_FR-tom-medium", vl.STATUS_UNCLEAR),  # AGPLv3 declared, base voice not identified
        ("de_DE-mls-medium", vl.STATUS_OPEN),  # CC BY 4.0, trained from scratch
        ("de_DE-ramona-low", vl.STATUS_UNCLEAR),  # card only says "See URL"
        ("it_IT-riccardo-x_low", vl.STATUS_UNCLEAR),  # card only says "See URL"
        ("de_DE-thorsten-high", vl.STATUS_RESTRICTED),  # CC0 data but fine-tuned from Lessac
        ("de_DE-pavoque-low", vl.STATUS_RESTRICTED),  # CC BY-NC-SA data
        ("pt_BR-edresson-low", vl.STATUS_RESTRICTED),  # fine-tuned from Ryan
        ("fr_FR-sherpa-mls-medium", vl.STATUS_OPEN),  # CC BY 4.0, trained from scratch
        ("fr_FR-sherpa-siwis-medium", vl.STATUS_RESTRICTED),  # fine-tuned from Lessac
        ("it_IT-sherpa-paola-medium", vl.STATUS_RESTRICTED),  # fine-tuned from Lessac
        ("pt_BR-sherpa-cadu-medium", vl.STATUS_RESTRICTED),  # CC0 data, Lessac base
        ("pt_PT-sherpa-tugao-medium", vl.STATUS_RESTRICTED),  # CC0 data, Lessac base
        ("en_US-sherpa-lessac-high", vl.STATUS_RESTRICTED),  # repackaged Lessac
        ("en_US-sherpa-amy-medium", vl.STATUS_UNREVIEWED),
    ],
)
def test_status_follows_the_card(voice_id, status):
    assert _info(voice_id).status == status


def test_restricted_property_matches_status():
    assert _info("en_US-lessac-low").restricted is True
    assert _info("es_ES-carlfm-x_low").restricted is False


def test_notes_never_decide_the_inheritance_question():
    note = _info("en_US-amy-medium").note
    assert "legally unsettled" in note


def test_unknown_voice_is_unreviewed_not_cleared():
    info = vl.get_license_info(_voice("xx_XX-nobody-medium"))
    assert info.status == vl.STATUS_UNREVIEWED
    assert "not verified" in info.note


def test_newer_revision_note_is_kept_for_retrained_voices():
    assert "Hi-Fi TTS 92" in _info("en_US-amy-medium").newer_revision
    assert _info("en_US-kristin-medium").newer_revision == ""


def test_model_card_url_keeps_the_revision_of_the_download_url():
    url = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_MX/claude/high/es_MX-claude-high.onnx"
    assert vl.model_card_url(url) == (
        "https://huggingface.co/rhasspy/piper-voices/blob/v1.0.0/es/es_MX/claude/high/MODEL_CARD"
    )
    assert vl.model_card_url(url.replace("/v1.0.0/", "/main/")).endswith("/blob/main/es/es_MX/claude/high/MODEL_CARD")


@pytest.mark.parametrize("url", ["", None, "https://example.com/a.onnx", "https://github.com/x/y/releases/a.onnx"])
def test_model_card_url_is_empty_when_not_derivable(url):
    assert vl.model_card_url(url) == ""


def test_tooltip_shows_recordings_license_base_notice_and_card():
    text = vl.license_tooltip(_voice("en_US-lessac-medium"))
    assert "Recordings license (model card): Lessac Blizzard 2013" in text
    assert "Base: trained from scratch" in text
    assert "/blob/v1.0.0/" in text


def test_tooltip_ends_with_a_not_legal_advice_line():
    for voice_id in ("en_US-lessac-medium", "en_US-kristin-medium", "xx_XX-nobody-medium"):
        assert vl.license_tooltip(_voice(voice_id)).splitlines()[-1] == vl._NOT_LEGAL_ADVICE


def test_tooltip_of_an_unreviewed_voice_without_card_link_has_no_card_line():
    voice = _voice("xx_XX-nobody-medium", url="https://example.com/x.onnx")
    text = vl.license_tooltip(voice)
    assert "Model card:" not in text
    assert "not verified" in text


def test_tooltip_lines_are_wrapped_so_qt_does_not_stretch_the_tooltip():
    text = vl.license_tooltip(_voice("es_AR-daniela-high"))
    prose = [ln for ln in text.splitlines() if not ln.startswith("https://") and "MODEL_CARD" not in ln]
    assert prose and all(len(ln) <= vl._TOOLTIP_WIDTH for ln in prose)
    assert "legally unsettled" in " ".join(text.split())  # wrapping never drops words


def test_bryce_notice_mentions_the_unidentified_base():
    assert "not identified" in _info("en_US-bryce-medium").note


def test_ald_x_low_notice_mentions_the_synthetic_lineage():
    info = _info("es_MX-ald-x_low")
    assert "synthesized" in info.note
    assert "Lessac" in info.base
