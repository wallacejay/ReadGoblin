"""
Security validations and guardrails for network downloads in ReadGoblin.

Protects against:
- Malicious repository hijacking or rogue URL redirects (HTTPS and domain allowlist).
- Executable payloads camouflaged as neural models or configs (.exe, .bat, .dll, etc.).
- Corrupted or non-conforming file contents (magic bytes & structural format inspection).
- Denial-of-service / disk flooding (4x expanded size quotas).
- Zip-slip directory traversal attacks in translation packages (.argosmodel).

Note:
These safeguards apply strictly to files downloaded over the network.
Local custom voices placed manually in the voices directory, system TTS voices,
and user-opened documents (large PDFs, EPUBs, etc.) are never restricted.
"""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class SecurityValidationError(ValueError):
    """Raised when a downloaded file or URL violates security policies."""


# ==============================================================================
# 1. Quotas & Limits (Expanded 4x headroom as requested)
# ==============================================================================
MAX_JSON_BYTES = 20 * 1024 * 1024          # 20 MB (for .onnx.json)
MAX_ONNX_BYTES = 1200 * 1024 * 1024        # 1.2 GB (for .onnx models)
MAX_ARGOS_BYTES = 2000 * 1024 * 1024       # 2.0 GB (for .argosmodel packages)

# Dangerous executable extensions that are NEVER permitted in downloads
DANGEROUS_EXTENSIONS = frozenset({
    ".exe", ".bat", ".cmd", ".com", ".msi", ".scr", ".pif",
    ".dll", ".so", ".dylib", ".sys",
    ".sh", ".bash", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
    ".py", ".pyc", ".pyd", ".pyw",
    ".hta", ".cpl", ".jar",
})

# Allowed base domains for neural voice downloads (including all subdomains)
ALLOWED_VOICE_DOMAINS = (
    "huggingface.co",
    "hf.co",
    "github.com",
    "githubusercontent.com",
)

# Allowed base domains for Argos translation models (including subdomains)
ALLOWED_TRANSLATION_DOMAINS = (
    "argos-net.com",
    "argosopentech.com",
    "argosopentech.github.io",
    "libretranslate.com",
    "huggingface.co",
    "hf.co",
    "github.com",
    "githubusercontent.com",
)

# Known executable magic byte prefixes
DANGEROUS_MAGIC_PREFIXES = (
    b"MZ",                # Windows PE executable / DLL (0x4D 0x5A)
    b"\x7fELF",           # Linux ELF binary
    b"\xfe\xed\xfa\xce",   # Mach-O 32-bit
    b"\xfe\xed\xfa\xcf",   # Mach-O 64-bit
    b"\xce\xfa\xed\xfe",   # Mach-O reverse
    b"\xcf\xfa\xed\xfe",   # Mach-O reverse
    b"\xca\xfe\xba\xbe",   # Java bytecode / Mach-O fat binary
    b"#!",                # Unix script shebang
)


def validate_download_url(
    url: str,
    allowed_domains: tuple[str, ...] = ALLOWED_VOICE_DOMAINS,
) -> str:
    """
    Validate that a download URL complies with security origin policies.

    Requirements:
    - Must use HTTPS scheme.
    - Hostname must be in the allowed domain list (or a valid subdomain).
    - Path must not end with a dangerous executable file extension.

    Args:
        url: URL string to validate.
        allowed_domains: Tuple of permitted base domains.

    Returns:
        The validated URL string.

    Raises:
        SecurityValidationError: If the URL fails any security check.
    """
    if not url or not isinstance(url, str):
        raise SecurityValidationError("Invalid download URL: URL cannot be empty.")

    try:
        parsed = urlparse(url.strip())
    except Exception as e:
        raise SecurityValidationError(f"Malformed URL: {e}") from e

    # 1. Scheme must strictly be HTTPS
    if parsed.scheme.lower() != "https":
        raise SecurityValidationError(
            f"Insecure protocol rejected: '{parsed.scheme}'. Only HTTPS downloads are allowed."
        )

    # 2. Hostname check
    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise SecurityValidationError("Invalid download URL: Missing hostname.")

    domain_allowed = any(
        hostname == domain or hostname.endswith("." + domain)
        for domain in allowed_domains
    )
    if not domain_allowed:
        raise SecurityValidationError(
            f"Untrusted download host rejected: '{hostname}'. "
            f"Downloads are restricted to official repositories."
        )

    # 3. Path extension check
    path_lower = parsed.path.lower()
    for ext in DANGEROUS_EXTENSIONS:
        if path_lower.endswith(ext):
            raise SecurityValidationError(
                f"Prohibited executable download target: URL ends with dangerous extension '{ext}'."
            )

    return url


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """
    HTTP redirect handler that validates every redirect target against security policies
    before following the redirect. Prevents SSRF and open redirect hijacking.
    """

    def __init__(self, allowed_domains: tuple[str, ...] = ALLOWED_VOICE_DOMAINS) -> None:
        super().__init__()
        self.allowed_domains = allowed_domains

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        full_newurl = urllib.parse.urljoin(req.full_url, newurl)
        # Validate target URL against allowed origin policies before establishing connection
        validate_download_url(full_newurl, allowed_domains=self.allowed_domains)
        return super().redirect_request(req, fp, code, msg, headers, full_newurl)


