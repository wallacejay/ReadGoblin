"""License lineage of the downloadable neural voices, read from their MODEL_CARD files.

Purpose:
    A voice's catalog ``license`` label says little: every Piper voice carries the license of the
    recordings it was trained on, and many voices are fine-tuned from another voice whose
    recordings have stricter terms (for example the Lessac Blizzard 2013 corpus, licensed for
    speech research only). This module records, per voice, what its MODEL_CARD states at the
    revision the catalog downloads, and builds the notice the Voice Manager shows.

Data:
    ``CARD_DATA`` was read from the MODEL_CARD of each voice at the revision in its catalog URL
    (``v1.0.0``, or ``main`` where the URL says so), on 2026-11-14. Voices not listed there (the
    other repackaged ``sherpa-*`` models) are ``unreviewed``: nothing is claimed about them.

Status:
    ``restricted``: the card's own license is non-commercial or research-only, or the voice is
    fine-tuned from the Lessac or Ryan voices. Whether a restriction on the recordings carries over
    to a fine-tuned model is legally unsettled; the notice says so instead of deciding it.
    ``unclear``: the card gives no usable license, or the base voice is not identified.
    ``open``: the card states a permissive license (public domain, CC0, CC BY, Apache, ...) for a
    voice trained from scratch or from an open base. Credit may still be required.
    ``unreviewed``: no card data available.

ReadGoblin does not host or bundle voices; the user downloads them from the upstream repository,
and the voice's MODEL_CARD there remains the authoritative reference.

This module must stay free of Qt.
"""

from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass
from typing import Any

STATUS_RESTRICTED = "restricted"
STATUS_UNCLEAR = "unclear"
STATUS_OPEN = "open"
STATUS_UNREVIEWED = "unreviewed"

# Base-voice markers used in CARD_DATA.
SCRATCH = "scratch"
LESSAC = "lessac"
RYAN = "ryan"
OPEN_BASE = "open"  # fine-tuned from a base with a permissive license (stated in the card)
UNKNOWN = "unknown"  # the card does not identify the base voice
OWN_VOICE = "own"  # fine-tuned from the author's own unreleased voice, recorded by the author
SYNTHETIC_LESSAC = "synthetic_lessac"  # trained on audio synthesized by a voice with a Lessac lineage

_LESSAC_LICENSE = "Lessac Blizzard 2013 (speech-research license)"
_BASE_LABEL = {
    SCRATCH: "trained from scratch",
    LESSAC: "fine-tuned from the Lessac voice",
    RYAN: "fine-tuned from the Ryan voice",
    OPEN_BASE: "fine-tuned from an openly licensed base voice",
    UNKNOWN: "base voice not identified in the card",
    OWN_VOICE: "fine-tuned from the author's own unreleased voice",
    SYNTHETIC_LESSAC: "trained on synthetic audio from a voice with a Lessac lineage",
}

