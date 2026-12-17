"""
Unit tests covering audit remediation for Document extraction and Speech engine:
- PdfReader secondary thread guard and fallback to pypdf in clean subprocess.
- Piper model config atomic rewrite (.onnx.json.tmp + os.replace) and read-only media logging.
- EPUB namespace-agnostic chapter sequence resolution.
- Langdetect deterministic seed at module level verified in clean subprocess.
"""

from __future__ import annotations

import json
import logging
import os
import pathlib
import subprocess
import sys
import threading
import zipfile
import pytest

from readgoblin.document.epub_reader import get_epub_file_sequence
from readgoblin.document.pdf_reader import PdfReader
from readgoblin.speech.piper_engine import _ensure_piper_config_compatible, _CHECKED_PIPER_CONFIGS


def test_pdf_reader_secondary_thread_guard(fixtures_path: pathlib.Path, monkeypatch) -> None:
    """
    Validate that invoking PdfReader.read() on a secondary thread when no
    QCoreApplication exists falls back safely to pypdf instead of attempting
    an illegal QApplication([]) creation on a non-main thread.
    """
    pdf_path = fixtures_path / "mock_scientific_article.pdf"
    if not pdf_path.exists():
        pytest.skip("mock_scientific_article.pdf fixture not available")

    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QCoreApplication

    result_container = {"extracted": None, "error": None}

    def run_in_secondary():
        try:
            # Simulate secondary thread with no existing QApplication
            monkeypatch.setattr(QApplication, "instance", lambda: None)
            monkeypatch.setattr(QCoreApplication, "instance", lambda: None)

            reader = PdfReader()
            extracted = reader.read(pdf_path)
            result_container["extracted"] = extracted
        except Exception as e:
            result_container["error"] = e

    t = threading.Thread(target=run_in_secondary)
    t.start()
    t.join(timeout=10.0)

    assert result_container["error"] is None, f"Unexpected error on thread: {result_container['error']}"
    assert result_container["extracted"] is not None
    assert len(result_container["extracted"].cleaned_text) > 0