def create_safe_opener(
    allowed_domains: tuple[str, ...] = ALLOWED_VOICE_DOMAINS,
) -> urllib.request.OpenerDirector:
    """
    Create a urllib OpenerDirector equipped with SafeRedirectHandler for policy enforcement.
    """
    handler = SafeRedirectHandler(allowed_domains=allowed_domains)
    return urllib.request.build_opener(handler)


def validate_json_asset(path: Path, max_bytes: int = MAX_JSON_BYTES) -> None:
    """
    Validate that a downloaded JSON configuration file is authentic and safe.

    Checks:
    - File exists and is non-empty.
    - File size does not exceed max_bytes quota.
    - Does not contain executable magic bytes.
    - Successfully parses as valid JSON dictionary.
    """
    if not path.is_file():
        raise SecurityValidationError(f"Configuration file not found: {path}")

    size = path.stat().st_size
    if size == 0:
        raise SecurityValidationError(f"Downloaded configuration is empty: {path}")
    if size > max_bytes:
        raise SecurityValidationError(
            f"Configuration size ({size} bytes) exceeds limit ({max_bytes} bytes)."
        )

    # Inspect first bytes for dangerous binary magic numbers
    with open(path, "rb") as f:
        header = f.read(16)
        for prefix in DANGEROUS_MAGIC_PREFIXES:
            if header.startswith(prefix):
                raise SecurityValidationError(
                    f"Executable payload detected in configuration file: {path}"
                )

    # Validate JSON parsing
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        raise SecurityValidationError(f"Invalid JSON configuration in {path}: {e}") from e

    if not isinstance(data, dict):
        raise SecurityValidationError(
            f"Expected JSON object in {path}, got {type(data).__name__}"
        )


def validate_onnx_asset(path: Path, max_bytes: int = MAX_ONNX_BYTES) -> None:
    """
    Validate that a downloaded ONNX model weight file is structurally authentic.

    Checks:
    - File exists and has reasonable minimum model size (> 1 KB).
    - File size does not exceed max_bytes quota.
    - Does not contain executable magic bytes (MZ, ELF, Mach-O, scripts).
    - Does not contain HTML error pages or scripts.
    """
    if not path.is_file():
        raise SecurityValidationError(f"Model file not found: {path}")

    size = path.stat().st_size
    if size < 1024:
        raise SecurityValidationError(
            f"Downloaded ONNX file is suspiciously small ({size} bytes): {path}"
        )
    if size > max_bytes:
        raise SecurityValidationError(
            f"ONNX model size ({size} bytes) exceeds limit ({max_bytes} bytes)."
        )

    # Read binary header
    with open(path, "rb") as f:
        header = f.read(32)

    # Reject executable headers
    for prefix in DANGEROUS_MAGIC_PREFIXES:
        if header.startswith(prefix):
            raise SecurityValidationError(
                f"Dangerous executable binary detected in model file: {path}"
            )

    # Reject plain text / HTML error pages returned instead of weights
    text_previews = (b"<!doctype", b"<html", b"<?xml", b"404", b"error", b"<html>")
    header_lower = header.lower()
    for txt in text_previews:
        if header_lower.startswith(txt):
            raise SecurityValidationError(
                f"Invalid ONNX model: Server returned HTML/text error response instead of binary weights: {path}"
            )


