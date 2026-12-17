"""
Voice catalog, discovery, and selection utilities.

Scans local directories for downloaded neural voice models (Piper and Sherpa ONNX)
and maps voice selections to available engine implementations.
"""

from __future__ import annotations

import pathlib

from readgoblin.app import paths
from readgoblin.speech.base import Voice


def find_project_root() -> pathlib.Path:
    """
    Locate the root directory of the ReadGoblin repository or package.

    Purpose:
        Delegates to readgoblin.app.paths.project_root() for centralized root resolution.

    Usage:
        root_dir = find_project_root()

    Returns:
        Path to the project root directory.
    """
    return paths.project_root()


def get_voices_dir() -> pathlib.Path:
    """
    Get the directory where downloaded neural voice models (.onnx) reside.

    Purpose:
        Resolves the writable voices directory via readgoblin.app.paths.voices_dir().

    Usage:
        voices_path = get_voices_dir()

    Returns:
        Path object pointing to the voices directory.
    """
    return paths.voices_dir()


# Deprecated: usar get_voices_dir()
VOICES_DIR = get_voices_dir()


# Cache of Sherpa metadata probes keyed by (resolved path, mtime, size).
_SHERPA_META_CACHE: dict[tuple[str, float, int], bool] = {}
# ONNX serializes ModelProto.metadata_props (field 14) after the graph, so the
# metadata sits at the end of the file. 512 KB covers it with ample margin.
_SHERPA_META_TAIL_BYTES = 512 * 1024


def has_sherpa_metadata(model_path: str | pathlib.Path) -> bool:
    """
    Check whether an ONNX model carries the VITS metadata sherpa-onnx requires.

    Purpose:
        sherpa-onnx aborts the whole process with a native exit(-1) when a VITS
        model lacks 'sample_rate' in its metadata (e.g. original rhasspy Piper
        models). This probe lets callers route such models to Piper instead.

    Usage:
        if has_sherpa_metadata(path):
            engine = SherpaEngine(path)

    Args:
        model_path: Path to the .onnx model file.

    Returns:
        True if the model metadata contains 'sample_rate', False otherwise.
    """
    p = pathlib.Path(model_path)
    try:
        st = p.stat()
        key = (str(p.resolve()), st.st_mtime, st.st_size)
    except OSError:
        return False
    cached = _SHERPA_META_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        with open(p, "rb") as f:
            f.seek(max(0, st.st_size - _SHERPA_META_TAIL_BYTES))
            result = b"sample_rate" in f.read()
    except OSError:
        result = False
    _SHERPA_META_CACHE[key] = result
    return result


def infer_language_from_name(name: str) -> str:
    """
    Infer the ISO language code ('es' or 'en') from a voice model name.

    Purpose:
        Deduces language from common prefixes or names (e.g. 'es_ES-sharvard' -> 'es',
        'en_US-amy' -> 'en').

    Usage:
        lang = infer_language_from_name("es_ES-davefx")

    Args:
        name: Voice identifier or file stem.

    Returns:
        'es' if Spanish indicators are present, otherwise 'en'.
    """
    low = name.lower()
    if low.startswith("es_") or low.startswith("es-") or "spanish" in low or "sabina" in low or "elena" in low:
        return "es"
    if low.startswith("en_") or low.startswith("en-") or "english" in low or "david" in low or "zira" in low:
        return "en"

    import re
    m = re.search(r"\b([a-z]{2})[-_][a-z]{2}\b", low)
    if m:
        return m.group(1)
    return "en"


def infer_language_from_path_or_name(path_or_name: str | pathlib.Path) -> str:
    """
    Infer the ISO language code from .onnx.json metadata if available,
    falling back to name heuristics.
    """
    p = pathlib.Path(path_or_name)
    json_path = p.with_suffix(".onnx.json") if p.suffix == ".onnx" else p.parent / f"{p.name}.onnx.json"
    if json_path.is_file():
        try:
            import json

            with open(json_path, encoding="utf-8") as f:
                data = json.load(f)
                lang_obj = data.get("language")
                if isinstance(lang_obj, dict):
                    code = lang_obj.get("code") or lang_obj.get("family")
                    if code:
                        return code.split("_")[0].split("-")[0].lower()
                elif isinstance(lang_obj, str) and lang_obj:
                    return lang_obj.split("_")[0].split("-")[0].lower()
        except Exception:
            pass
    return infer_language_from_name(p.stem if p.suffix else str(path_or_name))