# voice id -> (license of the recordings per the card, base voice, newer-revision note).
CARD_DATA: dict[str, tuple[str, str, str]] = {
    "es_AR-daniela-high": ("CC BY-SA 4.0", LESSAC, ""),
    "es_ES-carlfm-x_low": ("Public domain", SCRATCH, ""),
    "es_ES-davefx-medium": ("CC0", LESSAC, "main: fine-tuned from the CC0 rdh base"),
    "es_ES-mls_10246-low": ("CC BY 4.0", RYAN, ""),
    "es_ES-mls_9972-low": ("CC BY 4.0", RYAN, ""),
    "es_ES-sharvard-medium": ("CC BY 3.0", LESSAC, "main: fine-tuned from Hi-Fi TTS 92 (CC BY 4.0)"),
    "es_MX-ald-medium": ("Unlicense", LESSAC, ""),  # fine-tuned from davefx, itself from Lessac
    "es_MX-ald-x_low": ("not stated", SYNTHETIC_LESSAC, ""),  # synthetic audio of ald-medium (davefx, Lessac)
    "es_MX-claude-high": ("Apache-2.0", UNKNOWN, ""),
    "fr_FR-tom-medium": ("AGPLv3", UNKNOWN, ""),  # 44.1 kHz; base voice and audio origin not stated
    "de_DE-eva_k-x_low": ("See URL", SCRATCH, ""),  # M-AILABS dataset; card points to its page
    "de_DE-karlsson-low": ("See URL", RYAN, ""),
    "de_DE-kerstin-low": ("CC0", RYAN, ""),
    "de_DE-mls-medium": ("CC BY 4.0", SCRATCH, ""),
    "de_DE-pavoque-low": ("CC BY-NC-SA 4.0", RYAN, ""),
    "de_DE-ramona-low": ("See URL", SCRATCH, ""),  # M-AILABS dataset; card points to its page
    "de_DE-thorsten-high": ("CC0", LESSAC, ""),
    "de_DE-thorsten-low": ("CC0", RYAN, ""),
    "it_IT-riccardo-x_low": ("See URL", SCRATCH, ""),  # M-AILABS dataset; card points to its page
    "pt_BR-edresson-low": ("CC BY 4.0", RYAN, ""),
    # Sherpa repackages: the card is the one of the repackage (an older revision of the Piper voice).
    "fr_FR-sherpa-mls-medium": ("CC BY 4.0", SCRATCH, ""),
    "fr_FR-sherpa-siwis-medium": ("CC BY 4.0", LESSAC, ""),
    "it_IT-sherpa-paola-medium": ("See URL", LESSAC, ""),
    "pt_BR-sherpa-cadu-medium": ("CC0", LESSAC, ""),
    "pt_BR-sherpa-faber-medium": ("CC0", LESSAC, ""),
    "pt_BR-sherpa-jeff-medium": ("CC0", LESSAC, ""),
    "pt_PT-sherpa-tugao-medium": ("CC0", LESSAC, ""),
    "en_GB-alan-low": ("See URL", RYAN, ""),
    "en_GB-alan-medium": ("See URL", LESSAC, ""),
    "en_GB-alba-medium": ("CC BY 4.0", LESSAC, "main: fine-tuned from Hi-Fi TTS 92 (CC BY 4.0)"),
    "en_GB-aru-medium": ("CC BY 4.0", LESSAC, ""),
    "en_GB-cori-high": ("Public domain", SCRATCH, ""),
    "en_GB-cori-medium": ("Public domain", SCRATCH, "main: fine-tuned from Hi-Fi TTS 92 (CC BY 4.0)"),
    "en_GB-jenny_dioco-medium": ("See URL", LESSAC, "main: fine-tuned from Hi-Fi TTS 92 (CC BY 4.0)"),
    "en_GB-northern_english_male-medium": ("CC BY-SA 4.0", LESSAC, ""),
    "en_GB-semaine-medium": ("CC BY-NC-SA 4.0", LESSAC, ""),
    "en_GB-southern_english_female-low": ("CC BY-SA 4.0", RYAN, ""),
    "en_GB-vctk-medium": ("CC BY 4.0", LESSAC, ""),
    "en_US-amy-low": ("See URL", RYAN, ""),
    "en_US-amy-medium": ("See URL", LESSAC, "main: fine-tuned from Hi-Fi TTS 92 (CC BY 4.0); license still 'See URL'"),
    "en_US-arctic-medium": ("See LICENSE file", LESSAC, ""),
    "en_US-bryce-medium": ("Public domain", OWN_VOICE, ""),  # author's own voice; base is unreleased
    "en_US-danny-low": ("See URL", RYAN, ""),
    "en_US-hfc_female-medium": ("CC BY-NC-SA 4.0", LESSAC, "main: fine-tuned from Hi-Fi TTS 92; still CC BY-NC-SA"),
    "en_US-hfc_male-medium": ("CC BY-NC-SA 4.0", LESSAC, ""),
    "en_US-joe-medium": ("CC0", LESSAC, "main: fine-tuned from the CC0 rdh base"),
    "en_US-john-medium": ("Public domain", OPEN_BASE, ""),  # fine-tuned from kristin (public domain)
    "en_US-kathleen-low": ("CC0", RYAN, ""),
    "en_US-kristin-medium": ("Public domain", SCRATCH, ""),
    "en_US-kusal-medium": ("See URL", LESSAC, ""),
    "en_US-l2arctic-medium": ("CC BY-NC 4.0", LESSAC, ""),
    "en_US-lessac-high": (_LESSAC_LICENSE, SCRATCH, ""),
    "en_US-lessac-low": (_LESSAC_LICENSE, SCRATCH, ""),
    "en_US-lessac-medium": (_LESSAC_LICENSE, SCRATCH, ""),
    "en_US-libritts-high": ("CC BY 4.0", SCRATCH, ""),
    "en_US-libritts_r-medium": ("CC BY 4.0", LESSAC, ""),
    "en_US-ljspeech-high": ("Public domain", SCRATCH, ""),
    "en_US-ljspeech-medium": ("Public domain", SCRATCH, ""),
    "en_US-mike-medium": ("CC0", OPEN_BASE, ""),  # catalog URL already points at main (rdh base, CC0)
    "en_US-norman-medium": ("Public domain", SCRATCH, ""),
    "en_US-reza_ibrahim-medium": ("CC0", LESSAC, ""),
    "en_US-sam-medium": ("Apache-2.0", LESSAC, ""),
    "en_US-ryan-high": ("CC BY-NC-SA 4.0", SCRATCH, ""),
    "en_US-ryan-low": ("CC BY-NC-SA 4.0", SCRATCH, ""),
    "en_US-ryan-medium": ("CC BY-NC-SA 4.0", LESSAC, "main: fine-tuned from the CC0 rdh base; still CC BY-NC-SA"),
}

# Repackaged copies (not on rhasspy/piper-voices): same recordings as the voice they repackage.
REPACKAGED_RESTRICTED: dict[str, str] = {
    "en_US-sherpa-lessac-medium": _LESSAC_LICENSE,
    "en_US-sherpa-lessac-high": _LESSAC_LICENSE,
    "en_US-sherpa-ryan-medium": "CC BY-NC-SA 4.0",
}