def validate_argosmodel_asset(path: Path, max_bytes: int = MAX_ARGOS_BYTES) -> None:
    """
    Validate an Argos Translate (.argosmodel) package archive.

    Checks:
    - File exists and size <= max_bytes quota.
    - File is a valid ZIP archive.
    - Anti Zip-Slip: No directory traversal paths (e.g. ../ or absolute paths).
    - No executable files contained inside the archive.
    - Contains required 'metadata.json' descriptor.
    """
    if not path.is_file():
        raise SecurityValidationError(f"Translation model archive not found: {path}")

    size = path.stat().st_size
    if size < 1024:
        raise SecurityValidationError(
            f"Downloaded translation package is suspiciously small ({size} bytes): {path}"
        )
    if size > max_bytes:
        raise SecurityValidationError(
            f"Translation package size ({size} bytes) exceeds limit ({max_bytes} bytes)."
        )

    if not zipfile.is_zipfile(path):
        raise SecurityValidationError(
            f"Downloaded translation model is not a valid package archive (.argosmodel / zip): {path}"
        )

    try:
        with zipfile.ZipFile(path, "r") as zf:
            infolist = zf.infolist()
            member_names = [info.filename for info in infolist]

            # 1. Anti Zip-Slip check & executable prevention
            for name in member_names:
                norm_name = name.replace("\\", "/")
                p = Path(norm_name)
                if p.is_absolute() or norm_name.startswith("/") or name.startswith("\\"):
                    raise SecurityValidationError(
                        f"Zip-slip vulnerability detected: Absolute path '{name}' in {path}"
                    )
                if any(part == ".." for part in p.parts):
                    raise SecurityValidationError(
                        f"Zip-slip vulnerability detected: Directory traversal '{name}' in {path}"
                    )
                name_lower = name.lower()
                for ext in DANGEROUS_EXTENSIONS:
                    if name_lower.endswith(ext):
                        raise SecurityValidationError(
                            f"Prohibited executable '{name}' inside package archive: {path}"
                        )

            # 2. Argos metadata check
            has_metadata = any(
                name == "metadata.json" or name.endswith("/metadata.json")
                for name in member_names
            )
            if not has_metadata:
                raise SecurityValidationError(
                    f"Invalid Argos translation package: Missing 'metadata.json' descriptor in {path}"
                )

    except zipfile.BadZipFile as e:
        raise SecurityValidationError(f"Corrupt translation package archive {path}: {e}") from e


def validate_downloaded_asset(path: Path, expected_type: str) -> None:
    """
    Convenience dispatcher to validate a downloaded asset by expected type.

    Args:
        path: Path to the downloaded file.
        expected_type: 'json', 'onnx', or 'argosmodel'.
    """
    if expected_type == "json":
        validate_json_asset(path)
    elif expected_type == "onnx":
        validate_onnx_asset(path)
    elif expected_type in ("argosmodel", "translation"):
        validate_argosmodel_asset(path)
    else:
        raise ValueError(f"Unknown asset validation type: '{expected_type}'")



def validate_provider_source_input(raw_source: str) -> tuple[str, str, bool, str | None]:
    """
    Pure validation helper for provider source input (local folder or web URL).

    Args:
        raw_source: Raw string from UI text input or configuration.

    Returns:
        tuple[cleaned_source, source_type, needs_confirmation, error_message]:
        - cleaned_source: Sanitized string (resolved path or URL), or "" if invalid.
        - source_type: "folder" or "web" (or "" if invalid).
        - needs_confirmation: True if HTTPS domain is not in ALLOWED_VOICE_DOMAINS.
        - error_message: Error description string, or None if valid.
    """
    source = (raw_source or "").strip()
    if not source:
        return "", "", False, "Model source cannot be empty."

    # 1. Check local directory
    try:
        p = Path(source)
        if p.is_dir():
            return str(p.resolve()), "folder", False, None
    except Exception:
        pass

    # 2. Check for local file/drive indicators or file:// protocol
    lower_source = source.lower()
    if lower_source.startswith("file://"):
        return "", "", False, "file:// URLs are not supported. Please select the local directory directly."

    if any(lower_source.startswith(prefix) for prefix in ("c:", "d:", "e:", "\\", "/", "./", "../")) or (
        len(source) >= 2 and source[1] == ":"
    ):
        return "", "", False, f"Directory does not exist: {source}"

    # 3. Check web URL
    if lower_source.startswith("http://"):
        return "", "", False, "Insecure HTTP is not allowed. Please use HTTPS (https://)."

    if not lower_source.startswith("https://"):
        return "", "", False, "The model source must be an existing local folder or an HTTPS URL (https://)."

    try:
        parsed = urlparse(source)
        hostname = (parsed.hostname or "").lower()
        if not hostname:
            return "", "", False, "Invalid HTTPS URL: missing hostname."
    except Exception as exc:
        return "", "", False, f"Invalid URL: {exc}"

    trusted = any(
        hostname == domain or hostname.endswith("." + domain)
        for domain in ALLOWED_VOICE_DOMAINS
    )
    return source, "web", not trusted, None
