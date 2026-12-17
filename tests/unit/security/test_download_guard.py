"""
Unit tests for ReadGoblin download security guardrails and asset validation.
"""

import json
from pathlib import Path
import zipfile
import pytest

from readgoblin.security.download_guard import (
    MAX_ARGOS_BYTES,
    MAX_JSON_BYTES,
    MAX_ONNX_BYTES,
    SecurityValidationError,
    validate_argosmodel_asset,
    validate_download_url,
    validate_downloaded_asset,
    validate_json_asset,
    validate_onnx_asset,
)


def test_validate_download_url_allowed_domains():
    # Valid Hugging Face URLs
    assert (
        validate_download_url(
            "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/medium/en_US-amy-medium.onnx"
        )
        is not None
    )
    assert (
        validate_download_url(
            "https://cdn-lfs.huggingface.co/repos/12345/model.onnx"
        )
        is not None
    )
    assert (
        validate_download_url(
            "https://us.aws.cdn.hf.co/repos/12345/model.onnx"
        )
        is not None
    )
    assert (
        validate_download_url(
            "https://hf.co/rhasspy/piper-voices/resolve/main/voice.onnx"
        )
        is not None
    )

    # Valid Argos / Translation URLs
    from readgoblin.security.download_guard import ALLOWED_TRANSLATION_DOMAINS

    assert (
        validate_download_url(
            "https://argos-net.com/v1/translate-en_es-1_0.argosmodel",
            allowed_domains=ALLOWED_TRANSLATION_DOMAINS,
        )
        is not None
    )
    assert (
        validate_download_url(
            "https://raw.githubusercontent.com/argosopentech/argospm-index/main/index.json",
            allowed_domains=ALLOWED_TRANSLATION_DOMAINS,
        )
        is not None
    )


def test_validate_download_url_rejections():
    # Insecure scheme (HTTP)
    with pytest.raises(SecurityValidationError, match="Insecure protocol"):
        validate_download_url("http://huggingface.co/model.onnx")

    # Insecure local file scheme
    with pytest.raises(SecurityValidationError, match="Insecure protocol"):
        validate_download_url("file:///etc/passwd")

    # Untrusted domain
    with pytest.raises(SecurityValidationError, match="Untrusted download host"):
        validate_download_url("https://malicious-repo.com/model.onnx")

    # Domain spoofing (ends with rogue domain)
    with pytest.raises(SecurityValidationError, match="Untrusted download host"):
        validate_download_url("https://huggingface.co.attacker.com/model.onnx")

    # Dangerous executable extension in URL
    with pytest.raises(SecurityValidationError, match="dangerous extension"):
        validate_download_url("https://huggingface.co/repo/setup.exe")
    with pytest.raises(SecurityValidationError, match="dangerous extension"):
        validate_download_url("https://github.com/repo/payload.bat")
    with pytest.raises(SecurityValidationError, match="dangerous extension"):
        validate_download_url("https://huggingface.co/repo/script.sh")


def test_validate_json_asset_valid(tmp_path: Path):
    json_path = tmp_path / "model.onnx.json"
    data = {"audio": {"sample_rate": 22050}, "espeak": {"voice": "en-us"}}
    json_path.write_text(json.dumps(data), encoding="utf-8")

    # Should pass without error
    validate_json_asset(json_path)
    validate_downloaded_asset(json_path, expected_type="json")