def test_pdf_reader_secondary_thread_real_subprocess(fixtures_path: pathlib.Path) -> None:
    """
    Demonstrate in a completely separate process (where QApplication has never been created)
    that invoking PdfReader.read() on a secondary thread triggers the guard without crashing,
    cleanly falling back to pypdf.
    """
    pdf_path = fixtures_path / "mock_scientific_article.pdf"
    if not pdf_path.exists():
        pytest.skip("mock_scientific_article.pdf fixture not available")

    code = f"""
import threading
import sys
from pathlib import Path
from readgoblin.document.pdf_reader import PdfReader

res = {{}}
def worker():
    try:
        r = PdfReader()
        doc = r.read(Path(r"{pdf_path.as_posix()}"))
        res["len"] = len(doc.cleaned_text)
    except Exception as e:
        res["err"] = str(e)

t = threading.Thread(target=worker)
t.start()
t.join()

if "err" in res or res.get("len", 0) <= 0:
    print(f"FAILED: {{res}}")
    sys.exit(1)
print(f"SUCCESS: {{res['len']}}")
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, f"Subprocess failed:\nSTDOUT: {result.stdout}\nSTDERR: {result.stderr}"
    assert "SUCCESS:" in result.stdout


def test_piper_config_atomic_write_success(tmp_path: pathlib.Path) -> None:
    """Validate that _ensure_piper_config_compatible atomically rewrites config with .tmp."""
    model_file = tmp_path / "test_voice.onnx"
    model_file.write_bytes(b"dummy onnx content")
    json_file = tmp_path / "test_voice.onnx.json"

    initial_cfg = {
        "piper_version": "1.5.0",
        "phoneme_id_map": {
            "a": [1],
            "multi_char": [2],
            "b": [3],
        },
    }
    json_file.write_text(json.dumps(initial_cfg, indent=2), encoding="utf-8")

    # Clear check cache to force inspection
    _CHECKED_PIPER_CONFIGS.discard(str(model_file))

    _ensure_piper_config_compatible(model_file)

    # Temporary file must not linger
    tmp_candidate = tmp_path / "test_voice.onnx.json.tmp"
    assert not tmp_candidate.exists(), "Temporary .tmp file was not cleaned up"

    # Verify atomic update
    updated_cfg = json.loads(json_file.read_text(encoding="utf-8"))
    assert updated_cfg["piper_version"] == "1.0.0"
    assert "multi_char" not in updated_cfg["phoneme_id_map"]
    assert "a" in updated_cfg["phoneme_id_map"]
    assert "b" in updated_cfg["phoneme_id_map"]


def test_piper_config_atomic_write_oserror_handling(tmp_path: pathlib.Path, monkeypatch, caplog) -> None:
    """Validate that OSError during atomic rewrite (e.g. read-only media) logs a warning and does not crash."""
    model_file = tmp_path / "readonly_voice.onnx"
    model_file.write_bytes(b"dummy")
    json_file = tmp_path / "readonly_voice.onnx.json"

    initial_cfg = {"piper_version": "1.5.0", "phoneme_id_map": {"x": [1]}}
    json_file.write_text(json.dumps(initial_cfg), encoding="utf-8")

    _CHECKED_PIPER_CONFIGS.discard(str(model_file))

    def mock_replace(src, dst):
        raise OSError("Permission denied (simulated read-only media)")

    monkeypatch.setattr(os, "replace", mock_replace)

    with caplog.at_level(logging.WARNING, logger="readgoblin.speech.piper_engine"):
        # Must not raise exception
        _ensure_piper_config_compatible(model_file)

    assert any("Could not update Piper config" in record.message for record in caplog.records)


def test_epub_namespace_agnostic(tmp_path: pathlib.Path) -> None:
    """Validate that get_epub_file_sequence extracts files even without standard idpf OPF namespace."""
    epub_file = tmp_path / "sample_custom.epub"

    container_xml = """<?xml version="1.0"?>
    <container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
        <rootfiles>
            <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
        </rootfiles>
    </container>"""

    # Custom non-standard namespace or no prefix
    custom_opf = """<?xml version="1.0" encoding="utf-8"?>
    <package version="2.0" xmlns="http://custom.example.org/custom-opf">
        <manifest>
            <item id="c1" href="chap1.xhtml" media-type="application/xhtml+xml"/>
            <item id="c2" href="chap2.xhtml" media-type="application/xhtml+xml"/>
        </manifest>
        <spine>
            <itemref idref="c1"/>
            <itemref idref="c2"/>
        </spine>
    </package>"""

    with zipfile.ZipFile(epub_file, "w") as z:
        z.writestr("META-INF/container.xml", container_xml)
        z.writestr("OEBPS/content.opf", custom_opf)
        z.writestr("OEBPS/chap1.xhtml", "<html><body><h1>Chapter 1</h1><p>Text 1</p></body></html>")
        z.writestr("OEBPS/chap2.xhtml", "<html><body><h1>Chapter 2</h1><p>Text 2</p></body></html>")

    with zipfile.ZipFile(epub_file, "r") as z:
        seq = get_epub_file_sequence(z)

    assert len(seq) == 2
    assert "OEBPS/chap1.xhtml" in seq[0].replace("\\", "/")
    assert "OEBPS/chap2.xhtml" in seq[1].replace("\\", "/")


def test_langdetect_clean_subprocess_seed_and_determinism() -> None:
    """Validate in a clean subprocess that DetectorFactory.seed == 0 upon import and detection is deterministic."""
    code = """
import sys
from readgoblin.text.language import HeuristicDetector
from langdetect import DetectorFactory

if DetectorFactory.seed != 0:
    print(f"FAILED: Expected DetectorFactory.seed == 0, got {DetectorFactory.seed}")
    sys.exit(1)

detector = HeuristicDetector()
samples = [
    "informacion del sistema de prueba",
    "short english sentence for testing",
    "autre texte en francais pour tester",
]
first_pass = [detector.detect(s) for s in samples]
second_pass = [detector.detect(s) for s in samples]

if first_pass != second_pass:
    print(f"FAILED: Non-deterministic detection: {first_pass} != {second_pass}")
    sys.exit(1)

print("SUCCESS: langdetect seed 0 and deterministic in clean subprocess")
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, f"Subprocess failed:\nSTDOUT: {result.stdout}\nSTDERR: {result.stderr}"
    assert "SUCCESS:" in result.stdout
