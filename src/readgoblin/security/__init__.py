"""
Security and validation module for ReadGoblin.
"""

from readgoblin.security.download_guard import (
    ALLOWED_TRANSLATION_DOMAINS,
    ALLOWED_VOICE_DOMAINS,
    DANGEROUS_EXTENSIONS,
    MAX_ARGOS_BYTES,
    MAX_JSON_BYTES,
    MAX_ONNX_BYTES,
    SafeRedirectHandler,
    SecurityValidationError,
    create_safe_opener,
    validate_argosmodel_asset,
    validate_download_url,
    validate_downloaded_asset,
    validate_json_asset,
    validate_onnx_asset,
    validate_provider_source_input,
)

__all__ = [
    "ALLOWED_TRANSLATION_DOMAINS",
    "ALLOWED_VOICE_DOMAINS",
    "DANGEROUS_EXTENSIONS",
    "MAX_ARGOS_BYTES",
    "MAX_JSON_BYTES",
    "MAX_ONNX_BYTES",
    "SafeRedirectHandler",
    "SecurityValidationError",
    "create_safe_opener",
    "validate_argosmodel_asset",
    "validate_download_url",
    "validate_downloaded_asset",
    "validate_json_asset",
    "validate_onnx_asset",
    "validate_provider_source_input",
]
