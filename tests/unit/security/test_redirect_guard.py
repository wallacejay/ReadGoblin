"""
Unit tests for HTTP redirect validation in ReadGoblin download pipelines.

Verifies:
1. SafeRedirectHandler intercepts 301, 302, 303, 307, 308 redirects.
2. SafeRedirectHandler validates each redirect hop against validate_download_url.
3. Disallowed redirects (untrusted host, insecure http, SSRF metadata IP, dangerous extension)
   raise SecurityValidationError BEFORE socket connection.
4. VoiceDownloadWorker and download_and_install_translation_model use safe redirect handling.
"""

from __future__ import annotations

from email.message import EmailMessage
import io
from pathlib import Path
from typing import Any
import urllib.error
import urllib.request
import urllib.response
import pytest

from readgoblin.security.download_guard import (
    ALLOWED_TRANSLATION_DOMAINS,
    ALLOWED_VOICE_DOMAINS,
    SecurityValidationError,
    SafeRedirectHandler,
    create_safe_opener,
)
from readgoblin.speech.voice_catalog import CatalogVoice
from readgoblin.ui.voice_manager_dialog import VoiceDownloadWorker


def test_safe_redirect_handler_permits_trusted_redirect():
    """Verify that SafeRedirectHandler allows redirects to trusted CDN subdomains."""
    handler = SafeRedirectHandler(allowed_domains=ALLOWED_VOICE_DOMAINS)
    req = urllib.request.Request("https://huggingface.co/model.onnx")

    # Legitimate redirect to CDN
    redirect_url = "https://us.aws.cdn.hf.co/model-weights.onnx"
    result = handler.redirect_request(
        req, fp=None, code=302, msg="Found", headers={}, newurl=redirect_url
    )
    assert result is not None
    assert result.full_url == redirect_url


def test_safe_redirect_handler_blocks_untrusted_domain_redirect():
    """Verify that SafeRedirectHandler rejects redirects to unauthorized domains."""
    handler = SafeRedirectHandler(allowed_domains=ALLOWED_VOICE_DOMAINS)
    req = urllib.request.Request("https://huggingface.co/model.onnx")

    with pytest.raises(SecurityValidationError, match="Untrusted download host"):
        handler.redirect_request(
            req, fp=None, code=302, msg="Found", headers={}, newurl="https://unauthorized-domain.org/model.onnx"
        )


def test_safe_redirect_handler_blocks_insecure_http_redirect():
    """Verify that SafeRedirectHandler rejects redirects from https to insecure http."""
    handler = SafeRedirectHandler(allowed_domains=ALLOWED_VOICE_DOMAINS)
    req = urllib.request.Request("https://github.com/repo/model.onnx")

    with pytest.raises(SecurityValidationError, match="Insecure protocol"):
        handler.redirect_request(
            req, fp=None, code=301, msg="Moved", headers={}, newurl="http://github.com/repo/model.onnx"
        )


def test_safe_redirect_handler_blocks_ssrf_ip_redirect():
    """Verify that SafeRedirectHandler rejects redirects to internal/cloud metadata IPs."""
    handler = SafeRedirectHandler(allowed_domains=ALLOWED_VOICE_DOMAINS)
    req = urllib.request.Request("https://huggingface.co/model.onnx")

    with pytest.raises(SecurityValidationError, match="Untrusted download host"):
        handler.redirect_request(
            req, fp=None, code=307, msg="Temporary Redirect", headers={}, newurl="https://169.254.169.254/latest/meta-data"
        )


def test_safe_redirect_handler_blocks_executable_extension_redirect():
    """Verify that SafeRedirectHandler rejects redirects pointing to executable binaries."""
    handler = SafeRedirectHandler(allowed_domains=ALLOWED_VOICE_DOMAINS)
    req = urllib.request.Request("https://github.com/repo/model.onnx")

    with pytest.raises(SecurityValidationError, match="dangerous extension"):
        handler.redirect_request(
            req, fp=None, code=302, msg="Found", headers={}, newurl="https://github.com/repo/setup.exe"
        )


