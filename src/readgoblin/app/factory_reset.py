"""Restore factory defaults: settings, recent files, processing cache, downloaded voices, translation models.

Purpose:
    Backs the "Restore Factory Defaults" action of the Settings window. Each part is optional and
    independent. The English starter voice is never deleted, so the app can always read aloud after a
    reset; voices in user-added provider folders are left alone because those folders belong to the user.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from readgoblin.text.languages import BUNDLED_VOICE_ID

logger = logging.getLogger(__name__)

# Voice shipped with the portable build (see PORTABLE_VOICES in ReadGoblin.spec); never deleted.
STARTER_VOICES = (BUNDLED_VOICE_ID,)
RECENT_FILES_KEY = "recent_files"
# After a settings reset the next start shows the first-run setup again (languages and voices are chosen there),
# even though the starter voice is still installed.
SHOW_SETUP_KEY = "setup/show_after_reset"
_VOICE_SUFFIXES = (".onnx", ".onnx.json", ".json", ".onnx.json.bak", ".json.bak", ".tokens.txt")


@dataclass(frozen=True)
class ResetOptions:
    """What to restore. Everything off means nothing happens."""

    settings: bool = False
    recent_files: bool = False
    cache: bool = False
    voices: bool = False
    translation_models: bool = False

    def any(self) -> bool:
        return self.settings or self.recent_files or self.cache or self.voices or self.translation_models


@dataclass
class ResetReport:
    """Outcome of a reset: bytes freed and files or models that could not be removed."""

    freed_bytes: int = 0
    failed: list[str] = field(default_factory=list)


def _voice_id(path: Path) -> str | None:
    name = path.name
    for suffix in sorted(_VOICE_SUFFIXES, key=len, reverse=True):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return None


def removable_voice_files(voices_dir: Path | None = None) -> list[Path]:
    """Voice model files in the writable voices folder, except the starter voice."""
    if voices_dir is None:
        from readgoblin.app.paths import voices_dir as default_voices_dir

        voices_dir = default_voices_dir()
    if not voices_dir.is_dir():
        return []
    files = []
    for path in sorted(voices_dir.rglob("*")):
        voice_id = _voice_id(path)
        if voice_id is None or voice_id in STARTER_VOICES or not path.is_file():
            continue
        files.append(path)
    return files


def voices_size(voices_dir: Path | None = None) -> int:
    """Bytes a voice reset would free."""
    total = 0
    for path in removable_voice_files(voices_dir):
        try:
            total += path.stat().st_size
        except OSError:
            continue
    return total


def translation_models_size() -> int:
    """Bytes the installed translation models use."""
    try:
        from readgoblin.translation.argos_translator import get_argos_packages_dir

        folder = get_argos_packages_dir()
    except Exception:
        return 0
    if not folder.is_dir():
        return 0
    total = 0
    for path in folder.rglob("*"):
        try:
            if path.is_file():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def cache_size() -> int:
    from readgoblin.app.processing_cache import shared_cache

    return shared_cache().usage_bytes()


def _reset_settings(keep_recent: bool) -> None:
    from readgoblin.app.settings import app_settings

    settings = app_settings()
    recent = settings.value(RECENT_FILES_KEY) if keep_recent else None
    settings.clear()
    if recent:
        settings.setValue(RECENT_FILES_KEY, recent)
    settings.setValue(SHOW_SETUP_KEY, True)
    settings.sync()


def _delete_voices(report: ResetReport, voices_dir: Path | None) -> None:
    for path in removable_voice_files(voices_dir):
        try:
            size = path.stat().st_size
            path.unlink()
            report.freed_bytes += size
        except OSError as exc:
            logger.warning("Factory reset could not delete %s: %s", path.name, exc)
            report.failed.append(path.name)
    try:
        from readgoblin.speech.piper_engine import _CHECKED_PIPER_CONFIGS

        _CHECKED_PIPER_CONFIGS.clear()
    except ImportError:
        logger.debug("Piper engine not loaded; no config cache to clear.")


def _uninstall_translation_models(report: ResetReport) -> None:
    try:
        import argostranslate.package as pkg

        from readgoblin.translation.argos_translator import reset_translation_cache
    except Exception as exc:
        logger.warning("Translation models unavailable for reset: %s", exc)
        return
    before = translation_models_size()
    reset_translation_cache()
    for package in list(pkg.get_installed_packages()):
        try:
            pkg.uninstall(package)
        except Exception as exc:
            name = f"{getattr(package, 'from_code', '?')}→{getattr(package, 'to_code', '?')}"
            logger.warning("Factory reset could not uninstall %s: %s", name, exc)
            report.failed.append(name)
    reset_translation_cache()
    report.freed_bytes += max(0, before - translation_models_size())


def factory_reset(options: ResetOptions, voices_dir: Path | None = None) -> ResetReport:
    """Apply the selected parts of a factory reset and report what was freed."""
    report = ResetReport()
    if options.cache:
        from readgoblin.app.processing_cache import shared_cache

        before = cache_size()
        shared_cache().clear()
        report.freed_bytes += max(0, before - cache_size())
    if options.voices:
        _delete_voices(report, voices_dir)
    if options.translation_models:
        _uninstall_translation_models(report)
    if options.settings:
        _reset_settings(keep_recent=not options.recent_files)
    elif options.recent_files:
        from readgoblin.app.settings import app_settings

        app_settings().remove(RECENT_FILES_KEY)
    if options.recent_files:
        # Like Clear History: the log also names the documents that were opened.
        from readgoblin.app.logging_config import clear_log_file

        clear_log_file()
    return report