def test_validate_json_asset_rejections(tmp_path: Path):
    # Empty file
    empty_file = tmp_path / "empty.json"
    empty_file.write_bytes(b"")
    with pytest.raises(SecurityValidationError, match="empty"):
        validate_json_asset(empty_file)

    # Executable header camouflaged as JSON
    fake_json = tmp_path / "fake.json"
    fake_json.write_bytes(b"MZ\x90\x00\x03\x00\x00\x00" + b" " * 100)
    with pytest.raises(SecurityValidationError, match="Executable payload detected"):
        validate_json_asset(fake_json)

    # Invalid JSON syntax
    bad_syntax = tmp_path / "bad.json"
    bad_syntax.write_text("{ unclosed json: ...", encoding="utf-8")
    with pytest.raises(SecurityValidationError, match="Invalid JSON"):
        validate_json_asset(bad_syntax)

    # Non-dictionary root (e.g. integer or string)
    int_json = tmp_path / "int.json"
    int_json.write_text("12345", encoding="utf-8")
    with pytest.raises(SecurityValidationError, match="Expected JSON object"):
        validate_json_asset(int_json)

    # Exceeding size quota
    large_json = tmp_path / "large.json"
    large_json.write_bytes(b'{"key": "' + b"x" * 200 + b'"}')
    with pytest.raises(SecurityValidationError, match="exceeds limit"):
        validate_json_asset(large_json, max_bytes=100)


def test_validate_onnx_asset_valid(tmp_path: Path):
    onnx_path = tmp_path / "model.onnx"
    # Create realistic mock ONNX protobuf header
    header = b"\x08\x07\x12\x08readgoblin" + b"\x00" * 4096
    onnx_path.write_bytes(header)

    validate_onnx_asset(onnx_path)
    validate_downloaded_asset(onnx_path, expected_type="onnx")


def test_validate_onnx_asset_rejections(tmp_path: Path):
    # Too small (< 1 KB)
    tiny_onnx = tmp_path / "tiny.onnx"
    tiny_onnx.write_bytes(b"\x08\x07")
    with pytest.raises(SecurityValidationError, match="suspiciously small"):
        validate_onnx_asset(tiny_onnx)

    # PE Executable disguised as ONNX
    pe_file = tmp_path / "trojan.onnx"
    pe_file.write_bytes(b"MZ\x90\x00" + b"\x00" * 2048)
    with pytest.raises(SecurityValidationError, match="Dangerous executable binary"):
        validate_onnx_asset(pe_file)

    # Linux ELF binary disguised as ONNX
    elf_file = tmp_path / "elf.onnx"
    elf_file.write_bytes(b"\x7fELF" + b"\x00" * 2048)
    with pytest.raises(SecurityValidationError, match="Dangerous executable binary"):
        validate_onnx_asset(elf_file)

    # HTML 404/Error page returned instead of ONNX weights
    html_file = tmp_path / "error.onnx"
    html_file.write_bytes(b"<!DOCTYPE html><html><body>404 Not Found</body></html>" + b" " * 1500)
    with pytest.raises(SecurityValidationError, match="Server returned HTML/text error"):
        validate_onnx_asset(html_file)

    # Exceeding size quota
    large_file = tmp_path / "large.onnx"
    large_file.write_bytes(b"\x08\x07" + b"\x00" * 2048)
    with pytest.raises(SecurityValidationError, match="exceeds limit"):
        validate_onnx_asset(large_file, max_bytes=1500)


def test_validate_argosmodel_asset_valid(tmp_path: Path):
    pkg_path = tmp_path / "model.argosmodel"
    with zipfile.ZipFile(pkg_path, "w") as zf:
        zf.writestr("metadata.json", json.dumps({"package_version": "1.0", "from_code": "en", "to_code": "es"}))
        zf.writestr("model", b"model weights" * 200)
        zf.writestr("sentencepiece.model", b"spm weights" * 100)

    validate_argosmodel_asset(pkg_path)
    validate_downloaded_asset(pkg_path, expected_type="argosmodel")


