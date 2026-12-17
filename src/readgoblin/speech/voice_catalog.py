"""
Voice Catalog and metadata definitions for ReadGoblin.

Provides a structured catalog of high-quality neural voice models, organized by language,
provider, and quality. Per-voice license lineage is tracked in ``readgoblin.speech.voice_licenses``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class VoiceProvider:
    """
    Representation of a TTS model provider or repository source.

    Attributes:
        id: Unique identifier for the provider (e.g. 'piper', 'sherpa').
        name: Display name of the provider.
        github_url: Official repository or homepage.
        license: Open-source license identifier (e.g. 'MIT', 'Apache-2.0').
        description: Brief description of the provider.
        is_custom: True if registered dynamically by the user.
        source_type: 'builtin', 'folder', or 'github'.
        source_path: Local folder path or remote URL.
    """

    id: str
    name: str
    github_url: str
    license: str
    description: str
    is_custom: bool = False
    source_type: str = "builtin"
    source_path: str = ""


BUILTIN_PROVIDERS: list[VoiceProvider] = [
    VoiceProvider(
        id="piper",
        name="Piper (Rhasspy / Nabu Casa)",
        github_url="https://github.com/rhasspy/piper",
        license="MIT",
        description="Fast, local neural text-to-speech engine using ONNX and VITS architecture.",
    ),
    VoiceProvider(
        id="sherpa",
        name="Sherpa-ONNX (k2-fsa)",
        github_url="https://github.com/k2-fsa/sherpa-onnx",
        license="Apache-2.0",
        description="Next-gen Kaldi speech processing and high-performance offline neural TTS.",
    ),
]


# The operating system's own voices (Windows SAPI5). This provider is not part of
# BUILTIN_PROVIDERS: it has no repository, no downloadable models and no files that
# ReadGoblin may delete, so it can only be switched on or off (master switch plus one
# switch per language). See readgoblin.speech.system_voices.
SYSTEM_PROVIDER_ID = "windows_sapi"
SYSTEM_DISABLED_LANGUAGES_KEY = f"provider_disabled_languages_{SYSTEM_PROVIDER_ID}"


@dataclass(frozen=True)
class CatalogVoice:
    """
    Metadata representation of an installable neural voice model.

    Attributes:
        id: Canonical voice identifier (e.g. 'es_ES-davefx-medium').
        name: Human-friendly speaker name (e.g. 'Davefx').
        language: ISO 639-1 language code (e.g. 'es', 'en', 'fr').
        language_name: Localized language name (e.g. 'Español', 'English').
        accent: Regional dialect or accent (e.g. 'España', 'México', 'US', 'UK').
        gender: Speaker gender category ('Female', 'Male', 'Neutral').
        provider: Organization or project maintaining the model (e.g. 'Piper / Nabu Casa').
        license: Open-source license identifier ('MIT', 'Apache-2.0').
        quality: Model quality level ('medium', 'high', 'low').
        size_mb: Approximate download size of the ONNX model in megabytes.
        onnx_url: Direct download link for the .onnx model weights.
        json_url: Direct download link for the .onnx.json config file.
        sample_text: Short preview sentence for the voice.
        github_url: Official repository or source URL for the provider/voice.
    """

    id: str
    name: str
    language: str
    language_name: str
    accent: str
    gender: str
    provider: str
    license: str
    quality: str
    size_mb: float
    onnx_url: str
    json_url: str
    sample_text: str = ""
    github_url: str = "https://github.com/rhasspy/piper"





def get_default_catalog() -> list[CatalogVoice]:
    """
    Return the curated list of neural voices in English, Spanish, French, German, Italian and Portuguese.

    The ``license`` field of each voice is a catalog label, not a verdict on the recordings the voice
    was trained on. The license lineage read from each voice's MODEL_CARD lives in
    ``readgoblin.speech.voice_licenses`` and is what the Voice Manager shows.
    """
    voices: list[CatalogVoice] = []

    voices.append(
        CatalogVoice(
            id="es_AR-daniela-high",
            name="Daniela (High)",
            language="es",
            language_name="Español",
            accent="Argentina",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="high",
            size_mb=108.9,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_AR/daniela/high/es_AR-daniela-high.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_AR/daniela/high/es_AR-daniela-high.onnx.json",
            sample_text="Voz neuronal Daniela (High) de Piper en Español.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_ES-carlfm-x_low",
            name="Carlfm (X Low)",
            language="es",
            language_name="Español",
            accent="Spain",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="x_low",
            size_mb=26.8,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/carlfm/x_low/es_ES-carlfm-x_low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/carlfm/x_low/es_ES-carlfm-x_low.onnx.json",
            sample_text="Voz neuronal Carlfm (X Low) de Piper en Español.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_ES-davefx-medium",
            name="Davefx (Medium)",
            language="es",
            language_name="Español",
            accent="Spain",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx.json",
            sample_text="Voz neuronal Davefx (Medium) de Piper en Español.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_ES-mls_10246-low",
            name="Mls 10246 (Low)",
            language="es",
            language_name="Español",
            accent="Spain",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/mls_10246/low/es_ES-mls_10246-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/mls_10246/low/es_ES-mls_10246-low.onnx.json",
            sample_text="Voz neuronal Mls 10246 (Low) de Piper en Español.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_ES-mls_9972-low",
            name="Mls 9972 (Low)",
            language="es",
            language_name="Español",
            accent="Spain",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/mls_9972/low/es_ES-mls_9972-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/mls_9972/low/es_ES-mls_9972-low.onnx.json",
            sample_text="Voz neuronal Mls 9972 (Low) de Piper en Español.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_ES-sharvard-medium",
            name="Sharvard (Medium)",
            language="es",
            language_name="Español",
            accent="Spain",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=73.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/sharvard/medium/es_ES-sharvard-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/sharvard/medium/es_ES-sharvard-medium.onnx.json",
            sample_text="Voz neuronal Sharvard (Medium) de Piper en Español.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_MX-ald-medium",
            name="Ald (Medium)",
            language="es",
            language_name="Español",
            accent="Mexico",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_MX/ald/medium/es_MX-ald-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_MX/ald/medium/es_MX-ald-medium.onnx.json",
            sample_text="Voz neuronal Ald (Medium) de Piper en Español.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_MX-ald-x_low",
            name="Ald (X Low)",
            language="es",
            language_name="Español",
            accent="Mexico",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="x_low",
            size_mb=20.0,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_MX/ald/x_low/es_MX-ald-x_low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_MX/ald/x_low/es_MX-ald-x_low.onnx.json",
            sample_text="Voz neuronal Ald (X Low) de Piper en Español.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_MX-claude-high",
            name="Claude (High)",
            language="es",
            language_name="Español",
            accent="Mexico",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="high",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_MX/claude/high/es_MX-claude-high.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_MX/claude/high/es_MX-claude-high.onnx.json",
            sample_text="Voz neuronal Claude (High) de Piper en Español.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-alan-low",
            name="Alan (Low)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/alan/low/en_GB-alan-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/alan/low/en_GB-alan-low.onnx.json",
            sample_text="Neural voice Alan (Low) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-alan-medium",
            name="Alan (Medium)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/alan/medium/en_GB-alan-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/alan/medium/en_GB-alan-medium.onnx.json",
            sample_text="Neural voice Alan (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-alba-medium",
            name="Alba (Medium)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/alba/medium/en_GB-alba-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/alba/medium/en_GB-alba-medium.onnx.json",
            sample_text="Neural voice Alba (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-aru-medium",
            name="Aru (Medium)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=73.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/aru/medium/en_GB-aru-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/aru/medium/en_GB-aru-medium.onnx.json",
            sample_text="Neural voice Aru (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-cori-high",
            name="Cori (High)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="high",
            size_mb=108.9,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/cori/high/en_GB-cori-high.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/cori/high/en_GB-cori-high.onnx.json",
            sample_text="Neural voice Cori (High) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-cori-medium",
            name="Cori (Medium)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.6,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/cori/medium/en_GB-cori-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/cori/medium/en_GB-cori-medium.onnx.json",
            sample_text="Neural voice Cori (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-jenny_dioco-medium",
            name="Jenny Dioco (Medium)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/jenny_dioco/medium/en_GB-jenny_dioco-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/jenny_dioco/medium/en_GB-jenny_dioco-medium.onnx.json",
            sample_text="Neural voice Jenny Dioco (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-northern_english_male-medium",
            name="Northern English Male (Medium)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/northern_english_male/medium/en_GB-northern_english_male-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/northern_english_male/medium/en_GB-northern_english_male-medium.onnx.json",
            sample_text="Neural voice Northern English Male (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-semaine-medium",
            name="Semaine (Medium)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=73.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/semaine/medium/en_GB-semaine-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/semaine/medium/en_GB-semaine-medium.onnx.json",
            sample_text="Neural voice Semaine (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-southern_english_female-low",
            name="Southern English Female (Low)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/southern_english_female/low/en_GB-southern_english_female-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/southern_english_female/low/en_GB-southern_english_female-low.onnx.json",
            sample_text="Neural voice Southern English Female (Low) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-vctk-medium",
            name="Vctk (Medium)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=73.4,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/vctk/medium/en_GB-vctk-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/vctk/medium/en_GB-vctk-medium.onnx.json",
            sample_text="Neural voice Vctk (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-amy-low",
            name="Amy (Low)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/low/en_US-amy-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/low/en_US-amy-low.onnx.json",
            sample_text="Neural voice Amy (Low) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-amy-medium",
            name="Amy (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/medium/en_US-amy-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/medium/en_US-amy-medium.onnx.json",
            sample_text="Neural voice Amy (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-arctic-medium",
            name="Arctic (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=73.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/arctic/medium/en_US-arctic-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/arctic/medium/en_US-arctic-medium.onnx.json",
            sample_text="Neural voice Arctic (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-bryce-medium",
            name="Bryce (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.6,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/bryce/medium/en_US-bryce-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/bryce/medium/en_US-bryce-medium.onnx.json",
            sample_text="Neural voice Bryce (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-danny-low",
            name="Danny (Low)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/danny/low/en_US-danny-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/danny/low/en_US-danny-low.onnx.json",
            sample_text="Neural voice Danny (Low) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-hfc_female-medium",
            name="Hfc Female (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/hfc_female/medium/en_US-hfc_female-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/hfc_female/medium/en_US-hfc_female-medium.onnx.json",
            sample_text="Neural voice Hfc Female (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-hfc_male-medium",
            name="Hfc Male (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/hfc_male/medium/en_US-hfc_male-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/hfc_male/medium/en_US-hfc_male-medium.onnx.json",
            sample_text="Neural voice Hfc Male (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-joe-medium",
            name="Joe (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/joe/medium/en_US-joe-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/joe/medium/en_US-joe-medium.onnx.json",
            sample_text="Neural voice Joe (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-john-medium",
            name="John (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.6,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/john/medium/en_US-john-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/john/medium/en_US-john-medium.onnx.json",
            sample_text="Neural voice John (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-kathleen-low",
            name="Kathleen (Low)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/kathleen/low/en_US-kathleen-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/kathleen/low/en_US-kathleen-low.onnx.json",
            sample_text="Neural voice Kathleen (Low) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-kristin-medium",
            name="Kristin (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.6,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/kristin/medium/en_US-kristin-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/kristin/medium/en_US-kristin-medium.onnx.json",
            sample_text="Neural voice Kristin (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-kusal-medium",
            name="Kusal (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/kusal/medium/en_US-kusal-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/kusal/medium/en_US-kusal-medium.onnx.json",
            sample_text="Neural voice Kusal (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-l2arctic-medium",
            name="L2Arctic (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=73.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/l2arctic/medium/en_US-l2arctic-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/l2arctic/medium/en_US-l2arctic-medium.onnx.json",
            sample_text="Neural voice L2Arctic (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-lessac-high",
            name="Lessac (High)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="high",
            size_mb=108.6,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/high/en_US-lessac-high.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/high/en_US-lessac-high.onnx.json",
            sample_text="Neural voice Lessac (High) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-lessac-low",
            name="Lessac (Low)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="low",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/low/en_US-lessac-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/low/en_US-lessac-low.onnx.json",
            sample_text="Neural voice Lessac (Low) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-lessac-medium",
            name="Lessac (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium/en_US-lessac-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json",
            sample_text="Neural voice Lessac (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-libritts-high",
            name="Libritts (High)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="high",
            size_mb=130.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/libritts/high/en_US-libritts-high.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/libritts/high/en_US-libritts-high.onnx.json",
            sample_text="Neural voice Libritts (High) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-libritts_r-medium",
            name="Libritts R (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=74.9,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/libritts_r/medium/en_US-libritts_r-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/libritts_r/medium/en_US-libritts_r-medium.onnx.json",
            sample_text="Neural voice Libritts R (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-ljspeech-high",
            name="Ljspeech (High)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="high",
            size_mb=108.9,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ljspeech/high/en_US-ljspeech-high.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ljspeech/high/en_US-ljspeech-high.onnx.json",
            sample_text="Neural voice Ljspeech (High) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-ljspeech-medium",
            name="Ljspeech (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Female",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.6,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ljspeech/medium/en_US-ljspeech-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ljspeech/medium/en_US-ljspeech-medium.onnx.json",
            sample_text="Neural voice Ljspeech (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-mike-medium",
            name="Mike (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/mike/medium/en_US-mike-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/mike/medium/en_US-mike-medium.onnx.json",
            sample_text="Neural voice Mike (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-norman-medium",
            name="Norman (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.6,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/norman/medium/en_US-norman-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/norman/medium/en_US-norman-medium.onnx.json",
            sample_text="Neural voice Norman (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-reza_ibrahim-medium",
            name="Reza Ibrahim (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.6,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/reza_ibrahim/medium/en_US-reza_ibrahim-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/reza_ibrahim/medium/en_US-reza_ibrahim-medium.onnx.json",
            sample_text="Neural voice Reza Ibrahim (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-ryan-high",
            name="Ryan (High)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="high",
            size_mb=115.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ryan/high/en_US-ryan-high.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ryan/high/en_US-ryan-high.onnx.json",
            sample_text="Neural voice Ryan (High) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-ryan-low",
            name="Ryan (Low)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ryan/low/en_US-ryan-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ryan/low/en_US-ryan-low.onnx.json",
            sample_text="Neural voice Ryan (Low) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-ryan-medium",
            name="Ryan (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.3,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ryan/medium/en_US-ryan-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ryan/medium/en_US-ryan-medium.onnx.json",
            sample_text="Neural voice Ryan (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-sam-medium",
            name="Sam (Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="MIT",
            quality="medium",
            size_mb=60.0,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/sam/medium/en_US-sam-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/sam/medium/en_US-sam-medium.onnx.json",
            sample_text="Neural voice Sam (Medium) by Piper in English.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    # ---------------------------------------------------------
    # FRENCH (Piper). The only French voice kept is tom-medium: the other upstream French voices are
    # fine-tuned from the Lessac or Ryan voices, and the current siwis-medium needs Piper 1.5+ (the
    # bundled piper.exe, 2023.11.14-2, rejects it). Verified to load with the bundled piper.exe.
    # ---------------------------------------------------------
    voices.append(
        CatalogVoice(
            id="fr_FR-tom-medium",
            name="Tom (Medium)",
            language="fr",
            language_name="Français",
            accent="France",
            gender="Male",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="AGPLv3",
            quality="medium",
            size_mb=60.6,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/tom/medium/fr_FR-tom-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/tom/medium/fr_FR-tom-medium.onnx.json",
            sample_text="Voix neuronale Tom (Medium) de Piper en français.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    # ---------------------------------------------------------
    # PIPER - German, Italian, Portuguese (Rhasspy / Nabu Casa)
    # Only voices whose phoneme map loads with the bundled Piper 2023.11.14-2 are listed: voices
    # retrained for Piper >= 1.5 ("Requires Piper 1.5 or higher" in the MODEL_CARD) are rejected by it.
    # Compatibility was checked on the phoneme map; only ramona-low, riccardo-x_low and edresson-low
    # were also run with piper.exe. Gender is 'Neutral' until each voice has been listened to.
    # ---------------------------------------------------------
    voices.append(
        CatalogVoice(
            id="de_DE-eva_k-x_low",
            name="Eva K (X-Low)",
            language="de",
            language_name="Deutsch",
            accent="Germany",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="See URL",
            quality="x_low",
            size_mb=19.7,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/eva_k/x_low/de_DE-eva_k-x_low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/eva_k/x_low/de_DE-eva_k-x_low.onnx.json",
            sample_text="Neuronale Stimme Eva K (X-Low) von Piper auf Deutsch.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="de_DE-karlsson-low",
            name="Karlsson (Low)",
            language="de",
            language_name="Deutsch",
            accent="Germany",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="See URL",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/karlsson/low/de_DE-karlsson-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/karlsson/low/de_DE-karlsson-low.onnx.json",
            sample_text="Neuronale Stimme Karlsson (Low) von Piper auf Deutsch.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="de_DE-kerstin-low",
            name="Kerstin (Low)",
            language="de",
            language_name="Deutsch",
            accent="Germany",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="CC0",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/kerstin/low/de_DE-kerstin-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/kerstin/low/de_DE-kerstin-low.onnx.json",
            sample_text="Neuronale Stimme Kerstin (Low) von Piper auf Deutsch.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="de_DE-mls-medium",
            name="MLS (Medium)",
            language="de",
            language_name="Deutsch",
            accent="Germany",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="CC-BY-4.0",
            quality="medium",
            size_mb=73.4,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/mls/medium/de_DE-mls-medium.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/mls/medium/de_DE-mls-medium.onnx.json",
            sample_text="Neuronale Stimme MLS (Medium) von Piper auf Deutsch.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="de_DE-pavoque-low",
            name="Pavoque (Low)",
            language="de",
            language_name="Deutsch",
            accent="Germany",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="CC BY-NC-SA 4.0",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/pavoque/low/de_DE-pavoque-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/pavoque/low/de_DE-pavoque-low.onnx.json",
            sample_text="Neuronale Stimme Pavoque (Low) von Piper auf Deutsch.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="de_DE-ramona-low",
            name="Ramona (Low)",
            language="de",
            language_name="Deutsch",
            accent="Germany",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="See URL",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/ramona/low/de_DE-ramona-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/ramona/low/de_DE-ramona-low.onnx.json",
            sample_text="Neuronale Stimme Ramona (Low) von Piper auf Deutsch.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="de_DE-thorsten-high",
            name="Thorsten (High)",
            language="de",
            language_name="Deutsch",
            accent="Germany",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="CC0",
            quality="high",
            size_mb=108.6,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/thorsten/high/de_DE-thorsten-high.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/thorsten/high/de_DE-thorsten-high.onnx.json",
            sample_text="Neuronale Stimme Thorsten (High) von Piper auf Deutsch.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="de_DE-thorsten-low",
            name="Thorsten (Low)",
            language="de",
            language_name="Deutsch",
            accent="Germany",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="CC0",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/thorsten/low/de_DE-thorsten-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/thorsten/low/de_DE-thorsten-low.onnx.json",
            sample_text="Neuronale Stimme Thorsten (Low) von Piper auf Deutsch.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="it_IT-riccardo-x_low",
            name="Riccardo (X-Low)",
            language="it",
            language_name="Italiano",
            accent="Italy",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="See URL",
            quality="x_low",
            size_mb=26.8,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/it/it_IT/riccardo/x_low/it_IT-riccardo-x_low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/it/it_IT/riccardo/x_low/it_IT-riccardo-x_low.onnx.json",
            sample_text="Voce neurale Riccardo (X-Low) di Piper in italiano.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    voices.append(
        CatalogVoice(
            id="pt_BR-edresson-low",
            name="Edresson (Low)",
            language="pt",
            language_name="Português",
            accent="Brazil",
            gender="Neutral",
            provider="Piper (Rhasspy / Nabu Casa)",
            license="CC BY 4.0",
            quality="low",
            size_mb=60.2,
            onnx_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/edresson/low/pt_BR-edresson-low.onnx",
            json_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/edresson/low/pt_BR-edresson-low.onnx.json",
            sample_text="Voz neural Edresson (Low) do Piper em português.",
            github_url="https://github.com/rhasspy/piper",
        )
    )

    # ---------------------------------------------------------
    # SHERPA-ONNX (k2-fsa) - Apache-2.0
    # ---------------------------------------------------------
    voices.append(
        CatalogVoice(
            id="es_ES-sherpa-sharvard-medium",
            name="Sharvard (Sherpa)",
            language="es",
            language_name="Español",
            accent="Spain",
            gender="Female",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="medium",
            size_mb=76.7,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-es_ES-sharvard-medium/resolve/main/es_ES-sharvard-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-es_ES-sharvard-medium/resolve/main/es_ES-sharvard-medium.onnx.json",
            sample_text="Síntesis de voz nítida en español de España con Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_MX-sherpa-ald-medium",
            name="Ald (Sherpa)",
            language="es",
            language_name="Español",
            accent="Mexico",
            gender="Male",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="medium",
            size_mb=63.2,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-es_MX-ald-medium/resolve/main/es_MX-ald-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-es_MX-ald-medium/resolve/main/es_MX-ald-medium.onnx.json",
            sample_text="Lectura fluida y nítida en español mexicano mediante Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-sherpa-amy-medium",
            name="Amy (Sherpa)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Female",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="medium",
            size_mb=63.2,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-en_US-amy-medium/resolve/main/en_US-amy-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-en_US-amy-medium/resolve/main/en_US-amy-medium.onnx.json",
            sample_text="Natural and clear English speech synthesis powered by Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_ES-sherpa-miro-high",
            name="Miro (Sherpa High)",
            language="es",
            language_name="Español",
            accent="Spain",
            gender="Male",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="high",
            size_mb=105.4,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-es_ES-miro-high/resolve/main/es_ES-miro-high.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-es_ES-miro-high/resolve/main/es_ES-miro-high.onnx.json",
            sample_text="Voz de alta fidelidad Miro en español de España con Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_ES-sherpa-carlfm-x_low",
            name="Carlfm (Sherpa X-Low)",
            language="es",
            language_name="Español",
            accent="Spain",
            gender="Male",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="x_low",
            size_mb=26.8,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-es_ES-carlfm-x_low/resolve/main/es_ES-carlfm-x_low.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-es_ES-carlfm-x_low/resolve/main/es_ES-carlfm-x_low.onnx.json",
            sample_text="Voz Carlfm en español de España con Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="es_ES-sherpa-davefx-medium",
            name="Davefx (Sherpa Medium)",
            language="es",
            language_name="Español",
            accent="Spain",
            gender="Male",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="medium",
            size_mb=63.2,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-es_ES-davefx-medium/resolve/main/es_ES-davefx-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-es_ES-davefx-medium/resolve/main/es_ES-davefx-medium.onnx.json",
            sample_text="Voz Davefx en español de España con Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-sherpa-lessac-medium",
            name="Lessac (Sherpa Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Female",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="medium",
            size_mb=63.2,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-en_US-lessac-medium/resolve/main/en_US-lessac-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-en_US-lessac-medium/resolve/main/en_US-lessac-medium.onnx.json",
            sample_text="Natural English Lessac medium voice synthesized with Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-sherpa-lessac-high",
            name="Lessac (Sherpa High)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Female",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="high",
            size_mb=110.5,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-en_US-lessac-high/resolve/main/en_US-lessac-high.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-en_US-lessac-high/resolve/main/en_US-lessac-high.onnx.json",
            sample_text="High-fidelity English Lessac voice synthesized with Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_US-sherpa-ryan-medium",
            name="Ryan (Sherpa Medium)",
            language="en",
            language_name="English",
            accent="United States",
            gender="Male",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="medium",
            size_mb=63.2,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-en_US-ryan-medium/resolve/main/en_US-ryan-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-en_US-ryan-medium/resolve/main/en_US-ryan-medium.onnx.json",
            sample_text="Natural English Ryan male voice powered by Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-sherpa-alan-medium",
            name="Alan (Sherpa GB Medium)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Male",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="medium",
            size_mb=63.2,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-en_GB-alan-medium/resolve/main/en_GB-alan-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-en_GB-alan-medium/resolve/main/en_GB-alan-medium.onnx.json",
            sample_text="British English speech synthesis powered by Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-sherpa-jenny_dioco-medium",
            name="Jenny (Sherpa GB Medium)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Female",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="medium",
            size_mb=63.2,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-en_GB-jenny_dioco-medium/resolve/main/en_GB-jenny_dioco-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-en_GB-jenny_dioco-medium/resolve/main/en_GB-jenny_dioco-medium.onnx.json",
            sample_text="British English female speech synthesis powered by Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="en_GB-sherpa-vctk-medium",
            name="VCTK (Sherpa GB Multi)",
            language="en",
            language_name="English",
            accent="Great Britain",
            gender="Neutral",
            provider="Sherpa-ONNX (k2-fsa)",
            license="Apache-2.0",
            quality="medium",
            size_mb=70.4,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-en_GB-vctk-medium/resolve/main/en_GB-vctk-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-en_GB-vctk-medium/resolve/main/en_GB-vctk-medium.onnx.json",
            sample_text="Multi-speaker British English neural voice synthesized by Sherpa-ONNX.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    # Sherpa repackages of French, Italian and Portuguese voices (csukuangfj/vits-piper-*). They load in the
    # old format, so they work where the bundled Piper rejects the same voices. The license label is the one
    # on each repackage's MODEL_CARD (not Apache-2.0, which only covers the engine); lineage notices live in
    # voice_licenses.CARD_DATA. Gender is 'Neutral' until each voice has been listened to; none was run yet.
    voices.append(
        CatalogVoice(
            id="fr_FR-sherpa-mls-medium",
            name="MLS (Sherpa Medium)",
            language="fr",
            language_name="Français",
            accent="France",
            gender="Neutral",
            provider="Sherpa-ONNX (k2-fsa)",
            license="CC BY 4.0",
            quality="medium",
            size_mb=76.7,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-fr_FR-mls-medium/resolve/main/fr_FR-mls-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-fr_FR-mls-medium/resolve/main/fr_FR-mls-medium.onnx.json",
            sample_text="Voix neuronale MLS de Sherpa-ONNX en français.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="fr_FR-sherpa-siwis-medium",
            name="Siwis (Sherpa Medium)",
            language="fr",
            language_name="Français",
            accent="France",
            gender="Neutral",
            provider="Sherpa-ONNX (k2-fsa)",
            license="CC BY 4.0",
            quality="medium",
            size_mb=63.2,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-fr_FR-siwis-medium/resolve/main/fr_FR-siwis-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-fr_FR-siwis-medium/resolve/main/fr_FR-siwis-medium.onnx.json",
            sample_text="Voix neuronale Siwis de Sherpa-ONNX en français.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="it_IT-sherpa-paola-medium",
            name="Paola (Sherpa Medium)",
            language="it",
            language_name="Italiano",
            accent="Italy",
            gender="Neutral",
            provider="Sherpa-ONNX (k2-fsa)",
            license="See URL",
            quality="medium",
            size_mb=63.5,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-it_IT-paola-medium/resolve/main/it_IT-paola-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-it_IT-paola-medium/resolve/main/it_IT-paola-medium.onnx.json",
            sample_text="Voce neurale Paola di Sherpa-ONNX in italiano.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="pt_BR-sherpa-cadu-medium",
            name="Cadu (Sherpa Medium)",
            language="pt",
            language_name="Português",
            accent="Brazil",
            gender="Neutral",
            provider="Sherpa-ONNX (k2-fsa)",
            license="CC0",
            quality="medium",
            size_mb=63.0,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-pt_BR-cadu-medium/resolve/main/pt_BR-cadu-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-pt_BR-cadu-medium/resolve/main/pt_BR-cadu-medium.onnx.json",
            sample_text="Voz neural Cadu do Sherpa-ONNX em português do Brasil.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="pt_BR-sherpa-faber-medium",
            name="Faber (Sherpa Medium)",
            language="pt",
            language_name="Português",
            accent="Brazil",
            gender="Neutral",
            provider="Sherpa-ONNX (k2-fsa)",
            license="CC0",
            quality="medium",
            size_mb=63.2,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-pt_BR-faber-medium/resolve/main/pt_BR-faber-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-pt_BR-faber-medium/resolve/main/pt_BR-faber-medium.onnx.json",
            sample_text="Voz neural Faber do Sherpa-ONNX em português do Brasil.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="pt_BR-sherpa-jeff-medium",
            name="Jeff (Sherpa Medium)",
            language="pt",
            language_name="Português",
            accent="Brazil",
            gender="Neutral",
            provider="Sherpa-ONNX (k2-fsa)",
            license="CC0",
            quality="medium",
            size_mb=63.0,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-pt_BR-jeff-medium/resolve/main/pt_BR-jeff-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-pt_BR-jeff-medium/resolve/main/pt_BR-jeff-medium.onnx.json",
            sample_text="Voz neural Jeff do Sherpa-ONNX em português do Brasil.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    voices.append(
        CatalogVoice(
            id="pt_PT-sherpa-tugao-medium",
            name="Tugão (Sherpa Medium)",
            language="pt",
            language_name="Português",
            accent="Portugal",
            gender="Neutral",
            provider="Sherpa-ONNX (k2-fsa)",
            license="CC0",
            quality="medium",
            size_mb=63.2,
            onnx_url="https://huggingface.co/csukuangfj/vits-piper-pt_PT-tugao-medium/resolve/main/pt_PT-tugao-medium.onnx",
            json_url="https://huggingface.co/csukuangfj/vits-piper-pt_PT-tugao-medium/resolve/main/pt_PT-tugao-medium.onnx.json",
            sample_text="Voz neural Tugão do Sherpa-ONNX em português de Portugal.",
            github_url="https://github.com/k2-fsa/sherpa-onnx",
        )
    )

    return voices


DEFAULT_VOICE_CATALOG: list[CatalogVoice] = get_default_catalog()


def is_voice_installed(voice_id: str, voices_dir: Path | str | list[Path] | None = None) -> bool:
    """
    Check if a voice model and its JSON configuration are present locally.
    Checks direct directory paths, recursive subdirectories, and custom provider folders.

    Args:
        voice_id: Canonical voice identifier (e.g. 'es_ES-davefx-medium').
        voices_dir: Optional path or list of paths to check. If None, checks default voices dirs.

    Returns:
        True if the voice model exists locally, False otherwise.
    """
    if voices_dir is None:
        from readgoblin.app.paths import bundled_voices_dirs, project_root
        from readgoblin.speech.voices import get_voices_dir

        # Legacy install folder next to the app, not relative to whatever the working directory is.
        dirs = [get_voices_dir(), *bundled_voices_dirs(), (project_root() / "piper").resolve()]
    elif isinstance(voices_dir, (list, tuple)):
        dirs = [Path(d) for d in voices_dir]
    else:
        dirs = [Path(voices_dir)]

    try:
        for cp in load_custom_providers():
            if cp.source_type == "folder" and cp.source_path:
                cp_p = Path(cp.source_path).resolve()
                if cp_p.is_dir() and cp_p not in dirs:
                    dirs.append(cp_p)
    except Exception:
        pass

    for d in dirs:
        if not d.is_dir():
            continue
        # Direct check
        onnx_file = d / f"{voice_id}.onnx"
        json_file = (d / f"{voice_id}.onnx.json").is_file() or (d / f"{voice_id}.json").is_file()
        if onnx_file.is_file() and json_file:
            return True
        # Recursive check (subdirectories)
        try:
            for onnx_p in d.glob(f"**/{voice_id}.onnx"):
                if (onnx_p.parent / f"{voice_id}.onnx.json").is_file() or (onnx_p.parent / f"{voice_id}.json").is_file():
                    return True
        except Exception:
            pass
    return False


def uninstall_voice(voice_id: str, voices_dir: Path | str | list[Path] | None = None) -> bool:
    """
    Remove local .onnx and .onnx.json files for an installed voice model.

    Args:
        voice_id: Canonical voice identifier (e.g. 'es_ES-davefx-medium').
        voices_dir: Optional directory or list of directories to check.

    Returns:
        True if at least one model file was successfully deleted, False otherwise.
    """
    import logging

    from readgoblin.app.paths import bundled_voices_dirs

    bundled_dirs = [b.resolve() for b in bundled_voices_dirs()]

    def _is_in_bundled(p: Path) -> bool:
        try:
            rp = p.resolve()
            for bd in bundled_dirs:
                if rp == bd or bd in rp.parents:
                    return True
        except Exception:
            pass
        return False

    if voices_dir is None:
        from readgoblin.app.paths import project_root
        from readgoblin.speech.voices import get_voices_dir

        dirs = [get_voices_dir(), (project_root() / "piper").resolve()]
    elif isinstance(voices_dir, (list, tuple)):
        dirs = [Path(d) for d in voices_dir]
    else:
        dirs = [Path(voices_dir)]

    try:
        for cp in load_custom_providers():
            if cp.source_type == "folder" and cp.source_path:
                cp_p = Path(cp.source_path).resolve()
                if cp_p.is_dir() and cp_p not in dirs:
                    dirs.append(cp_p)
    except Exception:
        pass

    dirs = [d for d in dirs if not _is_in_bundled(d)]

    deleted_any = False
    for d in dirs:
        if not d.is_dir() or _is_in_bundled(d):
            continue
        # Unlink .onnx first: if locked by OS/runtime, do not delete .json
        onnx_file = d / f"{voice_id}.onnx"
        if onnx_file.is_file() and not _is_in_bundled(onnx_file):
            try:
                onnx_file.unlink()
                deleted_any = True
                try:
                    from readgoblin.speech.piper_engine import _CHECKED_PIPER_CONFIGS

                    _CHECKED_PIPER_CONFIGS.discard(str(onnx_file))
                except Exception:
                    pass
            except PermissionError:
                continue
            except Exception:
                pass

        if not onnx_file.is_file():
            for suffix in (".onnx.json", ".json", ".onnx.json.bak", ".json.bak"):
                f = d / f"{voice_id}{suffix}"
                if f.is_file() and not _is_in_bundled(f):
                    try:
                        f.unlink()
                        deleted_any = True
                    except Exception:
                        pass
        try:
            for sub_f in list(d.glob(f"**/{voice_id}.onnx")):
                if not _is_in_bundled(sub_f):
                    try:
                        sub_f.unlink()
                        deleted_any = True
                    except Exception:
                        pass
            for suffix in (".onnx.json", ".json", ".onnx.json.bak", ".json.bak"):
                for sub_f in list(d.glob(f"**/{voice_id}{suffix}")):
                    # Keep the config of a model that could not be removed (e.g. locked by the OS).
                    if sub_f.parent != d and (sub_f.parent / f"{voice_id}.onnx").is_file():
                        continue
                    if not _is_in_bundled(sub_f):
                        try:
                            sub_f.unlink()
                            deleted_any = True
                        except Exception:
                            pass
        except Exception:
            pass

    if not deleted_any:
        exists_in_bundled = False
        for bd in bundled_dirs:
            if not bd.is_dir():
                continue
            if (bd / f"{voice_id}.onnx").is_file() or any(bd.glob(f"**/{voice_id}.onnx")):
                exists_in_bundled = True
                break
        if exists_in_bundled:
            logging.getLogger(__name__).info("bundled voice, cannot uninstall: %s", voice_id)
            return False

    return deleted_any


def is_provider_enabled(provider_id: str) -> bool:
    """Check whether a provider is connected/enabled (default True)."""
    try:
        from readgoblin.app.settings import app_settings

        settings = app_settings()
        val = settings.value(f"provider_enabled_{provider_id}", True)
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            return val.lower() in ("true", "1", "yes")
        return bool(val)
    except Exception:
        return True


def set_provider_enabled(provider_id: str, enabled: bool) -> None:
    """Set whether a provider is connected/enabled."""
    try:
        from readgoblin.app.settings import app_settings

        settings = app_settings()
        settings.setValue(f"provider_enabled_{provider_id}", bool(enabled))
    except Exception:
        pass


def get_deleted_providers() -> set[str]:
    """Return set of provider IDs that the user has uninstalled/deleted."""
    try:
        import json

        from readgoblin.app.settings import app_settings

        settings = app_settings()
        raw = settings.value("deleted_providers", "[]")
        if isinstance(raw, str):
            try:
                data = json.loads(raw)
            except Exception:
                data = []
        elif isinstance(raw, (list, set)):
            data = list(raw)
        else:
            data = []
        # The system provider can never be deleted, even if the stored list was tampered with.
        return {str(d) for d in data} - {SYSTEM_PROVIDER_ID}
    except Exception:
        return set()


def _provider_matches(voice_provider: str, provider: VoiceProvider) -> bool:
    """True when a voice's provider label is exactly this provider's name or id (case-insensitive).

    Matching must be exact: a substring test lets a short custom provider name such as "a" or
    "Piper" claim (and, on deletion, uninstall) every official voice.
    """
    label = (voice_provider or "").strip().lower()
    if not label:
        return False
    return label in (provider.name.strip().lower(), provider.id.strip().lower())


def is_voice_provider_enabled(provider_name: str) -> bool:
    """Check if the given provider name or ID is currently enabled and not deleted."""
    deleted = get_deleted_providers()
    for p in (*BUILTIN_PROVIDERS, *load_custom_providers()):
        if _provider_matches(provider_name, p):
            if p.id in deleted:
                return False
            if not is_provider_enabled(p.id):
                return False
    return True


def filter_catalog(
    voices: list[CatalogVoice] | None = None,
    language: str | None = None,
    provider: str | None = None,
    query: str | None = None,
    language_code: str | None = None,
    only_enabled: bool = False,
    status: str | None = None,
    voices_dir: Path | str | list[Path] | None = None,
) -> list[CatalogVoice]:
    """
    Filter the voice catalog by language code, provider, status (installed/downloadable), and search query.

    Args:
        voices: Source list of CatalogVoice items (defaults to DEFAULT_VOICE_CATALOG).
        language: Optional language filter ('all', or ISO code like 'es', 'en').
        provider: Optional provider name ('all', or provider substring).
        query: Optional free-text search query.
        language_code: Alias for language parameter.
        only_enabled: If True, exclude voices whose provider is currently disconnected/disabled.
        status: Optional installation status filter ('all', 'installed', 'downloadable').
        voices_dir: Optional custom voices directory.

    Returns:
        Filtered list of CatalogVoice instances.
    """
    result = DEFAULT_VOICE_CATALOG if voices is None else voices
    if only_enabled:
        result = [v for v in result if is_voice_provider_enabled(v.provider)]

    lang = language_code if language_code is not None else language
    if lang and lang != "all":
        result = [
            v
            for v in result
            if v.language == lang
            or v.language.startswith(f"{lang}_")
            or v.language.startswith(f"{lang}-")
        ]

    if provider and provider != "all":
        result = [v for v in result if provider.lower() in v.provider.lower()]

    if status and status.lower() != "all":
        st = status.lower()
        if st in ("installed", "installed_only"):
            result = [v for v in result if is_voice_installed(v.id, voices_dir)]
        elif st in ("downloadable", "available", "not_installed"):
            result = [v for v in result if not is_voice_installed(v.id, voices_dir)]

    if query and query.strip():
        q = query.strip().lower()
        result = [
            v
            for v in result
            if q in v.name.lower()
            or q in v.id.lower()
            or q in v.accent.lower()
            or q in v.language_name.lower()
            or q in v.gender.lower()
        ]

    return result


def get_available_languages(voices: list[CatalogVoice] | None = None) -> list[tuple[str, str]]:
    """
    Extract unique languages from a voice catalog.

    Returns:
        List of (code, display_name) tuples sorted alphabetically.
    """
    src = DEFAULT_VOICE_CATALOG if voices is None else voices
    seen: dict[str, str] = {}
    for v in src:
        if v.language not in seen:
            seen[v.language] = v.language_name
    return sorted(seen.items(), key=lambda x: x[1])


def get_available_providers(voices: list[CatalogVoice] | None = None, only_enabled: bool = False) -> list[str]:
    """Extract unique provider names from a voice catalog, combining built-in and registered providers, excluding deleted."""
    deleted = get_deleted_providers()
    names: set[str] = set()
    for p in BUILTIN_PROVIDERS:
        if p.id in deleted:
            continue
        if not only_enabled or is_provider_enabled(p.id):
            names.add(p.name)
    for p in load_custom_providers():
        if p.id in deleted:
            continue
        if not only_enabled or is_provider_enabled(p.id):
            names.add(p.name)
    src = DEFAULT_VOICE_CATALOG if voices is None else voices
    for v in src:
        v_prov_low = v.provider.lower()
        if any(p.id in deleted and (p.id in v_prov_low or p.name.lower() in v_prov_low) for p in BUILTIN_PROVIDERS):
            continue
        if not only_enabled or is_voice_provider_enabled(v.provider):
            names.add(v.provider)
    return sorted(names)


def load_custom_providers() -> list[VoiceProvider]:
    """Load user-defined custom voice providers from persistent settings."""
    try:
        import json

        from readgoblin.app.settings import app_settings

        settings = app_settings()
        raw = settings.value("custom_voice_providers", "[]")
        if isinstance(raw, str):
            data = json.loads(raw)
        elif isinstance(raw, list):
            data = raw
        else:
            data = []
        providers: list[VoiceProvider] = []
        for item in data:
            if isinstance(item, dict):
                providers.append(
                    VoiceProvider(
                        id=item.get("id", ""),
                        name=item.get("name", "Custom Provider"),
                        github_url=item.get("github_url", ""),
                        license=item.get("license", "Apache-2.0"),
                        description=item.get("description", ""),
                        is_custom=True,
                        source_type=item.get("source_type", "folder"),
                        source_path=item.get("source_path", ""),
                    )
                )
        return providers
    except Exception:
        return []


def save_custom_providers(providers: list[VoiceProvider]) -> None:
    """Save user-defined custom voice providers to persistent settings."""
    try:
        import json

        from readgoblin.app.settings import app_settings

        settings = app_settings()
        data = [
            {
                "id": p.id,
                "name": p.name,
                "github_url": p.github_url,
                "license": p.license,
                "description": p.description,
                "is_custom": True,
                "source_type": p.source_type,
                "source_path": p.source_path,
            }
            for p in providers
            if p.is_custom
        ]
        settings.setValue("custom_voice_providers", json.dumps(data))
    except Exception:
        pass


def add_custom_provider(provider: VoiceProvider) -> None:
    """Register or update a custom voice provider."""
    current = load_custom_providers()
    updated = [p for p in current if p.id != provider.id]
    updated.append(provider)
    save_custom_providers(updated)


def remove_custom_provider(provider_id: str) -> None:
    """Unregister a custom voice provider by ID."""
    current = load_custom_providers()
    updated = [p for p in current if p.id != provider_id]
    save_custom_providers(updated)


DEFAULT_PROVIDER_URLS: dict[str, str] = {
    "piper": "https://github.com/rhasspy/piper",
    "sherpa": "https://github.com/k2-fsa/sherpa-onnx",
}


def get_provider_repo_url(provider_id: str, default_url: str = "") -> str:
    """Get the active repository URL for a provider, including any user edits."""
    try:
        import json

        from readgoblin.app.settings import app_settings

        settings = app_settings()
        raw = settings.value("provider_repo_overrides", "{}")
        if isinstance(raw, str):
            try:
                overrides = json.loads(raw)
            except Exception:
                overrides = {}
        elif isinstance(raw, dict):
            overrides = raw
        else:
            overrides = {}
        if overrides.get(provider_id):
            return str(overrides[provider_id])
    except Exception:
        pass
    return default_url or DEFAULT_PROVIDER_URLS.get(provider_id, "")


def set_provider_repo_url(provider_id: str, new_url: str) -> None:
    """Save user-edited repository URL for a provider."""
    try:
        import json

        from readgoblin.app.settings import app_settings

        settings = app_settings()
        raw = settings.value("provider_repo_overrides", "{}")
        if isinstance(raw, str):
            try:
                overrides = json.loads(raw)
            except Exception:
                overrides = {}
        elif isinstance(raw, dict):
            overrides = dict(raw)
        else:
            overrides = {}

        overrides[provider_id] = new_url.strip()
        settings.setValue("provider_repo_overrides", json.dumps(overrides))
    except Exception:
        pass


def restore_provider_repo_url(provider_id: str) -> str:
    """Restore the original default repository URL for a provider, clearing user edits."""
    default_url = DEFAULT_PROVIDER_URLS.get(provider_id, "")
    try:
        import json

        from readgoblin.app.settings import app_settings

        settings = app_settings()
        raw = settings.value("provider_repo_overrides", "{}")
        if isinstance(raw, str):
            try:
                overrides = json.loads(raw)
            except Exception:
                overrides = {}
        elif isinstance(raw, dict):
            overrides = dict(raw)
        else:
            overrides = {}

        if provider_id in overrides:
            del overrides[provider_id]
            settings.setValue("provider_repo_overrides", json.dumps(overrides))
    except Exception:
        pass
    return default_url


def is_provider_repo_modified(provider_id: str, current_url: str = "") -> bool:
    """Check if the provider repository URL differs from its factory default."""
    default = DEFAULT_PROVIDER_URLS.get(provider_id, "")
    if not default:
        return False
    active = current_url or get_provider_repo_url(provider_id)
    return active.strip() != default.strip()


DEFAULT_PROVIDER_SOURCES: dict[str, str] = {
    "piper": "https://huggingface.co/rhasspy/piper-voices/tree/main",
    "sherpa": "https://huggingface.co/csukuangfj",
}


def get_provider_source_url(provider_id: str, default_url: str = "") -> str:
    """Get the active model source / download URL (e.g. HuggingFace) for a provider."""
    try:
        import json

        from readgoblin.app.settings import app_settings

        settings = app_settings()
        raw = settings.value("provider_source_overrides", "{}")
        if isinstance(raw, str):
            try:
                overrides = json.loads(raw)
            except Exception:
                overrides = {}
        elif isinstance(raw, dict):
            overrides = raw
        else:
            overrides = {}
        if overrides.get(provider_id):
            return str(overrides[provider_id])
    except Exception:
        pass
    return default_url or DEFAULT_PROVIDER_SOURCES.get(provider_id, "")


def set_provider_source_url(provider_id: str, new_url: str) -> None:
    """Save user-edited model source URL for a provider."""
    try:
        import json

        from readgoblin.app.settings import app_settings

        settings = app_settings()
        raw = settings.value("provider_source_overrides", "{}")
        if isinstance(raw, str):
            try:
                overrides = json.loads(raw)
            except Exception:
                overrides = {}
        elif isinstance(raw, dict):
            overrides = dict(raw)
        else:
            overrides = {}

        overrides[provider_id] = new_url.strip()
        settings.setValue("provider_source_overrides", json.dumps(overrides))
    except Exception:
        pass


def restore_provider_source_url(provider_id: str) -> str:
    """Restore the original default model source URL for a provider."""
    default_url = DEFAULT_PROVIDER_SOURCES.get(provider_id, "")
    try:
        import json

        from readgoblin.app.settings import app_settings

        settings = app_settings()
        raw = settings.value("provider_source_overrides", "{}")
        if isinstance(raw, str):
            try:
                overrides = json.loads(raw)
            except Exception:
                overrides = {}
        elif isinstance(raw, dict):
            overrides = dict(raw)
        else:
            overrides = {}

        if provider_id in overrides:
            del overrides[provider_id]
            settings.setValue("provider_source_overrides", json.dumps(overrides))
    except Exception:
        pass
    return default_url


def is_provider_source_modified(provider_id: str, current_url: str = "") -> bool:
    """Check if the provider source URL differs from its factory default."""
    default = DEFAULT_PROVIDER_SOURCES.get(provider_id, "")
    if not default:
        return False
    active = current_url or get_provider_source_url(provider_id)
    return active.strip() != default.strip()


def restore_all_provider_defaults() -> None:
    """Restore all providers to enabled state and clear all custom URL/source overrides, custom providers, and deletions."""
    try:
        from readgoblin.app.settings import app_settings

        settings = app_settings()
        settings.remove("provider_repo_overrides")
        settings.remove("provider_source_overrides")
        settings.remove("custom_voice_providers")
        settings.remove("deleted_providers")
        for p in BUILTIN_PROVIDERS:
            settings.setValue(f"provider_enabled_{p.id}", True)
        for cp in load_custom_providers():
            settings.setValue(f"provider_enabled_{cp.id}", True)
        settings.setValue(f"provider_enabled_{SYSTEM_PROVIDER_ID}", True)
        settings.remove(SYSTEM_DISABLED_LANGUAGES_KEY)
        settings.sync()
    except Exception:
        pass


def uninstall_provider_voices(provider_id: str, voices_dir: Path | str | list[Path] | None = None) -> int:
    """
    Remove all installed voice models (.onnx and .onnx.json) associated with a given provider.

    Args:
        provider_id: Unique provider ID (e.g. 'piper', 'sherpa', or custom provider ID).
        voices_dir: Optional directory or list of directories where voices are installed.

    Returns:
        Number of distinct voice models uninstalled from disk.
    """
    pid_low = provider_id.strip().lower()
    if pid_low == SYSTEM_PROVIDER_ID:
        return 0  # OS voices are not ReadGoblin files: nothing to uninstall.
    targets = [p for p in (*BUILTIN_PROVIDERS, *load_custom_providers()) if p.id.strip().lower() == pid_low]
    if not targets:
        return 0

    # A provider only ever removes its own voices: built-in providers the catalog entries that carry
    # their name, custom providers the models found in their own folder (never official voices).
    voices_by_id: dict[str, CatalogVoice] = {}
    for t in targets:
        if t.is_custom:
            if t.source_type == "folder" and t.source_path:
                for v in scan_local_provider_folder(t.source_path, t.name):
                    voices_by_id.setdefault(v.id, v)
        else:
            for v in DEFAULT_VOICE_CATALOG:
                if _provider_matches(v.provider, t):
                    voices_by_id.setdefault(v.id, v)

    deleted_count = 0
    for v in voices_by_id.values():
        if uninstall_voice(v.id, voices_dir):
            deleted_count += 1
    return deleted_count


def delete_provider(provider_id: str, voices_dir: Path | str | list[Path] | None = None) -> int:
    """
    Uninstall and delete a provider:
    1. Uninstalls all installed voice models of this provider from disk.
    2. If custom, unregisters the custom provider.
    3. Adds provider ID to persistent deleted_providers list.

    Returns:
        Number of uninstalled voice models.
    """
    if provider_id.strip().lower() == SYSTEM_PROVIDER_ID:
        return 0  # The system provider can be switched off, never deleted.
    deleted_voices = uninstall_provider_voices(provider_id, voices_dir)
    remove_custom_provider(provider_id)

    try:
        import json

        from readgoblin.app.settings import app_settings

        settings = app_settings()
        deleted = get_deleted_providers()
        deleted.add(provider_id)
        settings.setValue("deleted_providers", json.dumps(list(deleted)))
        settings.sync()
    except Exception:
        pass

    return deleted_voices


def get_all_providers() -> list[VoiceProvider]:
    """Return all voice providers with any user-edited repository URLs applied, omitting deleted providers."""
    deleted = get_deleted_providers()
    providers: list[VoiceProvider] = []
    for p in BUILTIN_PROVIDERS:
        if p.id in deleted:
            continue
        active_url = get_provider_repo_url(p.id, p.github_url)
        providers.append(
            VoiceProvider(
                id=p.id,
                name=p.name,
                github_url=active_url,
                license=p.license,
                description=p.description,
                is_custom=False,
                source_type="builtin",
                source_path=p.source_path,
            )
        )
    for cp in load_custom_providers():
        if cp.id in deleted:
            continue
        active_url = get_provider_repo_url(cp.id, cp.github_url or cp.source_path)
        providers.append(
            VoiceProvider(
                id=cp.id,
                name=cp.name,
                github_url=active_url,
                license=cp.license,
                description=cp.description,
                is_custom=True,
                source_type=cp.source_type,
                source_path=active_url if cp.source_type == "folder" else cp.source_path,
            )
        )
    return providers


def scan_local_provider_folder(folder_path: str | Path, provider_name: str = "") -> list[CatalogVoice]:
    """
    Scan a local folder and convert discovered .onnx models into CatalogVoice instances.
    """
    p = Path(folder_path).resolve()
    if not p.is_dir():
        return []
    from readgoblin.speech.voices import infer_language_from_path_or_name

    discovered: list[CatalogVoice] = []
    prov_name = provider_name or f"Carpeta: {p.name}"

    for onnx_file in sorted(p.glob("*.onnx")):
        vid = onnx_file.stem
        lang = infer_language_from_path_or_name(onnx_file)
        lang_name = "Español" if lang == "es" else ("English" if lang == "en" else lang.upper())
        try:
            size_mb = round(onnx_file.stat().st_size / (1024 * 1024), 1)
        except OSError:
            size_mb = 0.0
        json_file = onnx_file.with_suffix(".onnx.json")

        discovered.append(
            CatalogVoice(
                id=vid,
                name=f"{vid} (Local)",
                language=lang,
                language_name=lang_name,
                accent="Local",
                gender="Neutral",
                provider=prov_name,
                license="Local / Custom",
                quality="custom",
                size_mb=size_mb,
                onnx_url=onnx_file.as_uri(),
                json_url=json_file.as_uri() if json_file.exists() else "",
                sample_text=f"Voz local importada desde {p.name}.",
                github_url="",
            )
        )
    return discovered


def get_full_catalog() -> list[CatalogVoice]:
    """
    Get the complete voice catalog including default online models
    and any voices discovered in local folder providers, excluding deleted providers.
    """
    deleted = get_deleted_providers()
    voices: list[CatalogVoice] = []
    for v in DEFAULT_VOICE_CATALOG:
        v_prov_low = v.provider.lower()
        if any(p.id in deleted and (p.id in v_prov_low or p.name.lower() in v_prov_low) for p in BUILTIN_PROVIDERS):
            continue
        voices.append(v)

    custom_provs = load_custom_providers()
    for cp in custom_provs:
        if cp.id in deleted:
            continue
        if cp.source_type == "folder" and cp.source_path:
            voices.extend(scan_local_provider_folder(cp.source_path, cp.name))
    return voices