def sherpa_available() -> bool:
    """Check if sherpa_onnx is installed and ready."""
    try:
        import sherpa_onnx  # noqa: F401

        return True
    except Exception:
        return False


def scan_onnx_dir(directory: str | pathlib.Path | None = None) -> list[Voice]:
    """
    Scan directories for Sherpa-ONNX neural voice models.

    Purpose:
        Enumerates .onnx model files for the Sherpa speech engine across writable
        and bundled voice directories.

    Usage:
        voices = scan_onnx_dir()

    Args:
        directory: Optional directory path to scan. If None, scans get_voices_dir()
            and all paths in bundled_voices_dirs().

    Returns:
        List of Voice descriptors.
    """
    if directory is None:
        target_dirs = [get_voices_dir(), *paths.bundled_voices_dirs()]
    else:
        target_dirs = [pathlib.Path(directory)]

    ok = sherpa_available()
    voices: list[Voice] = []
    seen: set[str] = set()

    def _collect(p: pathlib.Path, base_dir: pathlib.Path | None = None) -> None:
        if not p.is_file() or p.suffix.lower() != ".onnx":
            return
        if p.suffixes[-2:] == [".onnx", ".json"] or p.name.endswith(".tmp") or p.name.endswith(".part"):
            return
        stem = p.stem
        if "kokoro" in stem.lower():
            return
        try:
            rel_key = str(p.relative_to(base_dir)).lower().replace("\\", "/") if base_dir else p.name.lower()
        except ValueError:
            rel_key = p.name.lower()
        resolved = str(p.resolve())
        if rel_key in seen or resolved in seen:
            return
        seen.add(rel_key)
        seen.add(resolved)
        lang = infer_language_from_path_or_name(p)
        pretty = stem.replace("_", " ").replace("-", " ")
        # Classify by model content, not by sibling files or names: a stray
        # .tokens.txt next to a Piper model used to route it to sherpa-onnx,
        # which then killed the process (BUG-062). Non-Sherpa models are left
        # to scan_piper_dir() so they are not listed twice.
        if not has_sherpa_metadata(p):
            return
        avail = bool(ok)
        voices.append(Voice(id=str(p), name=pretty, language=lang, engine="sherpa", available=avail))

    for d in target_dirs:
        if not d.is_dir():
            continue
        for onnx in sorted(d.rglob("*.onnx")):
            _collect(onnx, base_dir=d)

    try:
        from readgoblin.speech.voice_catalog import load_custom_providers
        for cp in load_custom_providers():
            if cp.source_type == "folder" and cp.source_path:
                cp_dir = pathlib.Path(cp.source_path)
                if cp_dir.is_dir():
                    for onnx in sorted(cp_dir.rglob("*.onnx")):
                        _collect(onnx, base_dir=cp_dir)
    except Exception:
        pass

    return voices