def test_validate_argosmodel_asset_rejections(tmp_path: Path):
    # Not a zip archive
    not_zip = tmp_path / "corrupt.argosmodel"
    not_zip.write_bytes(b"not a zip archive" * 100)
    with pytest.raises(SecurityValidationError, match="not a valid package archive"):
        validate_argosmodel_asset(not_zip)

    # Missing metadata.json
    missing_meta = tmp_path / "no_meta.argosmodel"
    with zipfile.ZipFile(missing_meta, "w") as zf:
        zf.writestr("model", b"dummy" * 500)
    with pytest.raises(SecurityValidationError, match="Missing 'metadata.json'"):
        validate_argosmodel_asset(missing_meta)

    # Zip-Slip directory traversal attack (../path)
    zip_slip = tmp_path / "zip_slip.argosmodel"
    with zipfile.ZipFile(zip_slip, "w") as zf:
        zf.writestr("metadata.json", "{}")
        zf.writestr("../../windows/system32/evil.dll", b"payload" * 300)
    with pytest.raises(SecurityValidationError, match="Zip-slip vulnerability detected"):
        validate_argosmodel_asset(zip_slip)

    # Zip-Slip absolute path
    zip_abs = tmp_path / "zip_abs.argosmodel"
    with zipfile.ZipFile(zip_abs, "w") as zf:
        zf.writestr("metadata.json", "{}")
        zf.writestr("/etc/passwd", b"root:x" * 300)
    with pytest.raises(SecurityValidationError, match="Zip-slip vulnerability detected"):
        validate_argosmodel_asset(zip_abs)

    # Executable payload packaged inside archive
    zip_exe = tmp_path / "zip_exe.argosmodel"
    with zipfile.ZipFile(zip_exe, "w") as zf:
        zf.writestr("metadata.json", "{}")
        zf.writestr("installer.exe", b"fake exe" * 300)
    with pytest.raises(SecurityValidationError, match="Prohibited executable 'installer.exe'"):
        validate_argosmodel_asset(zip_exe)


def test_voice_download_worker_security_integration(qapp, tmp_path: Path):
    from readgoblin.speech.voice_catalog import CatalogVoice
    from readgoblin.ui.voice_manager_dialog import VoiceDownloadWorker

    untrusted_voice = CatalogVoice(
        id="rogue_voice",
        name="Rogue Voice",
        language="en",
        language_name="English",
        accent="US",
        gender="Female",
        provider="Rogue",
        license="MIT",
        quality="medium",
        size_mb=25.0,
        onnx_url="https://rogue-hacker-site.org/malware.onnx",
        json_url="https://rogue-hacker-site.org/malware.json",
    )

    worker = VoiceDownloadWorker(untrusted_voice, tmp_path)
    results = []
    worker.download_completed.connect(lambda vid, success, err: results.append((success, err)))
    worker.run()

    assert len(results) == 1
    success, err = results[0]
    assert success is False
    assert "Security check failed" in err
    assert "Untrusted download host" in err


def test_validate_provider_source_input_local_and_web(tmp_path: Path):
    from readgoblin.security import validate_provider_source_input

    # 1. Empty input
    src, stype, confirm, err = validate_provider_source_input("")
    assert err is not None
    assert "cannot be empty" in err

    # 2. Valid local folder
    local_dir = tmp_path / "models"
    local_dir.mkdir()
    src, stype, confirm, err = validate_provider_source_input(str(local_dir))
    assert err is None
    assert stype == "folder"
    assert confirm is False
    assert Path(src) == local_dir.resolve()

    # 3. Non-existent local folder
    src, stype, confirm, err = validate_provider_source_input(str(tmp_path / "missing_folder"))
    assert err is not None
    assert "Directory does not exist" in err

    # 4. file:// URL
    src, stype, confirm, err = validate_provider_source_input("file:///C:/path/to/models")
    assert err is not None
    assert "file:// URLs are not supported" in err

    # 5. Insecure HTTP
    src, stype, confirm, err = validate_provider_source_input("http://huggingface.co/models")
    assert err is not None
    assert "Insecure HTTP is not allowed" in err

    # 6. Trusted HTTPS web source
    hf_url = "https://huggingface.co/rhasspy/piper-voices/tree/main"
    src, stype, confirm, err = validate_provider_source_input(hf_url)
    assert err is None
    assert stype == "web"
    assert confirm is False
    assert src == hf_url

    # 7. Untrusted / Third-party HTTPS web source (needs confirmation!)
    external_url = "https://my-community-mirror.org/piper/models"
    src, stype, confirm, err = validate_provider_source_input(external_url)
    assert err is None
    assert stype == "web"
    assert confirm is True
    assert src == external_url
