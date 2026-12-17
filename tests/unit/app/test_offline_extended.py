"""
Offline architecture enforcement and document processing verification tests.

Scope & Boundaries:
The network import guard functions as a static AST-level architectural check. It detects
both standard static import statements and direct string-literal dynamic calls
(__import__('...'), importlib.import_module('...'), import_module('...')).
It enforces that offline document readers, speech synthesis engines, text normalization,
and core application workflows never import network clients.

It does NOT detect arbitrary reflection (e.g. indirect getattr on sys.modules,
dynamically constructed variable names, or exec/eval string evaluations), nor does it
constitute a runtime sandbox against native socket calls at execution time.
"""

from __future__ import annotations

import ast
import pathlib
from typing import NamedTuple, TypedDict

import pytest


def test_registry_rejects_unsupported(monkeypatch):
    from readgoblin.document.registry import get_reader

    with pytest.raises(Exception) as exc:
        get_reader(pathlib.Path("file.pptx"))
    assert "unsupported" in str(exc.value).lower()


def test_long_doc_chunking_no_full_pregen():
    from readgoblin.app.coordinator import Coordinator

    c = Coordinator()
    long_text = "\n\n".join([f"Paragraph {i} content." for i in range(100)])
    c.extracted = type("E", (), {"cleaned_text": long_text, "selected_language": "en", "translated_text": None, "original_text": long_text})()
    c.position = 0
    text = c.get_active_text()
    assert text == long_text
    chunks = [p for p in text.split("\n\n") if p.strip()]
    assert len(chunks) == 100


# ==============================================================================
# Architectural AST Network Import Detector & Allowlist
# ==============================================================================

class ImportViolation(NamedTuple):
    module: str
    lineno: int
    detail: str


class AuthorizedPolicy(TypedDict):
    allowed_modules: frozenset[str]
    justification: str


FORBIDDEN_BASE_MODULES = frozenset({
    "requests",
    "urllib3",
    "httpx",
    "aiohttp",
    "socket",
    "ftplib",
})

# Explicit and minimal allowlist of modules permitted to perform network operations.
# Each entry is matched by canonical POSIX relative path from src/ and requires an
# architectural justification documenting user consent, domain boundaries, and guardrails.
# Violations are inspected per-file; an exception permits ONLY its authorized modules
# and does not hide additional unjustified network imports.
AUTHORIZED_NETWORK_EXCEPTIONS: dict[str, AuthorizedPolicy] = {
    "readgoblin/security/download_guard.py": {
        "allowed_modules": frozenset({"urllib.request"}),
        "justification": (
            "Definition of SafeRedirectHandler (subclass of urllib.request.HTTPRedirectHandler) "
            "and create_safe_opener to enforce origin policy checks on HTTP redirects (SSRF prevention)."
        ),
    },
    "readgoblin/translation/argos_translator.py": {
        "allowed_modules": frozenset({"urllib.request"}),
        "justification": (
            "User-initiated download of offline Argos Translate language model packages (.argosmodel) "
            "via urllib.request under download_guard URL domain allowlist (ALLOWED_TRANSLATION_DOMAINS: "
            "argosopentech.com, libretranslate.com, github.com), quota limits (2.0 GB), anti zip-slip "
            "archive inspection, and temporary file cleanup."
        ),
    },
    "readgoblin/ui/voice_manager_dialog.py": {
        "allowed_modules": frozenset({"urllib.request"}),
        "justification": (
            "User-initiated dual-file download of neural TTS models (.onnx and .onnx.json) via "
            "urllib.request from official catalog providers under download_guard voice domain allowlist "
            "(ALLOWED_VOICE_DOMAINS: huggingface.co, hf.co, github.com), quota limits (20 MB JSON, "
            "1.2 GB ONNX), structural magic byte binary header validation, and atomic file renaming."
        ),
    },
}


def filter_unauthorized_violations(
    violations: list[ImportViolation],
    rel_posix_path: str,
) -> list[ImportViolation]:
    """
    Filter a list of import violations against the architectural allowlist for a specific file.

    Returns:
        List of ImportViolation instances that are not permitted for rel_posix_path.
    """
    allowed_modules: frozenset[str] = frozenset()
    policy = AUTHORIZED_NETWORK_EXCEPTIONS.get(rel_posix_path)
    if policy is not None:
        allowed_modules = policy["allowed_modules"]

    return [v for v in violations if v.module not in allowed_modules]


