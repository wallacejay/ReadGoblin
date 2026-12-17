"""
Offline English to Spanish machine translation using Argos Translate.

Loads local OpenNMT models packaged as .argosmodel packages, performing
in-process translation without sending any data over the internet.
"""

from __future__ import annotations

import os

# Enforce MiniSBD sentence boundary engine to prevent Stanza 1.10+ KeyError crashes
# and incompatible cuDNN/CUDA device initialization on Linux/Windows.
os.environ.setdefault("ARGOS_CHUNK_TYPE", "MINISBD")
# Enforce native float32/default compute type to avoid CTranslate2 int8 numerical collapse
# on CPU (e.g. translate-es_en-1_9 producing repeating tokens).
os.environ.setdefault("ARGOS_COMPUTE_TYPE", "default")
if os.environ.get("ARGOS_COMPUTE_TYPE") in (None, "", "auto"):
    os.environ["ARGOS_COMPUTE_TYPE"] = "default"

import logging
import pathlib
import re
import sys
from collections.abc import Callable
from pathlib import Path

from readgoblin.app.errors import TranslationError
from readgoblin.security import create_safe_opener

logger = logging.getLogger(__name__)


def configure_argos_settings() -> None:
    """Ensure Argos Translate global settings enforce stable compute precision, SBD, and silent logging."""
    os.environ.setdefault("ARGOS_CHUNK_TYPE", "MINISBD")
    os.environ["ARGOS_COMPUTE_TYPE"] = "default"

    # In portable mode, isolate Argos models, cache, and data inside <exe_dir>/data/argos-translate
    if getattr(sys, "frozen", False) and "ARGOS_PACKAGES_DIR" not in os.environ:
        try:
            exe_dir = Path(sys.executable).resolve().parent
            portable_argos = exe_dir / "data" / "argos-translate"
            portable_argos.mkdir(parents=True, exist_ok=True)
            test_f = portable_argos / ".write_test"
            test_f.touch()
            test_f.unlink(missing_ok=True)
            os.environ["ARGOS_PACKAGES_DIR"] = str(portable_argos / "packages")
            os.environ["XDG_DATA_HOME"] = str(portable_argos / "share")
            os.environ["XDG_CACHE_HOME"] = str(portable_argos / "cache")
        except Exception:
            pass

    try:
        import argostranslate.settings as argos_settings

        argos_settings.compute_type = "default"
        chunk_type_enum = getattr(argos_settings, "ChunkType", None)
        if chunk_type_enum and hasattr(chunk_type_enum, "MINISBD"):
            argos_settings.chunk_type = chunk_type_enum.MINISBD
    except Exception:
        pass

    try:
        import argostranslate.utils

        argostranslate.utils.logger.setLevel(logging.WARNING)
        argostranslate.utils.logger.propagate = False
        # Suppress noisy token/beam dumps while preserving warnings and errors
        argostranslate.utils.info = lambda *args: None
        argostranslate.utils.debug = lambda *args: None
    except Exception:
        pass

    for noisy_logger in ("argostranslate", "argostranslate.utils", "argostranslate.package"):
        log = logging.getLogger(noisy_logger)
        log.setLevel(logging.WARNING)
        log.propagate = False


# Configure settings on module import
configure_argos_settings()


def find_project_root() -> pathlib.Path:
    """Locate the project root directory."""
    from readgoblin.app import paths
    return paths.project_root()


def check_and_copy_mounted_packages() -> bool:
    """
    On Linux, if the user has an existing Windows partition mounted containing
    argos-translate packages (e.g. dual-boot), automatically copy them to the Linux
    profile so no re-download is required.
    """
    if not sys.platform.startswith("linux"):
        return False
    try:
        import shutil

        target_base = pathlib.Path.home() / ".local" / "share" / "argos-translate" / "packages"
        if (target_base / "en_es").is_dir():
            return False

        for mnt_base in [pathlib.Path("/media"), pathlib.Path("/mnt")]:
            if mnt_base.is_dir():
                for p in mnt_base.glob("*/*/Users/*/.local/share/argos-translate/packages/en_es"):
                    if p.is_dir() and (p / "metadata.json").is_file():
                        target_base.mkdir(parents=True, exist_ok=True)
                        shutil.copytree(str(p), str(target_base / "en_es"), dirs_exist_ok=True)
                        return True
    except Exception:
        pass
    return False


