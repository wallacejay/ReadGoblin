# ADR 0001: Clean Ingestion vs. Speech Sanitization

**Date:** November 2026  
**Version:** 0.2.2b0 (`v0.2.2-beta`)  
**Status:** Approved / In Production  
**Reference:** Remediation Plan v3 (Phase 4)

---

## 1. Problem Context

ReadGoblin features two complementary text processing systems:
1. **Phonetic Rules and Direct Sanitization (`readgoblin.speech.sanitize`):** Optimized functions such as `sanitize_for_tts()`, featuring LRU caching and phonetic substitutions engineered specifically to feed neural TTS engines (Piper ONNX, Sherpa, SAPI5).
2. **Extensible Linguistic Rule Engine (`readgoblin.text.rules`):** A decoupled architecture based on `RuleRegistry`, `ExecutionContext` (with support for cooperative cancellation and progress reporting), and language-specific modules (`spanish.py`, `english.py`, `common.py`).

An architectural dilemma arose regarding whether linguistic expansions (such as expanding `"siglo XXI"` to `"siglo veintiuno"` or `"F.B.I."` to `"F B I"`) should execute during **document ingestion** (`unwrap_pdf_text`, readers) or **strictly on the TTS audio path** (`sanitize_for_tts`).

---

## 2. Architectural Decision: Option A (Clean Ingestion)

The project definitively adopts **Option A: Clean, Non-Destructive Ingestion**.

```
                   +-------------------------------+
                   |   Original Document (PDF,     |
                   |   EPUB, DOCX, ODT, TXT, etc)  |
                   +---------------+---------------+
                                   |
                                   v
                   +-------------------------------+
                   |   Clean Ingestion (Extractors)|
                   |   - Ligatures, LaTeX accents  |
                   |   - Dehyphenation             |
                   |   - Paragraph unwrapping      |
                   |   - Faithful visual layout    |
                   +---------------+---------------+
                                   |
                  +----------------+----------------+
                  |                                 |
                  v                                 v
   +-----------------------------+   +-----------------------------+
   |   GUI Preview & Editor      |   |       TTS Audio Route       |
   |   (Interactive view)        |   |     (sanitize_for_tts)      |
   |   - Displays "siglo XXI"    |   |   - Phonetic expansion      |
   |   - Displays "F.B.I."       |   |   - Verbalizes:             |
   |   - Search, selection,      |   |     "siglo veintiuno"       |
   |     and natural editing     |   |     "F B I"                 |
   +-----------------------------+   +--------------+--------------+
                                                    |
                                                    v
                                     +-----------------------------+
                                     | Neural TTS Engine           |
                                     | (Piper, Sherpa-ONNX)        |
                                     +-----------------------------+
```

### 2.1. Justification
1. **Visual Fidelity and Usability:**  
   Users expect to view and edit the document in the interactive editor exactly as authored. Mutating on screen `"1.ª edición"` into `"primera edición"` or `"siglo IV a. C."` into `"siglo cuatro antes de Cristo"` degrades the visual experience, breaks exact text search, and confuses the reader.
2. **Separation of Concerns:**  
   - **Ingestion:** Extract and repair layout artifacts (column line wraps, orphan folios/headers, broken ligatures) and restore readable paragraphs.
   - **Speech Synthesis:** Convert graphemes, abbreviations, and symbols into their audible phonetic representations suitable for the acoustic voice model.
3. **Golden Corpus Snapshot Stability:**  
   By keeping ingestion clean, structural golden corpus hashes remain deterministic and stable against tweaks or improvements in pronunciation rules.

---

## 3. Role of `process_document()` and `readgoblin.text.rules`

### 3.1. `process_document()`
- Serves as the batch/headless API for the normalization pipeline (`readgoblin.text.pipeline`).
- Executes all pipeline phases (unwrapping, dehyphenation, verse guards, and registered rules in the `RuleRegistry`).
- Used in automated integration test suites, CI benchmarks, and headless batch conversions without a graphical user interface.

### 3.2. `readgoblin.text.rules`
- Maintained as an extensible modular package.
- Provides clean contracts (`BilingualRule`, `Priority`, `ExecutionContext`).
- Enables adding new normalization rules without coupling directly to audio synthesis logic in `speech.sanitize`.