def scan_piper_dir(directory: str | pathlib.Path | None = None) -> list[Voice]:
    """
    Scan directories for Piper ONNX voice models.

    Purpose:
        Discovers compatible Piper voice models across writable and bundled voice
        directories and checks if the Piper binary is present to mark them as available.

    Usage:
        piper_voices = scan_piper_dir()

    Args:
        directory: Optional folder containing .onnx and .onnx.json files. If None,
            scans get_voices_dir() and all paths in bundled_voices_dirs().

    Returns:
        List of Voice instances configured for the Piper engine.
    """
    from readgoblin.speech.piper_engine import piper_available

    if directory is None:
        target_dirs = [get_voices_dir(), *paths.bundled_voices_dirs()]
    else:
        target_dirs = [pathlib.Path(directory)]

    ok = piper_available()
    voices: list[Voice] = []
    seen: set[str] = set()

    def _collect(p: pathlib.Path, base_dir: pathlib.Path | None = None) -> None:
        if not p.is_file() or p.suffix.lower() != ".onnx":
            return
        if p.suffixes[-2:] == [".onnx", ".json"] or p.name.endswith(".tmp") or p.name.endswith(".part"):
            return
        stem = p.stem
        if "kokoro" in stem.lower() or "sherpa" in stem.lower():
            return
        has_tokens = (
            p.with_suffix(".tokens.txt").is_file()
            or (p.parent / f"{p.stem}.tokens.txt").is_file()
        )
        has_json = (
            p.with_suffix(".onnx.json").is_file()
            or (p.parent / f"{p.stem}.onnx.json").is_file()
        )
        if has_tokens and not has_json:
            return
        try:
            rel_key = str(p.relative_to(base_dir)).lower().replace("\\", "/") if base_dir else p.name.lower()
        except ValueError:
            rel_key = p.name.lower()
        resolved = str(p.resolve())
        if rel_key in seen or resolved in seen:
            return
        seen.add(rel_key)
        seen.add(resolved)
        lang = infer_language_from_path_or_name(p)
        pretty = stem.replace("_", " ").replace("-", " ")
        voices.append(Voice(id=str(p), name=pretty, language=lang, engine="piper", available=ok))

    for d in target_dirs:
        if not d.is_dir():
            continue
        for onnx in sorted(d.rglob("*.onnx")):
            _collect(onnx, base_dir=d)

    try:
        from readgoblin.speech.voice_catalog import load_custom_providers
        for cp in load_custom_providers():
            if cp.source_type == "folder" and cp.source_path:
                cp_dir = pathlib.Path(cp.source_path)
                if cp_dir.is_dir():
                    for onnx in sorted(cp_dir.rglob("*.onnx")):
                        _collect(onnx, base_dir=cp_dir)
    except Exception:
        pass

    return voices


def list_all_voices(primary, fallback) -> list[Voice]:
    """
    Combine all detected voices across primary and fallback engines.

    Purpose:
        Populates the UI voice combo box with all available neural and system voices.

    Usage:
        voices = list_all_voices(sherpa_engine, pyttsx3_engine)

    Args:
        primary: Primary TTS engine instance.
        fallback: Fallback TTS engine instance.

    Returns:
        Consolidated list of Voice instances.
    """
    voices = []
    for eng in (primary, fallback):
        try:
            voices.extend(eng.list_voices())
        except Exception:
            pass
    return voices


def is_language_available(language: str, primary, fallback) -> bool:
    """
    Check if at least one available voice exists for the target language.

    Purpose:
        Validates whether the user can play audio in the selected language.

    Usage:
        if not is_language_available("es", primary, fallback):
            show_warning("No Spanish voice installed.")

    Args:
        language: Two-letter ISO language code.
        primary: Primary TTS engine.
        fallback: Fallback TTS engine.

    Returns:
        True if an active voice for the language is found, False otherwise.
    """
    return any(v.language == language and v.available for v in list_all_voices(primary, fallback))


def pick_voice(language: str, primary, fallback) -> Voice | None:
    """
    Select the first available voice matching the requested language.

    Purpose:
        Auto-selects a working voice when opening documents or switching languages.

    Usage:
        voice = pick_voice("es", sherpa, pyttsx3)

    Args:
        language: Desired ISO language code ('en' or 'es').
        primary: Primary TTS engine.
        fallback: Fallback TTS engine.

    Returns:
        The matched Voice object, or None if no available voice is found.
    """
    for eng in (primary, fallback):
        try:
            for v in eng.list_voices():
                if v.language == language and v.available:
                    return v
        except Exception:
            pass
    return None


def engine_for_voice(voice: Voice, primary, fallback):
    """
    Return the engine instance corresponding to the given Voice.

    Purpose:
        Routes synthesis requests to the appropriate engine implementation based on Voice.engine.

    Usage:
        engine = engine_for_voice(selected_voice, sherpa, pyttsx3)

    Args:
        voice: The Voice being played.
        primary: Primary TTS engine.
        fallback: Fallback TTS engine.

    Returns:
        Matching TTS engine instance.
    """
    if voice.engine == getattr(primary, "engine_name", "sherpa"):
        return primary
    return fallback