def install_local_models_if_available() -> bool:
    """
    Search for .argosmodel packages in the project directory,
    installing any found packages into Argos Translate.
    """
    check_and_copy_mounted_packages()
    try:
        import argostranslate.package

        root = find_project_root()
        from readgoblin.app import paths
        search_dirs = [
            root / "argos_models",
            root,
            pathlib.Path.cwd() / "argos_models",
            pathlib.Path.cwd(),
        ]
        b = paths.bundle_dir()
        if b is not None:
            search_dirs.append(b / "argos_models")

        installed_any = False
        seen = set()
        for d in search_dirs:
            if d.is_dir():
                for model_file in d.glob("*.argosmodel"):
                    abs_str = str(model_file.resolve())
                    if abs_str not in seen:
                        seen.add(abs_str)
                        try:
                            argostranslate.package.install_from_path(abs_str)
                            installed_any = True
                        except Exception:
                            pass
        return installed_any
    except Exception:
        return False


def reset_translation_cache() -> None:
    """
    Flush all internal in-memory language and translator caches in Argos Translate.

    Ensures that newly installed or uninstalled packages cleanly refresh their CTranslate2
    translators without referencing stale or deleted files on disk.
    """
    try:
        import gc

        import argostranslate.translate as trans

        if hasattr(trans, "installed_translates") and isinstance(trans.installed_translates, list):
            for item in list(trans.installed_translates):
                cached = getattr(item, "cached_translation", None)
                underlying = getattr(cached, "underlying", None)
                if hasattr(underlying, "translator") and underlying.translator is not None:
                    try:
                        underlying.translator = None
                    except Exception:
                        pass
            trans.installed_translates.clear()

        if hasattr(trans, "get_installed_languages") and hasattr(trans.get_installed_languages, "cache_clear"):
            trans.get_installed_languages.cache_clear()

        gc.collect()
    except Exception as e:
        logger.warning("Could not reset translation cache: %s", e)


def get_argos_packages_dir() -> Path:
    """Resolve directory where Argos Translate packages are stored on disk."""
    if "ARGOS_PACKAGES_DIR" in os.environ:
        return Path(os.environ["ARGOS_PACKAGES_DIR"])

    if getattr(sys, "frozen", False):
        try:
            exe_dir = Path(sys.executable).resolve().parent
            return exe_dir / "data" / "argos-translate" / "packages"
        except Exception:
            pass

    try:
        from argostranslate import settings

        if hasattr(settings, "package_data_dir") and settings.package_data_dir:
            return Path(settings.package_data_dir)
    except Exception:
        pass

    return Path.home() / ".local" / "share" / "argos-translate" / "packages"


def has_installed_translation_models() -> bool:
    """
    Fast, non-blocking check if any Argos translation package is installed locally.
    Inspects the filesystem directly in sub-millisecond time without loading heavy
    CTranslate2, Stanza, or PyTorch libraries at startup.
    """
    try:
        if "argostranslate.translate" in sys.modules:
            from argostranslate.translate import get_installed_languages

            return len(get_installed_languages()) > 0

        pkg_dir = get_argos_packages_dir()
        if pkg_dir.is_dir():
            for child in pkg_dir.iterdir():
                if child.is_dir() and (child / "metadata.json").is_file():
                    return True
        from readgoblin.app import paths
        root_models = find_project_root() / "argos_models"
        if root_models.is_dir() and any(root_models.glob("*.argosmodel")):
            return True
        b = paths.bundle_dir()
        if b is not None and (b / "argos_models").is_dir() and any((b / "argos_models").glob("*.argosmodel")):
            return True
        return False
    except Exception:
        return False