def test_create_safe_opener_blocks_redirect_chain_before_connecting():
    """
    Verify that an OpenerDirector configured with SafeRedirectHandler aborts on a 302
    redirect towards an untrusted host before any connection to the destination is established.
    """
    class MockRedirectTransport(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
        def https_open(self, req: urllib.request.Request) -> Any:
            if "huggingface.co" in req.full_url:
                buf = io.BytesIO(b"")
                headers = EmailMessage()
                headers["Location"] = "https://untrusted-mirror.org/model.onnx"
                resp = urllib.response.addinfourl(
                    buf,
                    headers,
                    req.full_url,
                    code=302,
                )
                resp.msg = "Found"
                return resp
            if "untrusted-mirror.org" in req.full_url:
                raise AssertionError("CRITICAL SECURITY FAILURE: Connection was made to untrusted host!")
            return None

    handler = SafeRedirectHandler(allowed_domains=ALLOWED_VOICE_DOMAINS)
    opener = urllib.request.build_opener(MockRedirectTransport(), handler)

    req = urllib.request.Request("https://huggingface.co/model.onnx")
    with pytest.raises(SecurityValidationError, match="Untrusted download host"):
        opener.open(req)


def test_voice_download_worker_fails_safe_on_redirect_violation(tmp_path: Path):
    """
    Verify that VoiceDownloadWorker emits failure signal when download encounters
    a redirect to an untrusted domain.
    """
    voice = CatalogVoice(
        id="test_redirect_voice",
        name="Test Redirect Voice",
        language="es",
        language_name="Español",
        accent="España",
        gender="Neutral",
        provider="Piper",
        license="MIT",
        quality="medium",
        size_mb=25.0,
        onnx_url="https://huggingface.co/voice.onnx",
        json_url="https://huggingface.co/voice.onnx.json",
    )
    worker = VoiceDownloadWorker(voice, target_dir=tmp_path)

    completed_events = []
    worker.download_completed.connect(lambda v_id, ok, err: completed_events.append((v_id, ok, err)))

    class MockWorkerTransport(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
        def https_open(self, req: urllib.request.Request) -> Any:
            buf = io.BytesIO(b"")
            headers = EmailMessage()
            headers["Location"] = "https://unauthorized-destination.com/model.json"
            resp = urllib.response.addinfourl(buf, headers, req.full_url, code=302)
            resp.msg = "Found"
            return resp

    import readgoblin.ui.voice_manager_dialog as vmd

    original_create_opener = vmd.create_safe_opener

    def patched_opener(*args, **kwargs):
        handler = SafeRedirectHandler(allowed_domains=ALLOWED_VOICE_DOMAINS)
        return urllib.request.build_opener(MockWorkerTransport(), handler)

    vmd.create_safe_opener = patched_opener
    try:
        worker.run()
    finally:
        vmd.create_safe_opener = original_create_opener

    assert len(completed_events) == 1
    v_id, ok, err = completed_events[0]
    assert v_id == "test_redirect_voice"
    assert ok is False
    assert "Security check failed" in err or "Untrusted download host" in err


def test_translation_model_download_fails_safe_on_redirect_violation(tmp_path: Path, monkeypatch):
    """
    Verify that download_and_install_translation_model uses safe opener and aborts
    when redirected to an unauthorized domain.
    """
    import readgoblin.translation.argos_translator as at
    from types import SimpleNamespace

    pkg = SimpleNamespace(
        links=["https://argos-net.com/model.argosmodel"],
        from_code="es",
        to_code="en",
    )

    class MockArgosTransport(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
        def https_open(self, req: urllib.request.Request) -> Any:
            buf = io.BytesIO(b"")
            headers = EmailMessage()
            headers["Location"] = "https://unauthorized-destination.com/model.argosmodel"
            resp = urllib.response.addinfourl(buf, headers, req.full_url, code=302)
            resp.msg = "Found"
            return resp

    # Patch create_safe_opener in argos_translator
    original_create_opener = at.create_safe_opener

    def patched_opener(*args, **kwargs):
        handler = SafeRedirectHandler(allowed_domains=ALLOWED_TRANSLATION_DOMAINS)
        return urllib.request.build_opener(MockArgosTransport(), handler)

    import argostranslate.package
    import argostranslate.settings

    at.create_safe_opener = patched_opener
    monkeypatch.setattr(argostranslate.package, "update_package_index", lambda: None)
    monkeypatch.setattr(argostranslate.package, "get_available_packages", lambda: [pkg])
    monkeypatch.setattr(argostranslate.settings, "downloads_dir", tmp_path)

    try:
        with pytest.raises(at.TranslationError, match="Untrusted download host|Security validation failed|Security check failed"):
            at.download_and_install_translation_model(from_code="es", to_code="en")
    finally:
        at.create_safe_opener = original_create_opener