def find_forbidden_network_imports(source: str, filename: str = "<string>") -> list[ImportViolation]:
    """
    Parse Python source code using AST and return a list of forbidden network client import violations.

    Detects:
    - import urllib, import urllib.request, import http.client (and aliases)
    - from urllib import request, from urllib.request import ... (and aliases)
    - from http import client, from http.client import ... (and aliases)
    - import requests, urllib3, httpx, aiohttp, socket, ftplib (and aliases)
    - from requests import ..., from urllib3 import ..., etc.
    - Direct dynamic import calls: __import__('...'), importlib.import_module('...'), import_module('...')

    Raises:
        SyntaxError: If the source code cannot be parsed into an AST, with file and line info.
    """
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as e:
        raise SyntaxError(
            f"Syntax error in {filename} at line {e.lineno}, col {e.offset}: {e.msg}\n"
            f"Line content: {e.text}"
        ) from e

    violations: list[ImportViolation] = []

    for node in ast.walk(tree):
        # 1. Direct imports: import requests, import urllib, import urllib.request, etc.
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.name
                as_info = f" as {alias.asname}" if alias.asname else ""
                if name == "urllib":
                    violations.append(ImportViolation("urllib", node.lineno, f"Line {node.lineno}: import urllib{as_info}"))
                elif name == "urllib.request" or name.startswith("urllib.request."):
                    violations.append(ImportViolation("urllib.request", node.lineno, f"Line {node.lineno}: import {name}{as_info}"))
                elif name == "http.client" or name.startswith("http.client."):
                    violations.append(ImportViolation("http.client", node.lineno, f"Line {node.lineno}: import {name}{as_info}"))
                elif name in FORBIDDEN_BASE_MODULES or any(name.startswith(f"{m}.") for m in FORBIDDEN_BASE_MODULES):
                    base_mod = name.split(".")[0]
                    violations.append(ImportViolation(base_mod, node.lineno, f"Line {node.lineno}: import {name}{as_info}"))

        # 2. From-imports: from urllib.request import ..., from urllib import request, from http import client, etc.
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            names_str = ", ".join(f"{a.name}" + (f" as {a.asname}" if a.asname else "") for a in node.names)

            if mod == "urllib.request" or mod.startswith("urllib.request."):
                violations.append(ImportViolation("urllib.request", node.lineno, f"Line {node.lineno}: from {mod} import {names_str}"))
            elif mod == "http.client" or mod.startswith("http.client."):
                violations.append(ImportViolation("http.client", node.lineno, f"Line {node.lineno}: from {mod} import {names_str}"))
            elif mod in FORBIDDEN_BASE_MODULES or any(mod.startswith(f"{m}.") for m in FORBIDDEN_BASE_MODULES):
                base_mod = mod.split(".")[0]
                violations.append(ImportViolation(base_mod, node.lineno, f"Line {node.lineno}: from {mod} import {names_str}"))
            elif mod == "urllib":
                for alias in node.names:
                    if alias.name == "request":
                        as_info = f" as {alias.asname}" if alias.asname else ""
                        violations.append(ImportViolation("urllib.request", node.lineno, f"Line {node.lineno}: from urllib import request{as_info}"))
                    elif alias.name == "*":
                        violations.append(ImportViolation("urllib", node.lineno, f"Line {node.lineno}: from urllib import *"))
            elif mod == "http":
                for alias in node.names:
                    if alias.name == "client":
                        as_info = f" as {alias.asname}" if alias.asname else ""
                        violations.append(ImportViolation("http.client", node.lineno, f"Line {node.lineno}: from http import client{as_info}"))
                    elif alias.name == "*":
                        violations.append(ImportViolation("http.client", node.lineno, f"Line {node.lineno}: from http import *"))

        # 3. Dynamic call imports: __import__('...'), importlib.import_module('...'), import_module('...')
        elif isinstance(node, ast.Call):
            func = node.func
            called_name = None
            if isinstance(func, ast.Name) and func.id == "__import__":
                called_name = "__import__"
            elif isinstance(func, ast.Attribute) and func.attr == "import_module":
                if isinstance(func.value, ast.Name) and func.value.id == "importlib":
                    called_name = "importlib.import_module"
            elif isinstance(func, ast.Name) and func.id == "import_module":
                called_name = "import_module"

            if called_name and node.args:
                first_arg = node.args[0]
                if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
                    target_mod = first_arg.value
                    if target_mod == "urllib":
                        violations.append(ImportViolation("urllib", node.lineno, f"Line {node.lineno}: dynamic {called_name}('{target_mod}')"))
                    elif target_mod == "urllib.request" or target_mod.startswith("urllib.request."):
                        violations.append(ImportViolation("urllib.request", node.lineno, f"Line {node.lineno}: dynamic {called_name}('{target_mod}')"))
                    elif target_mod == "http.client" or target_mod.startswith("http.client."):
                        violations.append(ImportViolation("http.client", node.lineno, f"Line {node.lineno}: dynamic {called_name}('{target_mod}')"))
                    elif (
                        target_mod in FORBIDDEN_BASE_MODULES
                        or any(target_mod.startswith(f"{m}.") for m in FORBIDDEN_BASE_MODULES)
                    ):
                        base_mod = target_mod.split(".")[0]
                        violations.append(
                            ImportViolation(
                                base_mod,
                                node.lineno,
                                f"Line {node.lineno}: dynamic {called_name}('{target_mod}')",
                            )
                        )

    return violations