# Version of ReadGoblin's processing around Argos (normalization, chunking, placeholders). Bump it when that
# processing changes, so cached translations made by the previous code are not reused.
TRANSLATION_CODE_VERSION = "1"


def installed_models_fingerprint() -> str:
    """Digest of the installed translation packages (folder, languages, version): changes when any model does."""
    import hashlib
    import json

    entries: list[str] = []
    pkg_dir = get_argos_packages_dir()
    try:
        children = sorted(pkg_dir.iterdir()) if pkg_dir.is_dir() else []
    except OSError:
        children = []
    for child in children:
        meta_path = child / "metadata.json"
        if not meta_path.is_file():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
        entries.append(
            f"{child.name}|{meta.get('from_code', '')}|{meta.get('to_code', '')}|{meta.get('package_version', '')}"
        )
    return hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()


def is_translation_pair_installed(source_lang: str, target_lang: str) -> bool:
    """
    Fast check if a specific language pair is installed on disk.
    Avoids importing heavy neural machine translation engines during application startup.
    """
    try:
        # If argostranslate.translate is already loaded into memory, consult in-memory state
        if "argostranslate.translate" in sys.modules:
            from argostranslate.translate import get_installed_languages

            langs = {l.code: l for l in get_installed_languages()}
            if source_lang in langs and target_lang in langs:
                return langs[source_lang].get_translation(langs[target_lang]) is not None
            return False

        pkg_dir = get_argos_packages_dir()
        if pkg_dir.is_dir():
            # 1. Quick check for direct folder name match (e.g. en_es or es_en)
            pair_dir = pkg_dir / f"{source_lang}_{target_lang}"
            if pair_dir.is_dir() and (pair_dir / "metadata.json").is_file():
                return True

            # 2. Inspect all installed package folders' metadata.json (e.g. translate-es_en-1_9)
            import json

            for child in pkg_dir.iterdir():
                if not child.is_dir():
                    continue
                meta_path = child / "metadata.json"
                if meta_path.is_file():
                    try:
                        with open(meta_path, "r", encoding="utf-8") as f:
                            meta = json.load(f)
                        if meta.get("from_code") == source_lang and meta.get("to_code") == target_lang:
                            return True
                    except Exception:
                        pass

        # 3. Check for bundled .argosmodel packages in local directory
        from readgoblin.app import paths
        model_dirs = [find_project_root() / "argos_models"]
        b = paths.bundle_dir()
        if b is not None:
            model_dirs.append(b / "argos_models")
        for m_dir in model_dirs:
            if m_dir.is_dir():
                for m in m_dir.glob("*.argosmodel"):
                    if f"{source_lang}_{target_lang}" in m.name:
                        return True

        return False
    except Exception:
        return False


# Socket timeout per read; a stalled download is abandoned after _MAX_STALLED_READS silent intervals (~40 s).
_READ_TIMEOUT_SECONDS = 8
_MAX_STALLED_READS = 5


