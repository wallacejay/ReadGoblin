# ReadGoblin 📖🎙️

![Python 3.12](https://img.shields.io/badge/python-3.12+-blue.svg)
![Release](https://img.shields.io/badge/release-v0.5.0--beta-blue.svg)
[![Windows Test Suite](https://github.com/wallacejay/ReadGoblin/actions/workflows/tests.yml/badge.svg)](https://github.com/wallacejay/ReadGoblin/actions/workflows/tests.yml)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20(Source)-informational.svg)
![License](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)
![Offline](https://img.shields.io/badge/offline-100%25-brightgreen.svg)

**ReadGoblin** is a high-performance, 100% offline neural Text-to-Speech (TTS) desktop document reader built with Python and PySide6 (Qt). Engineered for scientific research papers, doctoral theses, textbooks, and literature, it transforms written documents into spoken audio with synchronized paragraph follow-along highlighting, interactive click-to-seek navigation, offline neural translation (English ↔ Spanish, French, German, Italian and Portuguese), zero-disk-temp audio streaming, and direct lightweight MP3 export.

> [!NOTE]
> **Platform & Roadmap**: ReadGoblin is currently validated primarily for **Windows 10 / 11**. Linux is fully supported for developers running directly from source (see [Linux Setup](#-linux-setup-from-source--development)), with standalone packaged releases (AppImage, Flatpak) and macOS support scheduled in the roadmap.

---

## 🌟 Key Features

- **100% Offline & Private**: Zero cloud API dependencies, zero network requests at runtime, zero telemetry. All text processing, neural synthesis, and translation run locally on your device.
- **Local translation cache**: Translated text is cached on your computer (up to 250 MB by default) so re-translating a document or resuming an interrupted translation is fast. It contains text of the documents you translated; turn it off, resize it or clear it in **Settings → Storage**.
- **Restore factory defaults**: **Settings → Storage** can reset settings and remove the recent files list, the cache, downloaded voices or translation models — you pick what to restore; the English starter voice is always kept.
- **Multi-Format Document Ingestion**:
  - **PDF**: Robust extraction using native C++ PDFium and font-aware page analysis (pypdf), featuring academic affiliation/abstract boundary preservation, multi-column reflow, dehyphenation, LaTeX accent cleanup, ligature normalization (`fi`, `fl`, `ff`), drama/theatre structure recognition (acts, scenes, jornadas, cuadros), running header deduplication, footnote citation filtering, and math notation sanitization.
  - **EPUB**: Full e-book support with spine-based reading order and chapter navigation.
  - **ODT**: Native OpenDocument Text parsing (LibreOffice / OpenOffice) preserving headings, paragraphs, and structured table grids.
  - **DOCX**: Rich document reading via `python-docx` with sequential paragraph, heading, list, and interleaved table extraction.
  - **HTML / HTM**: Web page and saved article parsing with automatic script/style stripping and entity decoding.
  - **RTF**: Pure-Python Rich Text Format tokenizer handling Unicode code points and standard formatting.
  - **Markdown**: Formatted parsing removing markup syntax while preserving readable structure and tables.
  - **TXT**: Fast UTF-8 and ANSI plain text loading.
- **Drag & Drop Document Ingestion**: Drag any supported file (`.pdf`, `.docx`, `.epub`, `.odt`, `.html`, `.rtf`, `.md`, `.txt`) directly into the reader window to load it instantly. Built-in validation alerts you with helpful guidance if multiple files or unsupported formats are dropped.
- **Rich Document Preview with Tables & Alignment**: Formatted original layout preview for `.docx`, `.odt`, `.html`, `.epub`, and `.md` with semantic table grids, paragraph alignments (center, right, justify), and clean typographic styling.
- **Copy-Paste & Direct Text Editing**: Paste raw text from your clipboard (`Ctrl+V`) directly into the reader with automatic language detection, or edit freely while reading is paused. Toggle the **Plain Text (Reading)** tab (**Settings → General**) at any time to inspect the normalized speech/prosody text stream in parallel without losing your editable original.
- **High-Quality Neural TTS Engines**:
  - **Piper TTS**: Fast, lightweight local neural voices (`.onnx` models) running via native executable integration.
  - **Sherpa-ONNX**: Next-gen offline neural speech synthesis.
  - **pyttsx3 Fallback**: System OS speech synthesizer compatibility across Windows and Linux.
- **Synchronized Paragraph Follow-Along**: High-contrast, reading-friendly paragraph chunk highlighting that smoothly auto-scrolls the active paragraph into optimal reading view (with smooth cubic scroll positioning) as playback advances.
- **Zero-Latency Rapid Transport & Debounced Navigation**: Instant paragraph and sentence navigation (`NEXT`, `PREV`, double-click seek) protected by a monotonic cancellation epoch (`_cancel_epoch`), in-flight Piper subprocess termination, and 180ms input debounce—eliminating audio delays, dead phrase buffering, and engine timeouts during rapid continuous interaction.
- **Interactive Double-Click Seek & Word-Style Editing**: Double-click any word or sentence in the preview to immediately begin speech playback from that exact location. Single-click provides standard cursor placement (`|`) for smooth text selection and full editing/deletion of pasted text.
- **Interactive In-Document Search**: High-performance floating search bar (`Ctrl+F`) with real-time match highlighting, occurrence counter, and bidirectional keyboard navigation across text and PDF page tabs.
- **Sectioned Seek Slider**: Proportional navigation slider with section ticks for document headings and percentage readouts.
- **Live Speed & Volume Control**:
  - Speed range from **0.5× to 2.0×** with live debounced updates.
  - System and worker volume scaling (**0% to 100%**).
- **Scientific, Quantum & Mathematical TTS Verbalization**: Specialized speech processing for quantum mechanics (Hamiltonians $\hat{H}, H_0, H_{\text{eff}}$, Dirac kets/bras, projectors $|e\rangle\langle e|$, expectation values $\langle a^\dagger a \rangle$, creation/annihilation daggers), hermitian conjugates (`+ h.c.`), differential calculus (Newton fluxions $\ddot{x}, \dot{x}$, Lindblad dissipators), and Maxwell vector field equations ($\nabla \cdot \mathbf{E}, \nabla \times \mathbf{B}, \nabla^2 V$).
- **First-Run Onboarding Setup Wizard**: Intuitive first-run assistant that automatically detects missing neural voices (the English LJSpeech Medium voice, trained on public-domain recordings, ships with the portable build; the setup recommends a voice for your secondary language, which follows the system language by default) and Argos translation packages. Features individual action progress bars (0-100%), real-time status badges (red ✕ Not Installed → live progress → green ✓ Installed), disabled lock states for pre-installed models, and flexible launch preferences (*'Don't show again'* / *'Setup Later'*).
- **Ultra-Lightweight Repository Footprint**: Clean repository and package footprint (~2.2 MB) with neural voices and translation packages fetched safely on-demand rather than bloating version control history.
- **Integrated Translation Model Manager**: In-app visual management dialog (**Menu ▾ → Manage Translation Models...**) with one-click package download, LCD progress tracking, and zero-trust security checks (domain allowlist, size quotas, anti-zip-slip validation).
- **Offline Machine Translation (English ↔ ES / FR / DE / IT / PT)**: One-click document translation powered by local Argos Translate models with live cancel support, clause-level segmentation preventing sentence truncation on colons/semicolons, and automatic placeholder preservation for quantum/mathematical formulas.
- **Direct MP3 Audio Export**: Export entire narrations directly to lightweight `.mp3` files (via `lameenc`) with background progress tracking on the LCD panel.
- **Split Export for Long Documents**: Export a book as one file, one file per chapter (short chapters are joined, long ones split) or files of a chosen length (3–240 minutes), with an estimate of duration and size before you start. Parts are numbered, tagged (ID3 title, album, track) and saved in a folder named after the document; cancelling removes the partial files.
- **Settings Window** (`Ctrl+,`): theme, reading text size and the Plain Text tab (General), the speech rules (Reading Rules), disk usage, translation cache and factory reset (Storage), and the shortcuts list (Keyboard Shortcuts).
- **Task Safety & Cancellation**: Responsive progress displays for translation and export with mutual action locking and dedicated cancellation controls (`✕ Cancel Translate`, `✕ Cancel Audio Export`).
- **Persistent Logging & Crash Resilience**: Multi-process safe rotating disk logs (`%LOCALAPPDATA%\ReadGoblin\logs`, or `logs\` next to the portable app), automatic `sys.excepthook` unhandled crash interception, and debug flag controls (`READGOBLIN_DEBUG=1`).
- **Forge UI (Dark / Light)**: Tactile "hardware" interface driven by a single token palette, with matching menus, dialogs and tooltips in both themes (`Ctrl+M` switches everything live, open dialogs included). See [Interface](#-interface).
- **Playback Stopwatch & Live Spectrum Analyzer**: The LCD shows elapsed time (estimated total in the tooltip, recalculated when you change the speed) and an 8-band spectrum analyzer computed from the audio actually being played; bars fall in silences and on pause.

---

## 🖼️ Interface

| Dark | Light |
| :---: | :---: |
| ![ReadGoblin dark theme](docs/images/ui-dark.png) | ![ReadGoblin light theme](docs/images/ui-light.png) |

- **Header LCD**: status text, playback stopwatch (`MM:SS`, or `H:MM:SS` past one hour) and a real-time spectrum analyzer. The stopwatch follows `NEXT`/`PREV`, `STOP`, `PAUSE` and seeking; its total is an estimate calibrated from the real duration of each spoken phrase.
- **Spectrum analyzer**: `speech/audio_tap.py` analyzes (FFT, log-spaced bands) the exact WAV the player is playing, so it works the same with every audio backend, including Windows `winsound`.
- **Theming**: every color lives in `ui/theme_tokens.py` (identical keys for dark and light). Widgets are styled through the stylesheet with `role` / `variant` properties; no hand-written colors outside the token file (enforced by a test).
- **Bundled fonts** (SIL Open Font License 1.1, license texts in `resources/fonts/`): [VT323](https://fonts.google.com/specimen/VT323) (LCD), [Silkscreen](https://fonts.google.com/specimen/Silkscreen) (wordmark), [Share Tech Mono](https://fonts.google.com/specimen/Share+Tech+Mono) (labels and menus) and [Literata](https://fonts.google.com/specimen/Literata) (reading view).
- **System fonts**: buttons use Segoe UI and combo boxes use Consolas, with fallbacks to Arial / DejaVu Sans and Courier New / DejaVu Sans Mono when they are not installed. They are not redistributed with ReadGoblin.

---

## 🏗️ Architecture & Module Design

ReadGoblin is engineered with a modular, decoupled architecture separating UI, coordination, domain state, document parsing, speech synthesis, and translation.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                readgoblin.ui (PySide6)                                 │
│  ┌────────────────────────┬──────────────────────────────┬──────────────────────────┐  │
│  │       MainWindow       │    DocumentPreviewWidget     │        SeekSlider        │  │
│  └───────────┬────────────┴──────────────┬───────────────┴──────────────────────────┘  │
│              │                           │                                             │
│  ┌───────────▼───────────────────────────▼──────────────────────────────────────────┐  │
│  │ Domain Controllers:                                                              │  │
│  │ • PlaybackController   • TranslationController   • ExportController              │  │
│  │ • PasteController      • TabSyncController       • MenuController                │  │
│  │ • ThemeController      • DocumentController      • MascotController              │  │
│  └───────────────────────────────────────┬──────────────────────────────────────────┘  │
│                                          │                                             │
│  ┌───────────────────────────────────────▼──────────────────────────────────────────┐  │
│  │ Background Workers: SpeakWorker, TranslateWorker, ExportWorker, LoadWorker       │  │
│  └───────────────────────────────────────┬──────────────────────────────────────────┘  │
└──────────────────────────────────────────┼─────────────────────────────────────────────┘
                                           │
┌──────────────────────────────────────────▼─────────────────────────────────────────────┐
│                            readgoblin.app (Core Coordinator)                           │
│  ┌──────────────────────────────────────────┬───────────────────────────────────────┐  │
│  │       Coordinator (Orchestration)        │     PlaybackStateMachine (9 St.)      │  │
│  └──────────────────────────────────────────┴───────────────────────────────────────┘  │
└──────────────┬──────────────────────────────────┬──────────────────────────────┬───────┘
               │                                  │                              │
┌──────────────▼─────────────┐      ┌─────────────▼──────────────┐ ┌─────────────▼───────┐
│    readgoblin.document     │      │     readgoblin.speech      │ │ readgoblin.translation  │
│ ┌────────────────────────┐ │      │ ┌────────────────────────┐ │ │ ┌─────────────────┐ │
│ │ PdfReader, DocxReader  │ │      │ │ PiperEngine, Sherpa    │ │ │ │ ArgosTranslator │ │
│ │ Markdown, TxtReader    │ │      │ │ Voice Registry & San.  │ │ │ │ Model Packaging │ │
│ └────────────────────────┘ │      │ └────────────────────────┘ │ │ └─────────────────┘ │
└────────────────────────────┘      └────────────────────────────┘ └─────────────────────┘
```

### Module Responsibilities

| Module | Purpose |
| :--- | :--- |
| [`readgoblin.app`](src/readgoblin/app) | Orchestrates workflow (`Coordinator`), enforces state transitions (`PlaybackStateMachine`), and standardizes domain exceptions. |
| [`readgoblin.document`](src/readgoblin/document) | Extensible document reader registry (8 formats: `PdfReader`, `DocxReader`, `EpubReader`, `OdtReader`, `RtfReader`, `HtmlReader`, `MarkdownReader`, `TxtReader`) returning structured `ExtractedDocument` objects. |
| [`readgoblin.text`](src/readgoblin/text) | Text normalization algorithms (dehyphenation, ligature resolution, sentence segmentation, heuristic language detection). |
| [`readgoblin.speech`](src/readgoblin/speech) | TTS abstraction layer (`TtsEngine`), Piper/Sherpa voice discovery, math notation speech sanitizer, and volume control. |
| [`readgoblin.translation`](src/readgoblin/translation) | Offline neural translation via Argos Translate with batching for large document paragraphs. |
| [`readgoblin.ui`](src/readgoblin/ui) | PySide6 graphical user interface with specialized domain controllers (`PlaybackController`, `TranslationController`, `ExportController`, `PasteController`, `TabSyncController`, `MenuController`, `ThemeController`, `DocumentController`, `MascotController`), custom `InteractiveTextEdit` with smooth paragraph/sentence follow-along highlighting, background threading workers, and theme styling. |
---

## 🔬 Scientific, Academic & Literary Text Processing Engine

ReadGoblin features an intelligent, multi-layer document processing and speech sanitization engine designed for scientific papers, theses, textbooks, literary novels, and poetry. It translates raw extracted PDF/e-book text into clear, fluent, natural speech without awkward symbols, chokes, or silences.

> [!NOTE]
> For complete technical specifications, character tables, and before/after examples, see the detailed [**Text Processing & Normalization Guide**](docs/TEXT_PROCESSING_GUIDE.md).

### 🛡️ What is Filtered & Ignored
- **Publisher Repository Covers**: Full-page splash covers from IOP Publishing, arXiv, Elsevier/ScienceDirect, ResearchGate, Springer, JSTOR, and Wiley are automatically recognized and skipped.
- **Digital Ebook Watermarks**: Periodic repository footers and page stamps (`www.lectulandia.com - Página X`, `epublibre`, `freelibros`, `espaebook`) are completely scrubbed.
- **Journal Running Headers**: Repetitive citations (`Phys. Rev. A`, `New J. Phys.`, DOIs, arXiv tags) are filtered out of heading detection to keep table-of-contents clean.
- **Book Running Page Headers**: Repeated printed book folio headers (`24 LA PROMESA`, `26 LA PROMESA`, `1602 ANTONIO MUXÁN`, `2 Foundations of Mechanics`, `4 Foundations of Mechanics`) are identified via frequency, multi-page correlation, and casing analysis (ALL-CAPS and Title Case) and suppressed.
- **Printed Book Tables of Contents (TOC)**: Printed book index entries with terminal page numbers (`CHAPTER 1 Systems of Linear Equations 1`, `8.8 Neutrino types and masses 164 vi Contents`, `Acknowledgments xi`, `PREFACIO VII`) are filtered out while preserving authentic standalone chapter headings.
- **Scientific Notation & Solution Manual Equations**: Formula fragments with scientific exponent notation (`1.584 x 10~12`), stray physics index sequences (`3 m i f i j`), and primed electrical notations (`2 V e' 2 V 4 eo`) are excluded from section detection.
- **Dense Formula Boundaries & Factorials**: Factorial expressions ($p!, n!, 10!, (n+1)!$) are guarded so sentence-splitters never fracture mathematical formulas across audio chunks, replacing unlistenable multi-line blocks with `[ecuación]` while retaining equation numbers.
- **Drama Character Cues**: Speaking character labels in plays (`DOÑA ANA`, `DOÑA LEONOR`, `FAUSTO`, `MEFISTÓFELES`, `GENERAL DIÉGUEZ`, `GENERAL ACOSTA: FISCAL`, `EL DIRECTOR`) are excluded from heading detection to prevent dialogue tags from flooding the seek-bar.
- **Numbered Footnote Citations & Archives**: Numbered footnotes and archival citations (`2. Stuart McCook, States of Nature...`, `22. NACP, Records of...`, `4 Comisión Nacional...`) are filtered out of sections while preserving authentic numbered sections (`1. Introduction`, `2. Methodology`).
- **Raw URLs & Technical Taxonomies**: DOIs and long URLs are converted to friendly spoken cues (`"enlace web [dominio]"`), and classification codes (PACS, MSC, JEL) become smooth placeholders.
- **Embedded Print Pagination & Stray Characters**: In-text bracketed page indicators (`[24]`) and orphaned punctuation are cleaned without breaking poetic verses or sentences.
- **Author Footnote Markers & Endnote Returns**: Footnote daggers (`†`, `‡`, `*`) attached to author names and ebook return hyperlinks (`<<`, `>>`) are cleanly stripped without deleting quantum creation operators ($a^\dagger$).
- **LaTeX Matrix Tofu**: Non-phonetic assembly glyphs (`\u23a1-\u23a6`) and unmapped tofu boxes are eliminated.

### 🧹 Typographic, LaTeX & Literary Normalization
- **Ligature Resolution**: Unpacks `ﬁ`, `ﬂ`, `ﬀ`, `ﬃ`, `ﬄ` into standard ASCII character pairs.
- **Hyphenation Repair (Dehyphenation)**: Merges words broken across line wraps while protecting legitimate compound terms (`light-matter`, `anti-Jaynes-Cummings`).
- **Spanish Dialogue & Narrative Incises**: Dialogue em-dashes (`—`) at line starts are converted into natural quotation pauses, and narrative incises (`—dijo él—`) are smoothed into commas so TTS voices do not utter "guion" or pause unnaturally.
- **Anonymized Literary Names**: 18th/19th-century redacted names (`conde de M***`, `ciudad de W***`) are read cleanly as initials (`conde de M`, `ciudad de W`).
- **Asterisms & Scene Dividers**: Decorative breaks (`* * *`, `***`, `~ ~ ~`) are converted into gentle paragraph transitions.
- **Epistolary Dates & Structural Headings**: Standalone diary/letter dates (`4 de mayo de 1771`) and literary divisions (`Libro Primero`, `Acto I`, `El editor al lector`, `Canto II`) are indexed accurately in the navigation tree.
- **Theatrical & Classical Drama Structure**: Recognizes classical Spanish Siglo de Oro acts (`Jornada Primera`, `Jornada Segunda`, `Jornada Tercera`), scenes (`Cuadro Primero`, `Cuadro Segundo`), short plays (`Sainete`, `Loa`, `Entremés`), and cast lists (`Dramatis Personae`, `Reparto`, `Elenco`) as genuine navigational headings.
- **LaTeX Detached Accents & Thesis Normalization**: Recombines separated diacritics (`Boit ´e` $\rightarrow$ `Boité`, `´optica` $\rightarrow$ `óptica`) and trailing-space accents on consonants in doctoral dissertations (`Cap´ ıtulo` $\rightarrow$ `Capítulo`, `interacci´ on` $\rightarrow$ `interacción`).
- **Operator Subscripts across Line Breaks**: Recombines dangling operator subscripts split across PDF line wraps (`ˆa†\n1ˆσ−` $\rightarrow$ `ˆa†1 ˆσ−`).
- **Diagram & Figure Hex Decoding**: Decodes Oxford/Adobe hexadecimal glyph names (`/G41/G6D...` $\rightarrow$ `Amplitude`, `/G28` $\rightarrow$ `(`, `/GF1` $\rightarrow$ `⟩`) so diagram labels and axis frequencies are cleanly verbalized.
- **APS / RevTeX WinAnsi Font Healing**: Restores corrupted publisher fonts (`ð` $\rightarrow$ `(`, `Þ` $\rightarrow$ `)`, `þ` $\rightarrow$ `+`, `¼` $\rightarrow$ `=`) and corrupted quantum expectation values (`h ˆa† ˆai` $\rightarrow$ $\langle \hat{a}^\dagger \hat{a} \rangle$, `j ¯α j2` $\rightarrow$ $|\alpha|^2$).
- **MathematicalPi & PostScript Font Decoding**: Restores quantum equations with Adobe MathematicalPi fonts (`/H20849` $\rightarrow$ `(`, `/H6036` $\rightarrow$ `ħ`, `/H9024` $\rightarrow$ `Δ`, `/H9268` $\rightarrow$ `σ`, `/H20841N−/H20856` $\rightarrow$ `|N−⟩`) and PostScript Type 1 glyphs (`/Minus` $\rightarrow$ `-`, `/Delta1` $\rightarrow$ `Δ`, `/Psi1` $\rightarrow$ `Ψ`).
- **Slavic & Czech Bibliographic Surnames**: Recombines detached acute/grave diacritics on letter `y` (`Drobn` y` $\rightarrow$ `Drobný`).
- **Fraction & Constant Unification**: Normalizes fraction slash `⁄` (U+2044) to `/`, `Ω` to `Ω`, `∆` to `Δ`, and variations `\hbar`, `\bar{h}`, `¯h` to `ħ` (*"h barra"* / *"h-bar"*).
- **Broken Vertical Fractions**: Heals line-extracted fractions (`1 2 ω` $\rightarrow$ `1/2 ω`, `Ω 2 σ_z` $\rightarrow$ `Ω / 2 σ_z`).

### 🗣️ Phonetic Verbalization (Spanish & English)

Full verbalization (numbers, ordinals, abbreviations, symbols and the notation below) is available for Spanish and English. French, German, Italian and Portuguese are read with a language-neutral sanitizer that only cleans the text (markup, links, footnote marks) and does not verbalize numbers or abbreviations.

- **Greek Alphabet**: Complete phonetic verbalization for all uppercase and lowercase Greek letters ($\alpha \dots \omega$, $\Gamma \dots \Omega$) and micro-prefixed units ($\mu\text{m}$, $\mu\text{s}$, $\mu\text{g}$).
- **Quantum Mechanics & Dirac Notation**:
  - **Hamiltonians & Energy Operators**: $\hat{H}, H_0, H_{\text{eff}}, H_{\text{int}}, H_n, H_\pm$ (*"Hamiltoniano"* / *"Hamiltonian"*), strictly protected against lowercase abbreviations ($h$).
  - **Hermitian Conjugate**: `+ h.c.` and `- h.c.` (*"más el conjugado hermítico"* / *"plus Hermitian conjugate"*), guarded against honorific abbreviations (`Dr. h.c.`, `H.C. Andersen`).
  - **Kets, Bras & Brakets**: $|0\rangle$, $|\psi\rangle$, $\langle \psi|$, $\langle 0|1\rangle$ (*"ket 0"*, *"bra psi"*, *"braket 0 con 1"*).
  - **Projectors & Outer Products**: $|e\rangle\langle e|$ (*"proyector ket e bra e"* / *"projector ket e bra e"*).
  - **Expectation Values & Modules**: $\langle \hat{a}^\dagger \hat{a} \rangle$ (*"valor esperado de a daga a"*), $|\alpha|^2$ (*"módulo de alfa al cuadrado"*).
  - **Spin State Kets**: $|\uparrow\rangle$, $|\downarrow\rangle$, $|\uparrow, 0\rangle$, $|\downarrow, N\rangle$ (*"ket arriba"*, *"ket abajo"* / *"ket up"*, *"ket down"*).
  - **Ket Equations & Parameter States**: $|n(\omega_\pm)\rangle$, $|\Psi \pm n\rangle = 0$ with absolute-value guard ($|x| < 1$).
  - **Creation & Annihilation Operators**: $a^\dagger$, $\hat{a}^\dagger_k$, $\hat{a}$, $a^\dagger a$ (*"a daga"*, *"a daga k"*, *"a daga a"*).
  - **Spin Ladder Operators**: $s_-$, $s_+$, $s_\pm$, $S_+$, $S_-$, $S_\pm$, $j_+$, $j_-$ (*"s menos"*, *"s más"*, *"s más o menos"*).
  - **Pauli Matrices**: $\sigma_x$, $\sigma_y$, $\sigma_z$, $\sigma_+$, $\sigma_-$.
- **Calculus, Differential Equations & Vector Fields**:
  - **Newton Fluxions**: $\ddot{x}$ (*"segunda derivada temporal de x"* / *"second time derivative of x"*), $\dot{x}$ (*"derivada temporal de x"* / *"time derivative of x"*).
  - **Lindblad Dissipation**: $\mathcal{D}[a]\rho$ (*"disipador de Lindblad de a aplicado a rho"* / *"Lindblad dissipator of a applied to rho"*).
  - **Commutators & Anticommutators**: $[A, B]$ (*"conmutador de A y B"*), $\{A, B\}$ (*"anticonmutador de A y B"*).
  - **Vector Calculus & Electrodynamics**: Divergence ($\nabla \cdot \mathbf{E} \rightarrow$ *"divergencia de E"* / *"divergence of E"*), curl ($\nabla \times \mathbf{B} \rightarrow$ *"rotacional de B"* / *"curl of B"*), Laplacian ($\nabla^2 V \rightarrow$ *"laplaciano de V"* / *"Laplacian of V"*), and partial derivatives ($\partial/\partial t$, $\partial/\partial x \rightarrow$ *"parcial respecto a t"* / *"partial with respect to t"*).
- **Physics Relations & Math Operators**:
  - $\ll$ (*"mucho menor que"* / *"much less than"*), $\gg$ (*"mucho mayor que"* / *"much greater than"*).
  - $\simeq$ (*"aproximadamente igual a"*), $\sim$ (*"del orden de"* / *"of the order of"*).
  - $\otimes$ (*"producto tensorial"* / *"tensor product"*), $\oplus$ (*"suma directa"* / *"direct sum"*).
  - Arithmetic, calculus, and logic symbols ($\pm$, $\mp$, $\sqrt{}$, $\sum$, $\prod$, $\int$, $\partial$, $\nabla$, $\ge$, $\le$, $\approx$, $\equiv$, $\propto$, $\in$, $\subset$, $\forall$, $\exists$).


### 🧱 Modular Text Pipeline & Extensible Bilingual Rule Engine

ReadGoblin organizes document normalization and section discovery into a decoupled, staged architecture (`readgoblin.text.pipeline`) backed by a **Bilingual Golden Corpus** and dual-layer snapshot verification:

```
┌───────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                       ReadGoblin Text Processing Pipeline                             │
├─────────────────┬───────────────────┬───────────────────────────────────┬─────────────────────────────┤
│  1. LayoutStage │ 2. ParagraphStage │        3. TypographyStage         │     4. SectionStage         │
├─────────────────┼───────────────────┼───────────────────────────────────┼─────────────────────────────┤
│ • Strip covers  │ • Unify sentences │ • TokenMasker (formulas/code/URLs)│ • Multi-factor Scoring      │
│ • Drop folios   │ • Dehyphenation   │ • Extensible Bilingual Registry   │ • Strict categorical vetoes │
│ • Asterisms     │ • Verse guard     │   - Common: ligatures, accents    │   (citations, drama, TOC)   │
│ • Repair tags   │ • Tabular guard   │   - Spanish (ES): incises, cues   │ • Hierarchical level filter │
│   & brackets    │ • Sentence chunks │   - English (EN): honorifics      │ • TOC deduplication         │
└─────────────────┴───────────────────┴───────────────────────────────────┴─────────────────────────────┘
```

- **Unified Token Masking (`readgoblin.text.masking`)**: Shared masking engine protecting equations, Dirac brackets, URLs, and code blocks between document ingestion and offline Argos translation (DRY).
- **Clean Document Ingestion vs. Neural Speech Sanitization**: ReadGoblin cleanly separates visual document extraction from auditory synthesis:
  - **Visual Ingestion (`readgoblin.document`, `unwrap_pdf_text`)**: Restores multi-column layouts, dehyphenates words across page boundaries, and cleans layout artifacts while preserving exact document orthography (`siglo XXI`, `F.B.I.`, `1.ª`) for faithful on-screen reading and editing. The poetic verse guard is available via pipeline metadata (`preserve_verse=True`).
  - **Speech Sanitization (`readgoblin.speech.sanitize`, `sanitize_for_tts`)**: Handles phonetic expansions at playback time (`siglo XXI` $\to$ `siglo veintiuno`, `F.B.I.` $\to$ `F B I`) with LRU caching, ensuring smooth, natural narration without altering the user's visible text.
- **Extensible Bilingual Rules (`readgoblin.text.rules`)**: Language-isolated rule modules (`common.py`, `spanish.py`, `english.py`) registered via `RuleRegistry` with priority ordering and cooperative cancellation (`is_cancelled`) powering batch transformations via `process_document()`.
- **HeadingClassifier by Weighted Scoring**: Replaces fragile regex cascades with multi-factor scoring (blank isolation, brevity, roman numerals, uppercase, division prefixes) and strict categorical vetoes (suppresses footnotes, journal running headers, character dialogue cues, and printed index folios).
- **Bilingual Golden Corpus (`tests/fixtures/corpus/`)**: 6 realistic archetypes (Quantum Physics, Siglo de Oro Theater, English Fiction, Historical Book with TOC, Doctoral Thesis, and Poetic Verses/Tables) verified via dual-layer semantic invariants and SHA-256 structural snapshots.
- **Backwards Compatibility & Unified Engine**: Public facades (`unwrap_pdf_text`, `detect_headings`, `normalize_text`) preserve 100% API compatibility, routing transparently to the unified pipeline architecture.

---

## 🚀 Getting Started

### Prerequisites

- **Python**: 3.12 or higher (standard installation from [python.org](https://www.python.org/downloads/))
- **Package Manager**: Standard `pip` and built-in `venv` module (included with Python by default)
- **Supported Operating Systems**:
  - **Windows (Official Beta)**: Windows 10 / 11 (x64, ARM64) — *Primary release platform with full validation*
  - **Linux (Development / Experimental)**: Ubuntu 22.04+, Linux Mint 21+, Fedora 38+, Debian 12+, Arch, etc. — *Supported from source; official package in post-beta roadmap*
  - **macOS**: *Planned for post-beta roadmap*
- **Audio Output**:
  - **Windows**: Native Win32 audio (`winsound.PlaySound`, with a temporary `.wav` file written per sentence and deleted immediately after playback) for stutter-free, zero-latency playback.
  - **Linux (Dev)**: Native command-line audio players (`paplay`, `pw-play`, `aplay`) with zero disk writes, 220ms DAC wake-up padding, and natural hardware buffer flush.

### Installation (Windows — Recommended)

1. **Clone the repository**:
   ```powershell
   git clone https://github.com/wallacejay/ReadGoblin.git
   cd ReadGoblin
   ```

2. **Create and activate a virtual environment**:
   - **PowerShell**:
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```
   - **Command Prompt (CMD)**:
     ```cmd
     python -m venv .venv
     .\.venv\Scripts\activate.bat
     ```

3. **Install dependencies**:
   ```powershell
   pip install -e ".[dev]"
   ```
   *(Or using requirements file: `pip install -r requirements-dev.txt`)*

4. **Piper Neural Engine**:
   - For source installations / Git clones, Piper is **not** included in the repository. Download `piper_windows_amd64.zip` from [Piper releases](https://github.com/rhasspy/piper/releases) and extract it into `piper_bin/` (ensuring `piper_bin/piper.exe` exists).
   - *(Note: Pre-packaged Release ZIPs distributed on GitHub Releases already include the Piper binary).*

5. **Neural Voice Models**:
   - Voice models are not pre-installed in the repository to keep repository size minimal.
   - When launching ReadGoblin for the first time, a setup wizard offers the recommended voice and translation models for your secondary language, which follows the system language until you choose one. The portable Windows build already includes the English starter voice (`en_US-ljspeech-medium`).
   - You can also download voices at any time via **Menu ▾ → Manage Voices...**, or manually copy `.onnx` and `.onnx.json` model files into the `voices/` directory.
   - **Environment Variable (`READGOBLIN_VOICES_DIR`)**: You can override the voices directory by setting `READGOBLIN_VOICES_DIR` to any custom writable folder path.

6. **Offline Translation Setup (Optional)**:
   Translation models can be installed directly with a single click in the graphical interface via **Menu ▾ → Manage Translation Models...**. Select the language pair you need (for example English → Spanish) and click **Install**. Download integrity is secured by domain whitelisting and quota validation (cryptographic SHA-256 verification planned for a future release).

---

### 🐧 Linux Setup (From Source / Development)

> [!NOTE]
> ReadGoblin is cross-platform capable by design. You can run ReadGoblin directly from source on Linux:

1. **Install Linux System Audio Packages**:
   ```bash
   sudo apt install alsa-utils pulseaudio-utils espeak-ng  # Debian / Ubuntu / Linux Mint
   sudo dnf install alsa-utils pulseaudio-utils espeak-ng  # Fedora
   ```

2. **Clone and create virtual environment**:
   ```bash
   git clone https://github.com/wallacejay/ReadGoblin.git
   cd ReadGoblin
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -e ".[dev]"
   ```

3. **Piper Binary on Linux**:
   ReadGoblin automatically detects `piper` if placed in `piper_bin/piper` (`chmod +x piper_bin/piper`) or installed in your system `PATH` (downloadable from [Piper releases](https://github.com/rhasspy/piper/releases)). System `espeak-ng-data` directories (including Debian/Ubuntu/Mint multiarch paths) are resolved automatically.
   *(Note: **Sherpa-ONNX** also works completely out-of-the-box on Linux as an alternative neural engine).*


---

## 🖥️ Running the Application

Launch ReadGoblin from any shell (PowerShell, Bash, or Zsh):

```bash
python -m readgoblin
```

Or via direct module execution:
```bash
python src/readgoblin/main.py
```

### Basic Workflow:
1. **Open, Drag, or Paste a Document**: Click **📂 Open Document** (or press `Ctrl+O`), or simply **drag and drop** any supported document (`.pdf`, `.docx`, `.epub`, `.odt`, `.html`, `.rtf`, `.md`, `.txt`) directly into the window. Alternatively, paste raw text directly (`Ctrl+V`) to start reading immediately.
2. **Select Voice & Language**: Language is automatically detected; adjust the language and voice comboboxes as needed.
3. **Control Playback**: Press **Space** or click **▶ PLAY** to start listening.
4. **Click to Seek & Search**: Double-click any word or sentence in the preview pane to immediately jump playback there. Press `Ctrl+F` to search keywords across document and PDF tabs.
5. **Translate**: Click **🌐 Translate** (or press `Ctrl+T`) to view and listen to the translation; the button shows the active direction (for example **EN→ES**). When an English document can go into several installed languages, a small window asks which one (the last choice is preselected); once translated, the same window offers the original text, the current translation or another language, which is always translated from the original text. With a single language, clicking again switches between the original and the translation. Active translation tasks can be canceled with **✕ Cancel Translate**.
6. **Export Audio**: Click **💾 Export MP3** (or press `Ctrl+E`) to save the narration as a standalone `.mp3` file, or split it by chapter or by length, with background progress tracking on the LCD panel.

---

## ⌨️ Keyboard Shortcuts

| Shortcut | Action | Description |
| :--- | :--- | :--- |
| `Space` | **Play / Pause** | Toggle playback or resume from exact paused word |
| `Left Arrow` | **Previous Sentence** | Step back one sentence (crosses chunk boundaries) |
| `Right Arrow` | **Next Sentence** | Step forward one sentence |
| `+` or `=` | **Speed Up** | Increase playback speed by `+0.1x` |
| `-` | **Slow Down** | Decrease playback speed by `-0.1x` |
| `Ctrl + Up` | **Volume Up** | Increase audio volume by `+10%` |
| `Ctrl + Down` | **Volume Down** | Decrease audio volume by `-10%` |
| `Ctrl + O` | **Open Document** | Show file browser dialog |
| `Ctrl + F` | **Find in Document** | Open floating search bar with match counter |
| `Ctrl + T` | **Translate Document** | Toggle translation in the active direction / Cancel |
| `Ctrl + E` | **Export Audio** | Open MP3 audio export dialog / Cancel export |
| `Ctrl + W` | **Clear Document** | Reset document view and clear active text |
| `Ctrl + +` / `Ctrl + -` | **Text Size** | Increase / decrease the reading text size (zoom on the PDF page view) |
| `Ctrl + M` | **Theme Toggle** | Switch between Dark and Sage Light themes |
| `Ctrl + ,` | **Settings** | General, Reading Rules, Storage and Keyboard Shortcuts tabs |
| `F1` | **Shortcuts Help** | Open the Keyboard Shortcuts tab of Settings |
| `Alt + F4` | **Exit** | Close ReadGoblin |

---

## 🧪 Testing

ReadGoblin maintains a comprehensive automated unit and integration test suite with 808 tests covering document extraction, LaTeX normalization, quantum mechanics sanitization, state management, centralized worker lifecycle management, volume scaling, audio pipeline streaming, and offline constraints.

Run the full test suite:
```powershell
pytest
```

Run unit and integration suites with verbose output:
```powershell
pytest tests/unit/ tests/integration/ -v
```

Verify offline operation (asserts zero socket network connections during playback and translation):
```powershell
pytest tests/integration/test_offline.py -v
```

---

## 🙏 Acknowledgments & Credits

ReadGoblin is proudly powered by and deeply indebted to the open-source speech synthesis, natural language processing, and accessibility communities:

- **[Piper TTS](https://github.com/rhasspy/piper) (Rhasspy & Nabu Casa / Michael Hansen)**: For the revolutionary, ultra-fast local neural TTS engine and the remarkable [Piper Voices](https://github.com/rhasspy/piper-voices) collection that makes high-quality offline narration possible on everyday hardware.
- **[Sherpa-ONNX](https://github.com/k2-fsa/sherpa-onnx) (k2-fsa / Next-gen Kaldi team & Fangjun Kuang)**: For the outstanding, highly optimized cross-platform embedded speech processing framework and diverse ecosystem of VITS neural voice models.
- **[Argos Translate](https://github.com/argosopentech/argos-translate) (Argos Open Tech)**: For providing robust, fully offline neural machine translation packages based on OpenNMT.
- **Open Source Python & Audio Community**: Sincere thanks to the maintainers of `PySide6`, `pypdf`, `python-docx`, `lameenc`, and all upstream libraries.

ReadGoblin is developed with the help of AI coding assistants (OpenCode, Claude and Gemini) used for code generation, refactoring, reviews and documentation. Every change is reviewed, tested against the project's offline test suite and released by the maintainer.

---

## 📄 License & Compliance

- **ReadGoblin** is licensed under the [**GNU Affero General Public License v3.0 (AGPL-3.0)**](LICENSE).
- **Dependency Stack** (all AGPL-compatible):
  - `PySide6`: LGPL-3.0
  - `pypdf`: BSD-3-Clause
  - `python-docx`: MIT
  - `markdown`: BSD-3-Clause
  - `argostranslate`: MIT
  - `pyttsx3`: MPL-2.0
  - `lameenc`: LGPL-3.0-or-later
  - `piper`: MIT (its bundled eSpeak NG: GPL-3.0-or-later)
  - `sherpa-onnx`: Apache-2.0
- **Included voice and other third-party components**: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). The portable build ships them with their license texts.
- **Privacy Guarantee**: 100% offline runtime. No user data, documents, or speech synthesis logs leave the local machine.