def test_no_requests_import_in_app_layer():
    """Verify that all production modules adhere to offline architecture using AST inspection."""
    src_dir = pathlib.Path("src")
    unjustified_by_file: dict[str, list[str]] = {}

    for p in sorted(src_dir.rglob("*.py")):
        rel_posix = p.relative_to(src_dir).as_posix()

        # Strict read: fail explicitly on decoding or filesystem errors
        try:
            txt = p.read_text(encoding="utf-8")
        except UnicodeDecodeError as e:
            pytest.fail(f"Encoding error reading {rel_posix}: {e}")
        except OSError as e:
            pytest.fail(f"Filesystem I/O error reading {rel_posix}: {e}")

        # Strict parse: fail explicitly on syntax errors
        try:
            file_violations = find_forbidden_network_imports(txt, filename=rel_posix)
        except SyntaxError as e:
            pytest.fail(f"Architectural scan failed: file {rel_posix} has invalid Python syntax:\n{e}")

        # Filter unauthorized violations using typed helper
        unauthorized = filter_unauthorized_violations(file_violations, rel_posix)
        if unauthorized:
            unjustified_by_file[rel_posix] = [v.detail for v in unauthorized]

    assert not unjustified_by_file, (
        f"Forbidden network client imports detected in unauthorized locations:\n{unjustified_by_file}"
    )


# ==============================================================================
# Unit Tests for AST Network Import Detector
# ==============================================================================

def test_ast_detector_catches_all_synthetic_cases():
    """Verify that the AST detector catches direct imports, aliases, from-imports, and dynamic calls."""
    test_cases = [
        ("import urllib", "urllib"),
        ("from urllib import request", "urllib.request"),
        ("from urllib import request as ureq", "urllib.request"),
        ("from http import client", "http.client"),
        ("from http import client as hc", "http.client"),
        ("import urllib.request as ureq", "urllib.request"),
        ("from urllib.request import urlopen", "urllib.request"),
        ("import requests as req", "requests"),
        ("from requests import get", "requests"),
        ("from http.client import HTTPSConnection", "http.client"),
        ("import urllib3", "urllib3"),
        ("from httpx import get", "httpx"),
        ("import aiohttp", "aiohttp"),
        ("import socket", "socket"),
        ("__import__('requests')", "requests"),
        ("importlib.import_module('urllib.request')", "urllib.request"),
        ("import_module('urllib.request')", "urllib.request"),
        ("import importlib\nmod = importlib.import_module('requests')", "requests"),
        ("from importlib import import_module\nclient = import_module('requests')", "requests"),
    ]
    for code, expected_mod in test_cases:
        violations = find_forbidden_network_imports(code, filename="synthetic_test.py")
        assert len(violations) >= 1, f"Failed to detect forbidden import in: {code}"
        assert any(v.module == expected_mod for v in violations), (
            f"Expected module '{expected_mod}' not found in violations: {violations}"
        )