def download_and_install_translation_model(
    from_code: str = "en",
    to_code: str = "es",
    status_callback: Callable[[str], None] | None = None,
    progress_callback: Callable[[int, str, str], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> bool:
    """
    Download and install language package from the official Argos Translate repository.
    Supports atomic chunked downloads with real-time percentage progress and responsive cancellation.
    """
    import urllib.parse
    import urllib.request

    import argostranslate.package
    import argostranslate.settings

    from readgoblin.security import (
        ALLOWED_TRANSLATION_DOMAINS,
        MAX_ARGOS_BYTES,
        SecurityValidationError,
        validate_download_url,
        validate_downloaded_asset,
    )

    if status_callback:
        status_callback("Updating translation package index...")
    argostranslate.package.update_package_index()

    available = argostranslate.package.get_available_packages()
    pkg = next(
        (p for p in available if p.from_code == from_code and p.to_code == to_code),
        None,
    )
    if pkg is None:
        raise TranslationError(f"Translation package {from_code} → {to_code} not found in repository.")

    # Remote packages always go through the guarded downloader below (domain allow-list, size
    # quota, progress and cancellation). Argos' own ``download()`` exists on every remote package,
    # so it is only used for packages without HTTP(S) links (local files or provider hooks).
    http_links = [link for link in getattr(pkg, "links", []) if link.startswith(("http://", "https://"))]
    if not http_links and callable(getattr(pkg, "download", None)):
        download_path = pkg.download()
        validate_downloaded_asset(Path(download_path), expected_type="argosmodel")
        if status_callback:
            status_callback("Installing translation model...")
        argostranslate.package.install_from_path(download_path)
        reset_translation_cache()
        return True

    # Pre-download security check: validate all HTTP/HTTPS links against allowed domains
    if not http_links:
        raise TranslationError(f"No valid HTTP download links available for package {from_code} → {to_code}.")

    for link in http_links:
        try:
            validate_download_url(link, allowed_domains=ALLOWED_TRANSLATION_DOMAINS)
        except SecurityValidationError as e:
            raise TranslationError(f"Security validation failed for package link: {e}") from e

    downloads_dir = getattr(argostranslate.settings, "downloads_dir", Path.home() / ".local" / "cache" / "argos-translate" / "downloads")
    downloads_dir.mkdir(parents=True, exist_ok=True)

    url_name = Path(urllib.parse.urlparse(http_links[0]).path).name
    filename = url_name if url_name.endswith(".argosmodel") else f"translate-{from_code}_{to_code}.argosmodel"
    final_path = downloads_dir / filename
    tmp_path = downloads_dir / f"{filename}.tmp"

    download_path = None
    if final_path.is_file():
        try:
            validate_downloaded_asset(final_path, expected_type="argosmodel")
            download_path = final_path
        except Exception:
            final_path.unlink(missing_ok=True)
            download_path = None

    if download_path is None:
        download_success = False
        last_error = None

        for link in http_links:
            if is_cancelled and is_cancelled():
                break
            try:
                opener = create_safe_opener(allowed_domains=ALLOWED_TRANSLATION_DOMAINS)
                req = urllib.request.Request(
                    link,
                    headers={"User-Agent": "ReadGoblin-Translator/1.0"},
                )
                with opener.open(req, timeout=_READ_TIMEOUT_SECONDS) as response, open(tmp_path, "wb") as out_file:
                    final_url = response.geturl()
                    if final_url != link:
                        validate_download_url(final_url, allowed_domains=ALLOWED_TRANSLATION_DOMAINS)

                    content_length = response.headers.get("Content-Length")
                    total_bytes = int(content_length) if content_length and content_length.isdigit() else 0
                    if total_bytes > MAX_ARGOS_BYTES:
                        raise SecurityValidationError(f"File size ({total_bytes}) exceeds maximum allowed ({MAX_ARGOS_BYTES}).")

                    downloaded = 0
                    chunk_size = 65536
                    stalled_reads = 0
                    while True:
                        if is_cancelled and is_cancelled():
                            break
                        try:
                            chunk = response.read(chunk_size)
                        except TimeoutError:
                            # A short read timeout keeps cancellation responsive on a stalled connection;
                            # give up only after several consecutive silent intervals.
                            stalled_reads += 1
                            if stalled_reads >= _MAX_STALLED_READS:
                                raise
                            continue
                        stalled_reads = 0
                        if not chunk:
                            break
                        out_file.write(chunk)
                        downloaded += len(chunk)
                        if downloaded > MAX_ARGOS_BYTES:
                            raise SecurityValidationError("Download exceeded maximum allowed size.")

                        if total_bytes > 0:
                            pct = min(100, int(downloaded / total_bytes * 100))
                            mb_dl = f"{downloaded / (1024 * 1024):.1f} MB"
                            mb_tot = f"{total_bytes / (1024 * 1024):.1f} MB"
                            if progress_callback:
                                progress_callback(pct, mb_dl, mb_tot)
                            if status_callback:
                                status_callback(f"Downloading {from_code} → {to_code} model: {mb_dl} of {mb_tot} ({pct}%)")

                if is_cancelled and is_cancelled():
                    if tmp_path.exists():
                        tmp_path.unlink(missing_ok=True)
                    return False

                download_success = True
                break
            except Exception as e:
                last_error = e
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)

        if not download_success:
            if is_cancelled and is_cancelled():
                return False
            raise TranslationError(f"Could not download translation model: {last_error}")

        # Post-download security check on temporary file before finalizing
        try:
            validate_downloaded_asset(tmp_path, expected_type="argosmodel")
        except SecurityValidationError as e:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise TranslationError(f"Security validation failed for downloaded translation model: {e}") from e

        if final_path.exists():
            final_path.unlink(missing_ok=True)
        tmp_path.replace(final_path)
        download_path = final_path

    if is_cancelled and is_cancelled():
        return False

    if status_callback:
        status_callback("Installing translation model...")
    argostranslate.package.install_from_path(download_path)
    reset_translation_cache()
    if status_callback:
        status_callback("Translation model installed successfully!")
    return True


def _chunk_text_safe(text: str, max_chars: int = 800) -> list[str]:
    """
    Split text into chunks of at most max_chars without cutting across words or sentences.
    """
    if len(text) <= max_chars:
        return [text]

    paragraphs = text.split("\n\n")
    chunks: list[str] = []
    current_chunk = ""

    for p in paragraphs:
        if not p.strip():
            continue
        p_parts: list[str] = []
        if len(p) > max_chars:
            try:
                from readgoblin.text.normalize import split_sentences

                sentences = split_sentences(p)
            except Exception:
                sentences = [p]

            cur_s = ""
            for s in sentences:
                if len(s) > max_chars:
                    words = s.split(" ")
                    cur_w = ""
                    for w in words:
                        if len(w) > max_chars:
                            if cur_w:
                                p_parts.append(cur_w)
                                cur_w = ""
                            p_parts.extend([w[k : k + max_chars] for k in range(0, len(w), max_chars)])
                        elif not cur_w:
                            cur_w = w
                        elif len(cur_w) + 1 + len(w) <= max_chars:
                            cur_w = f"{cur_w} {w}"
                        else:
                            p_parts.append(cur_w)
                            cur_w = w
                    if cur_w:
                        p_parts.append(cur_w)
                else:
                    if not cur_s:
                        cur_s = s
                    elif len(cur_s) + 1 + len(s) <= max_chars:
                        cur_s = f"{cur_s} {s}"
                    else:
                        p_parts.append(cur_s)
                        cur_s = s
            if cur_s:
                p_parts.append(cur_s)
        else:
            p_parts = [p]

        for part in p_parts:
            sep = "\n\n" if current_chunk else ""
            if not current_chunk:
                current_chunk = part
            elif len(current_chunk) + len(sep) + len(part) <= max_chars:
                current_chunk = f"{current_chunk}{sep}{part}"
            else:
                chunks.append(current_chunk)
                current_chunk = part

    if current_chunk:
        chunks.append(current_chunk)

    return chunks or [text]


SINGLE_LETTER_WORDS = {"a", "e", "o", "u", "y", "i", "A", "E", "O", "U", "Y", "I"}
SPACED_LETTERS_REGEX = re.compile(
    r"(?<![^\s])[a-zA-Z\u00C0-\u024F](?: [a-zA-Z\u00C0-\u024F])+(?![^\s])"
)

from readgoblin.text.masking import (
    mask_placeholders as mask_translation_placeholders,
)
from readgoblin.text.masking import (
    unmask_placeholders as unmask_translation_placeholders,
)


def pre_normalize_scientific_text(text: str) -> str:
    """
    Separate punctuation and words glued to mathematical symbols or Greek letters
    from PDF extraction, e.g. 'transition,η=' -> 'transition, η='.
    """
    text = re.sub(r'([a-zA-Z0-9,;:])([α-ωΑ-Ωµ⟨|√])', r'\1 \2', text)
    text = re.sub(r'\b([a-z]{2,})([A-Zα-ωΑ-Ωµ][=≈≠≤≥])', r'\1 \2', text)
    text = re.sub(r'([a-zA-Z]{2,})([α-ωΑ-Ωµ])', r'\1 \2', text)
    return text


def collapse_spaced_letters(text: str) -> str:
    """
    Detect and collapse spaced-out letters common in scanned or justified PDFs,
    e.g. 'N ú m e r o   d e   h o r a s' -> 'Número de horas'.
    Preserves standalone natural language single-letter words (e.g., 'y', 'a', 'o').
    """
    def _repl(match: re.Match) -> str:
        s = match.group(0)
        tokens = s.split(" ")
        if len(tokens) == 2 and set(tokens).issubset(SINGLE_LETTER_WORDS):
            return s
        if len(tokens) >= 2 and all(len(t) == 1 and t.isalpha() for t in tokens):
            return "".join(tokens)
        return s

    return SPACED_LETTERS_REGEX.sub(_repl, text)


def has_repetition_loop(text: str) -> bool:
    """
    Check if a translated string contains degenerate repetition loops.
    E.g., 5+ consecutive identical words or 5+ consecutive repetitions of a 3+ letter token.
    """
    if re.search(r"(\b\w+\b)(?:\s+\1){4,}", text, re.IGNORECASE):
        return True
    if re.search(r"([a-zA-Z]{3,})\1{4,}", text):
        return True
    return False


class ArgosTranslator:
    """
    Offline neural translation model wrapper powered by Argos Translate.

    Purpose:
        Translates documents between supported languages locally. Splits long text into
        bounded 800-character segments to prevent OpenNMT model memory exhaustion.

    Usage:
        translator = ArgosTranslator(source_lang="en", target_lang="es")
        if translator.is_available():
            es_text = translator.translate("Hello world")
    """

    source_lang: str = "en"
    target_lang: str = "es"

    def __init__(self, source_lang: str = "en", target_lang: str = "es") -> None:
        """
        Initialize the ArgosTranslator instance with source and target languages.
        """
        self.source_lang = source_lang
        self.target_lang = target_lang
        self._trans = None

    @staticmethod
    def _ensure_stanza_offline() -> None:
        """
        Enforce offline mode for Stanza pipeline to prevent internet requests.
        """
        try:
            import stanza

            if hasattr(stanza, "DownloadMethod") and hasattr(stanza, "Pipeline"):
                orig_init = stanza.Pipeline.__init__
                if not getattr(orig_init, "_readgoblin_offline", False):

                    def offline_init(pipe_self, *args, **kwargs):
                        if "download_method" not in kwargs:
                            kwargs["download_method"] = stanza.DownloadMethod.REUSE_RESOURCES
                        return orig_init(pipe_self, *args, **kwargs)

                    offline_init._readgoblin_offline = True
                    stanza.Pipeline.__init__ = offline_init
        except Exception:
            pass

    def _get_translation(self):
        """
        Lazily resolve and load the installed Argos translation model for active language pair.

        Returns:
            Argos translation object.

        Raises:
            TranslationError: If language packages are not installed.
        """
        if self._trans is not None:
            return self._trans
        configure_argos_settings()
        self._ensure_stanza_offline()
        from argostranslate.translate import get_installed_languages  # type: ignore
        configure_argos_settings()

        langs = {l.code: l for l in get_installed_languages()}
        if self.source_lang not in langs or self.target_lang not in langs:
            install_local_models_if_available()
            reset_translation_cache()
            langs = {l.code: l for l in get_installed_languages()}

        if self.source_lang not in langs or self.target_lang not in langs:
            raise TranslationError(f"{self.source_lang.upper()}→{self.target_lang.upper()} model not installed.")
        self._trans = langs[self.source_lang].get_translation(langs[self.target_lang])
        if self._trans is None:
            raise TranslationError(f"{self.source_lang.upper()}→{self.target_lang.upper()} translation not available.")

        # Ensure CTranslate2 uses default compute type (avoids int8 degeneration on CPU)
        underlying = getattr(self._trans, "underlying", self._trans)
        if hasattr(underlying, "translator") and underlying.translator is not None:
            if getattr(underlying, "_rg_compute_type", None) != "default":
                underlying.translator = None
                underlying._rg_compute_type = "default"
        elif hasattr(underlying, "_rg_compute_type"):
            underlying._rg_compute_type = "default"

        return self._trans

    def is_available(self, source_lang: str | None = None, target_lang: str | None = None) -> bool:
        """
        Verify if the offline translation model is installed for the language pair.
        Uses fast disk check to avoid importing heavy CTranslate2 on startup.
        """
        src = source_lang or self.source_lang
        tgt = target_lang or self.target_lang
        return is_translation_pair_installed(src, tgt)

    def translate(self, text: str) -> str:
        """
        Translate input text into target language in 800-character chunks with
        structural placeholder preservation and hallucination guard.

        Purpose:
            Ensures reliable translation of large documents by processing chunks,
            protecting non-translatable elements (lines, URLs, math, code) and assembling
            the translated results cleanly.

        Usage:
            translated_text = translator.translate(source_paragraphs)

        Args:
            text: Source text to translate.

        Returns:
            Translated text string with preserved structure.

        Raises:
            TranslationError: If the model is not installed or translation encounters an error.
        """
        if not text.strip():
            return text
        try:
            trans = self._get_translation()
            text_norm = collapse_spaced_letters(text)
            text_norm = pre_normalize_scientific_text(text_norm)
            chunks = _chunk_text_safe(text_norm, max_chars=800)
            out = []
            for c in chunks:
                if len(c) > 120 and re.search(r"(: |; )", c):
                    clauses = re.split(r"(: |; )", c)
                    clause_out = []
                    i = 0
                    while i < len(clauses):
                        sub_text = clauses[i]
                        delim = clauses[i + 1] if i + 1 < len(clauses) else ""
                        if sub_text.strip():
                            m_sub, ph_sub = mask_translation_placeholders(sub_text)
                            tr_sub = trans.translate(m_sub)
                            if has_repetition_loop(tr_sub) and not has_repetition_loop(m_sub):
                                logger.warning(
                                    "Argos translation produced repetitive loop for clause; falling back to original text."
                                )
                                tr_sub = m_sub
                            r_sub = unmask_translation_placeholders(tr_sub, ph_sub)
                            clause_out.append(r_sub + delim)
                        else:
                            clause_out.append(delim)
                        i += 2
                    out.append("".join(clause_out))
                else:
                    masked_chunk, placeholders = mask_translation_placeholders(c)
                    translated_chunk = trans.translate(masked_chunk)

                    # Guard against degenerate repetition loops
                    if has_repetition_loop(translated_chunk) and not has_repetition_loop(masked_chunk):
                        logger.warning(
                            "Argos translation produced repetitive loop for chunk; falling back to original text."
                        )
                        translated_chunk = masked_chunk

                    restored_chunk = unmask_translation_placeholders(translated_chunk, placeholders)
                    out.append(restored_chunk)

            if len(chunks) == 1:
                return out[0]
            separator = "\n\n" if "\n\n" in text else " "
            return separator.join(out)
        except TranslationError:
            raise
        except Exception as e:
            raise TranslationError(str(e)) from e


def installed_english_targets() -> list[str]:
    """Codes of the languages with an installed English -> language model, in registry order."""
    from readgoblin.text.languages import get_translation_pair, secondary_language_choices

    targets = []
    for lang in secondary_language_choices("en"):
        if get_translation_pair("en", lang.code) is None:
            continue
        try:
            if is_translation_pair_installed("en", lang.code):
                targets.append(lang.code)
        except Exception:
            logger.debug("Could not check the en -> %s model", lang.code, exc_info=True)
    return targets
