"""
Application error hierarchy for ReadGoblin.

Provides domain-specific exceptions for document ingestion, translation,
and text-to-speech engine operations.
"""

from __future__ import annotations


class ReadGoblinError(Exception):
    """
    Base exception for all domain-specific errors in ReadGoblin.

    Purpose:
        Serves as the root exception class, allowing callers to catch any
        application-specific failure with a single handler.

    Usage:
        try:
            coordinator.open_document(path)
        except ReadGoblinError as err:
            logger.error("ReadGoblin failure: %s", err)
    """


class OperationCancelledError(ReadGoblinError):
    """
    Raised when a long-running operation is cancelled by the user.

    Purpose:
        Distinguishes deliberate user cancellations from actual errors or failures.
    """


class DocumentReadError(ReadGoblinError):
    """
    Raised when reading or parsing a document fails.

    Purpose:
        Indicates input I/O failures, corrupt files, or unsupported formats.

    Usage:
        raise DocumentReadError("Failed to open or parse document.")
    """


class NoTextExtractedError(DocumentReadError):
    """
    Raised when a document contains no readable text.

    Purpose:
        Identifies scanned image-only PDFs or empty files where OCR would be
        required but is intentionally unsupported.

    Usage:
        raise NoTextExtractedError("Document contains no extractable text.")
    """


class UnsupportedFormatError(DocumentReadError):
    """
    Raised when a file format is not supported by any registered reader.

    Purpose:
        Informs the user that the file extension (e.g. legacy .doc) cannot
        be parsed and suggests converting to a supported format (.docx).

    Usage:
        raise UnsupportedFormatError("Unsupported format. Please convert to .docx.")
    """


class TranslationError(ReadGoblinError):
    """
    Raised when offline text translation fails.

    Purpose:
        Captures missing translation models, Argos package errors, or runtime
        translation failures.

    Usage:
        raise TranslationError("English to Spanish model not installed.")
    """


class TtsError(ReadGoblinError):
    """
    Raised when text-to-speech synthesis fails.

    Purpose:
        Encapsulates failures in speech engine initialization, missing voice
        models, or audio device output issues.

    Usage:
        raise TtsError("Could not start speech engine.")
    """