def test_ast_detector_catches_realistic_dynamic_importlib_patterns():
    """Verify realistic multi-line patterns importing importlib and dynamically loading network modules are detected."""
    code_attr = (
        "import importlib\n"
        "\n"
        "mod = importlib.import_module('requests')\n"
    )
    violations_attr = find_forbidden_network_imports(code_attr, filename="snippet_attr.py")
    assert len(violations_attr) == 1
    assert violations_attr[0].module == "requests"
    assert violations_attr[0].lineno == 3
    assert "importlib.import_module('requests')" in violations_attr[0].detail

    code_name = (
        "from importlib import import_module\n"
        "\n"
        "client = import_module('requests')\n"
    )
    violations_name = find_forbidden_network_imports(code_name, filename="snippet_name.py")
    assert len(violations_name) == 1
    assert violations_name[0].module == "requests"
    assert violations_name[0].lineno == 3
    assert "import_module('requests')" in violations_name[0].detail


def test_ast_detector_allows_safe_imports_and_negative_plugin_attribute():
    """Verify that safe non-network imports and custom plugin .import_module calls do not trigger violations."""
    safe_code = """
import os
import sys
from pathlib import Path
from urllib.parse import urlparse, urljoin
from urllib.error import URLError
import json
import math
importlib.import_module('math')
__import__('json')
my_plugin.import_module('urllib.request')
other_object.import_module('requests')
"""
    violations = find_forbidden_network_imports(safe_code, filename="safe_module.py")
    assert violations == []


def test_filter_unauthorized_violations_rules():
    """Verify filter_unauthorized_violations applies explicit per-file policies correctly."""
    v_urllib_req = ImportViolation("urllib.request", 1, "import urllib.request")
    v_requests = ImportViolation("requests", 2, "import requests")
    v_socket = ImportViolation("socket", 3, "import socket")
    v_http_client = ImportViolation("http.client", 4, "from http import client")

    argos_path = "readgoblin/translation/argos_translator.py"
    voice_dlg_path = "readgoblin/ui/voice_manager_dialog.py"
    unauthorized_path = "readgoblin/document/pdf_reader.py"

    # 1. readgoblin/translation/argos_translator.py can import urllib.request
    assert filter_unauthorized_violations([v_urllib_req], argos_path) == []

    # 2. readgoblin/ui/voice_manager_dialog.py can import urllib.request
    assert filter_unauthorized_violations([v_urllib_req], voice_dlg_path) == []

    # 3. Both files continue to fail on requests, socket, and http.client
    for path in (argos_path, voice_dlg_path):
        bad_violations = [v_requests, v_socket, v_http_client]
        unauthorized = filter_unauthorized_violations(bad_violations, path)
        assert len(unauthorized) == 3
        unauth_modules = {v.module for v in unauthorized}
        assert unauth_modules == {"requests", "socket", "http.client"}

    # 4. An unauthorized file fails on urllib.request
    unauthorized_doc = filter_unauthorized_violations([v_urllib_req], unauthorized_path)
    assert len(unauthorized_doc) == 1
    assert unauthorized_doc[0].module == "urllib.request"

    # 5. An authorized file with both allowed and forbidden imports preserves failure for forbidden ones
    mixed_violations = [v_urllib_req, v_requests]
    unauthorized_mixed = filter_unauthorized_violations(mixed_violations, argos_path)
    assert len(unauthorized_mixed) == 1
    assert unauthorized_mixed[0].module == "requests"


def test_ast_detector_syntax_error_fails():
    """Verify that unparseable source files cause the detector to raise SyntaxError with full file info."""
    broken_code = "def invalid_syntax(:\n    pass\n"
    with pytest.raises(SyntaxError) as exc_info:
        find_forbidden_network_imports(broken_code, filename="unparseable_file.py")
    assert "unparseable_file.py" in str(exc_info.value)
    assert "Syntax error in unparseable_file.py" in str(exc_info.value)
