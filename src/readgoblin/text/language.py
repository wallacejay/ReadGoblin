"""
Language detection module for ReadGoblin.

Provides fast heuristic and statistical language detection (English vs Spanish)
to automatically select the appropriate voice model and translation pairs.
"""

from __future__ import annotations

from typing import Protocol

from readgoblin.text.languages import is_supported, normalize_code, supported_codes

# Guarantee deterministic n-gram language detection across runs
try:
    from langdetect import DetectorFactory  # type: ignore
    DetectorFactory.seed = 0
except Exception:
    pass


class LanguageDetector(Protocol):
    """
    Protocol defining the interface for language detectors.

    Purpose:
        Decouples language identification strategies (heuristic, statistical, or neural).
    """

    def detect(self, text: str) -> str | None:
        """
        Detect the primary language of the input text string.

        Args:
            text: Sample string to evaluate.

        Returns:
            ISO 639-1 language code (e.g. 'en', 'es') or None if undetermined.
        """
        ...


class HeuristicDetector:
    """
    Hybrid heuristic and statistical language detector optimized for Spanish and English.

    Purpose:
        Quickly identifies whether text is Spanish or English without network calls.
        Uses Spanish stopwords and diacritical marks ('ñ', 'á', 'é', etc.) as fast heuristics,
        falling back to `langdetect` for ambiguous texts.

    Usage:
        detector = HeuristicDetector()
        lang = detector.detect("Este es un texto en español.")
        # returns 'es'
    """

    def detect(self, text: str) -> str | None:
        """
        Evaluate a text sample to determine if it is English or Spanish.

        Purpose:
            Samples the document text (favoring body content over header/affiliation metadata
            for longer texts), uses statistical n-gram detection via `langdetect`, and falls
            back to comparative stopword frequency analysis between English and Spanish.

        Usage:
            code = detector.detect(document_text)

        Args:
            text: Raw or cleaned document text.

        Returns:
            'es' for Spanish, 'en' for English, or None if the input is empty.
        """
        if not text or not text.strip():
            return None

        # Sample selection: for longer documents, sample from the body to avoid
        # affiliation/metadata bias in headers (e.g. Latin American universities in English papers).
        text_len = len(text)
        if text_len <= 3000:
            sample = text
        else:
            body_start = min(1000, text_len // 5)
            sample = text[body_start : body_start + 4000]

        # 0. Long documents: a single window can fall on an author list or a reference list (names look
        # Spanish to n-gram models), so three windows spread over the body vote and the majority wins.
        if text_len > 12000:
            try:
                from langdetect import detect as ld_detect  # type: ignore

                votes: list[str] = []
                for frac in (0.25, 0.5, 0.75):
                    start = int(text_len * frac)
                    window = text[start : start + 3000]
                    try:
                        votes.append(ld_detect(window))
                    except Exception:
                        continue
                for code in supported_codes():
                    if votes.count(code) >= 2:
                        return code
            except Exception:
                pass

        # 1. Primary detection: statistical n-gram analysis via langdetect
        try:
            from langdetect import detect as ld_detect  # type: ignore

            lang = normalize_code(ld_detect(sample))
            if is_supported(lang):
                return lang
        except Exception:
            pass

        # Also try beginning if body slice did not yield en/es
        if text_len > 3000:
            try:
                from langdetect import detect as ld_detect  # type: ignore

                lang = normalize_code(ld_detect(text[:3000]))
                if is_supported(lang):
                    return lang
            except Exception:
                pass

        # 2. Heuristic fallback: comparative relative frequency of functional words
        sample_lower = " " + " ".join(sample.lower().split()) + " "
        en_markers = [" the ", " is ", " are ", " and ", " of ", " to ", " with ", " that ", " this ", " for ", " we "]
        es_markers = [" el ", " la ", " los ", " las ", " del ", " que ", " para ", " por ", " una ", " este ", " esta "]

        en_score = sum(sample_lower.count(m) for m in en_markers)
        es_score = sum(sample_lower.count(m) for m in es_markers)

        if any(c in sample_lower for c in ["ñ", "á", "é", "í", "ó", "ú"]):
            es_score += 2

        if es_score > en_score:
            return "es"
        return "en"