_NONCOMMERCIAL = re.compile(r"\bNC\b|blizzard", re.IGNORECASE)
_UNUSABLE = re.compile(r"^(see (url|license)|not stated)", re.IGNORECASE)
_HF_RESOLVE = re.compile(r"^(https://huggingface\.co/[^/]+/[^/]+)/resolve/([^/]+)/(.+)/[^/]+\.onnx$")

_TOOLTIP_WIDTH = 80  # characters per tooltip line

_NOT_LEGAL_ADVICE = "Summary of the model card for reference only, not legal advice."
_UNSETTLED = "Whether a restriction on the recordings carries over to a fine-tuned model is legally unsettled."


@dataclass(frozen=True)
class LicenseInfo:
    """What is known about one voice's license lineage."""

    status: str
    note: str
    recordings_license: str = ""
    base: str = ""
    model_card_url: str = ""
    newer_revision: str = ""

    @property
    def restricted(self) -> bool:
        """True when a restriction on the voice's recordings or lineage is documented."""
        return self.status == STATUS_RESTRICTED


def model_card_url(onnx_url: str | None) -> str:
    """Return the MODEL_CARD page of the same revision as ``onnx_url`` ('' when not derivable)."""
    match = _HF_RESOLVE.match(onnx_url or "")
    if not match:
        return ""
    repo, ref, folder = match.groups()
    return f"{repo}/blob/{ref}/{folder}/MODEL_CARD"


def _classify(license_text: str, base: str) -> tuple[str, str]:
    if _NONCOMMERCIAL.search(license_text):
        return STATUS_RESTRICTED, f"The recordings are licensed for non-commercial or research use only ({license_text})."
    if base == LESSAC:
        return STATUS_RESTRICTED, (
            f"Fine-tuned from the Lessac voice, whose recordings are licensed for speech research only. {_UNSETTLED}"
        )
    if base == RYAN:
        return STATUS_RESTRICTED, (
            f"Fine-tuned from the Ryan voice, whose recordings are CC BY-NC-SA 4.0 (non-commercial). {_UNSETTLED}"
        )
    if base == SYNTHETIC_LESSAC:
        return STATUS_UNCLEAR, (
            "Trained on audio synthesized by a voice fine-tuned from the Lessac voice, and the card states no "
            "license. Whether that lineage carries over is unsettled. Check it before redistributing."
        )
    if _UNUSABLE.match(license_text):
        return STATUS_UNCLEAR, f"The model card does not state a usable license ('{license_text}'). Check it before redistributing."
    if base == OWN_VOICE:
        return STATUS_OPEN, (
            "Public-domain recordings by the voice's author. The unreleased base voice it was fine-tuned from "
            "is not identified in the card."
        )
    if base == UNKNOWN:
        return STATUS_UNCLEAR, "The model card does not identify the base voice, so the full lineage is not known."
    return STATUS_OPEN, "Permissive license stated in the model card; credit to the recording's author may be required."


def get_license_info(voice: Any) -> LicenseInfo:
    """Return the lineage notice for a catalog voice (any object with ``id`` and ``onnx_url``)."""
    voice_id = str(getattr(voice, "id", "") or "")
    card = model_card_url(getattr(voice, "onnx_url", ""))
    data = CARD_DATA.get(voice_id)
    if data is not None:
        license_text, base, newer = data
        status, note = _classify(license_text, base)
        return LicenseInfo(status, note, license_text, _BASE_LABEL[base], card, newer)
    repackaged = REPACKAGED_RESTRICTED.get(voice_id)
    if repackaged is not None:
        note = f"Repackaged copy of a voice whose recordings are licensed {repackaged}. {_UNSETTLED}"
        return LicenseInfo(STATUS_RESTRICTED, note, repackaged, "repackaged", card)
    return LicenseInfo(
        STATUS_UNREVIEWED,
        "License lineage not verified. Check the model card before redistributing this voice.",
        "",
        "",
        card,
    )


def license_tooltip(voice: Any) -> str:
    """Multi-line text for the voice's tooltip: recordings license, base voice, notice and card."""
    info = get_license_info(voice)
    lines = []
    if info.recordings_license:
        lines.append(f"Recordings license (model card): {info.recordings_license}")
    if info.base:
        lines.append(f"Base: {info.base}")
    lines.append(info.note)
    if info.newer_revision:
        lines.append(f"Newer upstream revision - {info.newer_revision}")
    if info.model_card_url:
        lines.append(f"Model card: {info.model_card_url}")
    lines.append(_NOT_LEGAL_ADVICE)
    # Qt does not wrap plain-text tooltips, so a long notice would stretch the tooltip past the window.
    wrapped = (
        textwrap.fill(line, width=_TOOLTIP_WIDTH, break_long_words=False, break_on_hyphens=False) for line in lines
    )
    return "\n".join(wrapped)
