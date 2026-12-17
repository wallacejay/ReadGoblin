# Text Processing & Normalization Engine Guide 📖🔬

**ReadGoblin** incorporates a specialized pipeline for document ingestion, cleanup, normalization, and phonetic verbalization across scientific, academic, and literary works. Its primary goal is to ensure that neural Text-to-Speech engines (such as Piper and Sherpa-ONNX) vocalize formulas, mathematical symbols, structural metadata, and complex document hierarchies with maximum fluency—free from awkward silences, unhandled character crashes, or garbled syntax.

---

## 📑 Table of Contents

1. [Architecture of the Reading Pipeline](#1-architecture-of-the-reading-pipeline)
2. [Filtering & Suppression of Unwanted Content](#2-filtering--suppression-of-unwanted-content)
3. [Unpacking Academic Metadata](#3-unpacking-academic-metadata)
4. [Typographic Normalization & Artifact Healing](#4-typographic-normalization--artifact-healing)
5. [Greek Alphabet & Physical Units](#5-greek-alphabet--physical-units)
6. [Quantum Mechanics & Dirac Notation](#6-quantum-mechanics--dirac-notation)
7. [Mathematical Relations & Physical Operators](#7-mathematical-relations--physical-operators)
8. [Fractions & Fundamental Constants](#8-fractions--fundamental-constants)
9. [Narrative Literature, Novels & Poetry](#9-narrative-literature-novels--poetry)
10. [Special Scientific Font Decoding & WinAnsi Shifts (APS / Rev. Mod. Phys. / Oxford)](#10-special-scientific-font-decoding--winansi-shifts-aps--rev-mod-phys--oxford)
11. [Structured Document Ingestion (Markdown, HTML & EPUB)](#11-structured-document-ingestion-markdown-html--epub)

---

## 1. Architecture of the Reading Pipeline

Document processing operates across four sequentially decoupled layers before text reaches the audio synthesis engine:

```
[ Document (PDF / DOCX / EPUB / etc.) ]
                  │
                  ▼
  [ 1. Structural Ingestion & Unwrapping ]
       (unwrap_pdf_text / detect_headings)
       - Strips publisher cover sheets (IOP, arXiv, Elsevier, Wiley)
       - Unpacks titles, authors, institutional affiliations, and footnotes
       - Joins line-wrapped text while preserving paragraph boundaries
                  │
                  ▼
  [ 2. Global Typographic Normalization ]
       (normalize_text)
       - Resolves ligatures (fi, fl, ffi, ffl, etc.)
       - Recombines detached LaTeX accents (Type 1 fonts)
       - Heals raw PostScript glyph escapes (/Delta1, /Minus, etc.)
       - Dehyphenation (repairs line-wrapped hyphenated words)
       - Unifies physical constants (ħ, Ω, Δ) and broken fraction lines
                  │
                  ▼
  [ 3. Segmentation & Interface Control ]
       (split_paragraphs / InteractiveTextEdit)
       - Builds chunks for playback navigation and karaoke follow-along
                  │
                  ▼
  [ 4. Speech Sanitization & Phonetics (TTS) ]
       (sanitize_for_tts)
       - Bilingual Greek phonetic verbalization (ES / EN)
       - Dirac notation (kets, bras, brakets, spin state arrows)
       - Creation / annihilation operators (quantum daggers vs author footnotes)
       - Spin ladder operators and Pauli matrices
       - Mathematical relations (≪, ≫, ≃, ∼, ⊗, ⊕) and fractions
       - Safety net: strips non-phonetic characters to avoid engine crashes
                  │
                  ▼
         [ Neural TTS Engine ]
```

---

## 2. Filtering & Suppression of Unwanted Content

To ensure uninterrupted, natural reading, ReadGoblin detects and suppresses administrative boilerplate and repetitive artifacts:

| Detected Element | Raw Example | Treatment | Rationale |
| :--- | :--- | :--- | :--- |
| **Publisher download cover sheets** | *"Downloaded from IOPscience...", "arXiv:2101.00001v1 [quant-ph]", "ScienceDirect"* | **Entire page skipped** (`_is_publisher_download_cover`) | Automated repository covers are not part of the paper and clutter speech playback before reading begins. |
| **Journal running headers** | *"Phys. Rev. A 92, 053818 (2015)", "New J. Phys. 7 (2005) 12"* | Excluded from heading and section detection | Prevents every page flip from announcing a new chapter bearing the journal name. |
| **DOI links & citation URLs** | *"https://doi.org/10.5555/example.2005.012"* | Omitted or converted to *"web link [domain]"* | Avoids reading lengthy strings of numbers, slashes, and alphanumeric identifiers. |
| **Classification codes** | *"PACS numbers: 03.65.Ta, 42.50.Pq"* | Converted to `PACS code` or `MSC code` | Eliminates reciting long taxonomical numbers and periods from physics or mathematics classifications. |
| **LaTeX multi-row matrix tofu** | Characters `\u23a1-\u23a6`, open boxes `\u25a1`, etc. | **Silently removed** | These are vertical line assembly brackets that lack phonetic meaning. |
| **Author footnotes with daggers or asterisks** | *"Alice Smith† and Bob Jones\*"* | Author symbols stripped (`Alice Smith and Bob Jones`) | Distinguishes author footnote daggers from quantum creation operators ($a^\dagger$). |

---

## 3. Unpacking Academic Metadata

In two-column papers or dense scientific headers, PDF text extractors frequently concatenate the paper title, author list, institutions, and abstract into a single tangled paragraph.

ReadGoblin evaluates structural patterns and isolates each component:
1. **Article Title:** Isolated as the primary section header.
2. **Author Lines:** Identifies person names and co-author lists.
3. **Affiliations & Departments:** Blocks like *"Department of Physics, UNAM..."* are segregated into their own paragraphs.
4. **Publication History:** Lines like *"Received 12 January; published 25 May"*.
5. **Correspondence Emails:** Footnote tags like *"author@univ-a.example"* are detached to keep narrative text uninterrupted.

---

## 4. Typographic Normalization & Artifact Healing

### Ligatures
PDFs frequently combine character pairs into a single typographic glyph to optimize rendering:
- `ﬁ` $\rightarrow$ `fi`
- `ﬂ` $\rightarrow$ `fl`
- `ﬀ` $\rightarrow$ `ff`
- `ﬃ` $\rightarrow$ `ffi`
- `ﬄ` $\rightarrow$ `ffl`

### Line-wrap Dehyphenation
- `in- / teraction` $\rightarrow$ `interaction`
- `Hamilto- / nian` $\rightarrow$ `Hamiltonian`
- Protects valid hyphenated compound words (e.g., `light-matter`, `anti-Jaynes-Cummings`).

### Detached LaTeX Accents
When documents are compiled with legacy Type 1 fonts, accents frequently detach from vowels:
- Romance / French / Spanish words: `Boit ´e` $\rightarrow$ `Boité`, `Mat ´eriaux` $\rightarrow$ `Matériaux`, `Ph ´enom` $\rightarrow$ `Phénom`.
- Leading accented vowels: `´optica` $\rightarrow$ `óptica`, `´atomo` $\rightarrow$ `átomo`.
- **Function Word Guard:** Prevents false coalescence (`el ´ atomo` $\rightarrow$ `el átomo`, **not** `elátomo`; `de ´ optica` $\rightarrow$ `de óptica`, **not** `deóptica`).

### Punctuation Spacing & Speech Prosody
When formulas, acronyms, or subclauses lack spacing after commas (e.g., `LQU,uA(ω),`, `value,u`), speech synthesizers like Piper drop commas and merge the words into a single rushed token. ReadGoblin automatically normalizes punctuation spacing (`LQU,uA` $\rightarrow$ `LQU, uA`, `value,u` $\rightarrow$ `value, u`), restoring the natural breathing pauses and acoustic cadence.

### PostScript Type 1 Glyph Leaks (Missing ToUnicode CMap)
In papers using fonts such as `MathematicalPi-Four` or `Adobe Symbol` without an embedded ToUnicode CMap table:
- `/Minus` $\rightarrow$ `-`
- `/Plus` $\rightarrow$ `+`
- `/Equal` $\rightarrow$ `=`
- `/Delta1` or `/Delta` $\rightarrow$ `Δ`
- `/Psi1` or `/Psi` $\rightarrow$ `Ψ`
- `/Phi1` or `/Phi` $\rightarrow$ `Φ`
- `/Sigma1` or `/Sigma` $\rightarrow$ `Σ`
- `/Omega1` or `/Omega` $\rightarrow$ `Ω`
- `/Gamma1` or `/Gamma` $\rightarrow$ `Γ`
- Attached English prose words: `/Delta1adds` $\rightarrow$ `Δ adds`, `/Sigma1is` $\rightarrow$ `Σ is`, `/Delta1the` $\rightarrow$ `Δ the`.
- Subscripts and state vectors: `/Phi10` $\rightarrow$ `Φ0`, `|/Psi1−⟩` $\rightarrow$ `|Ψ−⟩`.
- Publisher logos: `/H9021DEUTSCHE` $\rightarrow$ safely stripped.

---

## 5. Greek Alphabet & Physical Units

Standard TTS voices often remain silent on Greek characters or mispronounce them using English phonetic heuristics. ReadGoblin verbalizes every letter according to the active reader language:

| Symbol | Pronunciation in Spanish (`es`) | Spoken Form in English (`en`) |
| :---: | :--- | :--- |
| $\alpha$ | alfa | alpha |
| $\beta$ | beta | beta |
| $\gamma$ / $\Gamma$ | gamma / Gamma | gamma / Gamma |
| $\delta$ / $\Delta$ | delta / Delta | delta / Delta |
| $\epsilon$ / $\varepsilon$ | épsilon | epsilon |
| $\zeta$ | zeta | zeta |
| $\eta$ | eta | eta |
| $\theta$ / $\Theta$ | theta / Theta | theta / Theta |
| $\kappa$ | kappa | kappa |
| $\lambda$ / $\Lambda$ | lambda / Lambda | lambda / Lambda |
| $\mu$ | mu | mu |
| $\nu$ | nu | nu |
| $\xi$ / $\Xi$ | xi / Xi | xi / Xi |
| $\pi$ / $\Pi$ | pi / Pi | pi / Pi |
| $\rho$ | rho | rho |
| $\sigma$ / $\Sigma$ | sigma / Sigma | sigma / Sigma |
| $\tau$ | tau | tau |
| $\phi$ / $\varphi$ / $\Phi$ | fi / Fi | phi / Phi |
| $\chi$ | ji | chi |
| $\psi$ / $\Psi$ | psi / Psi | psi / Psi |
| $\omega$ / $\Omega$ | omega / Omega | omega / Omega |
| $\hbar$ | h barra | h-bar |

### Units with micro ($\mu$)
- `10 μm` $\rightarrow$ `"diez micrómetros"` (ES) / `"10 micrometers"` (EN)
- `5 μs` $\rightarrow$ `"cinco microsegundos"` (ES) / `"5 microseconds"` (EN)
- `2 μg` $\rightarrow$ `"dos microgramos"` (ES) / `"2 micrograms"` (EN)

---

## 6. Quantum Mechanics & Dirac Notation

ReadGoblin includes dedicated support for quantum physics, atomic optics, and condensed matter theory:

### Kets and Bras
- Ground states: $|0\rangle$, $|1\rangle$ $\rightarrow$ `"ket 0"`, `"ket 1"`.
- States with characters or subscripts: $|\psi\rangle$, $|e\rangle$, $|g\rangle$, $|n+1\rangle$ $\rightarrow$ `"ket psi"`, `"ket e"`, `"ket g"`, `"ket n plus 1"`.
- **Spin States with Arrows:**
  - $|\uparrow\rangle$ $\rightarrow$ `"ket arriba"` (ES) / `"ket up"` (EN)
  - $|\downarrow\rangle$ $\rightarrow$ `"ket abajo"` (ES) / `"ket down"` (EN)
  - $|\uparrow, 0\rangle$ $\rightarrow$ `"ket arriba, 0"` / `"ket up, 0"`
  - $|\downarrow, N\rangle$ $\rightarrow$ `"ket abajo, N"` / `"ket down, N"`
- **States with Functions and Parameters:** $|n(\omega_\pm)\rangle$, $|u_\alpha(t+T)\rangle$ $\rightarrow$ vocalized as kets while preserving inner arguments.
- **Equations with Kets:** $|\Psi \pm n\rangle = 0$ $\rightarrow$ `"ket Psi plus or minus n = 0"`.
- **Bras:** $\langle \psi|$ $\rightarrow$ `"bra psi"`.
- **Brakets / Inner Products:**
  - $\langle 0 | 1 \rangle$ $\rightarrow$ `"braket 0 con 1"` (ES) / `"braket 0 1"` (EN).
  - $\langle n(\omega) | n(\omega_\pm) \rangle$ $\rightarrow$ `"braket n (omega) con n(omega mas o menos)"` (ES) / `"braket n (omega) n(omega plus or minus)"` (EN).
  - **Absolute Value Guard:** Expressions like $|x| < 1 \text{ and } |y| \le 5$ are **never** misinterpreted as kets or bras.

### Creation, Annihilation & Operator Hats
- Creation operator: $a^\dagger$, $\hat{a}^\dagger$, $\hat{a}_k^\dagger$, $\hat{a}^\dagger_k$, $\hat{c}^\dagger$ $\rightarrow$ `"a daga"`, `"a daga k"` (ES) / `"a dagger"`, `"a dagger k"` (EN).
- Annihilation operator: $\hat{a}$, $\hat{c}$, $\hat{U}$, $\hat{H}$ $\rightarrow$ `"a"`, `"c"`, `"U"`, `"H"`.
- Occupation number: $a^\dagger a$, $\hat{a}^\dagger \hat{a}$ $\rightarrow$ `"a daga a"` (ES) / `"a dagger a"` (EN).
- **Glued Operator Hats & Word Separation:** In PDF formula extractions where a hat operator is fused with a following conjunction or preposition (e.g., `(−1) ˆnand`), ReadGoblin separates the variable from the prose word (`ˆnand` $\rightarrow$ `n and`, `ˆxwith` $\rightarrow$ `x with`) before stripping modifiers, preventing unwanted pronunciation as words like "nand".

### Spin Ladder Operators & Pauli Matrices
- Pauli matrices: $\sigma_x$, $\sigma_y$, $\sigma_z$, $\sigma_0$, $\sigma_+$ $\rightarrow$ `"sigma x"`, `"sigma y"`, `"sigma z"`, `"sigma cero"` / `"sigma zero"`, `"sigma más"` (ES) / `"sigma plus"` (EN).
- **Subscript & PDF Space Artifacts:** Recognizes LaTeX macros (`\sigma_z`, `\sigma_{z}`), Unicode glyphs (`σ_z`), and spaced PDF extractions (`σ z`, `\sigma z`).
- **Parity Operators & Alternating Powers:**
  - $\Pi = \sigma_z \otimes (-1)^n$ or $\hat{\Pi} = \hat{\sigma}_z \otimes (-1)^{\hat{n}}$ $\rightarrow$ `"Pi igual a sigma z producto tensorial menos 1 a la n"` (ES) / `"Pi equals sigma z tensor product minus 1 to the n"` (EN).
  - Heals PDF extraction artifacts where superscripts lose vertical alignment and appear space-separated (e.g. `Π =σ z⊗(−1) n`).
  - Protects exponent hats in powers ($(-1)^n$, $x^n$, $2^n$) from operator hat stripping rules via negative lookbehinds.
- Spin ladder operators:
  - $s_-$ / $s−$ $\rightarrow$ `"s menos"` (ES) / `"s minus"` (EN)
  - $s_+$ / $s+$ $\rightarrow$ `"s más"` (ES) / `"s plus"` (EN)
  - $s_\pm$ / $s \pm$ $\rightarrow$ `"s más o menos"` (ES) / `"s plus or minus"` (EN)
  - $S_+$, $S_-$, $S_\pm$, $j_+$, $j_-$ $\rightarrow$ appropriately verbalized depending on context.
  - Standard algebraic expressions such as $s + 1$ remain intact as additions.

---

## 7. Mathematical Relations & Physical Operators

To prevent the TTS safety filter from discarding mathematical symbols and falling silent, ReadGoblin maps them to natural spoken phrases:

| Symbol | Spanish (`es`) | English (`en`) |
| :---: | :--- | :--- |
| $\ll$ | mucho menor que | much less than |
| $\gg$ | mucho mayor que | much greater than |
| $\simeq$ | aproximadamente igual a | approximately equal to |
| $\sim$ | del orden de | of the order of |
| $\otimes$ | producto tensorial | tensor product |
| $\oplus$ | suma directa | direct sum |
| $\pm$ | más o menos | plus or minus |
| $\mp$ | menos o más | minus or plus |
| $\times$ | por | times |
| $\div$ | dividido | divided by |
| $\sqrt{}$ | raíz de | square root of |
| $\infty$ | infinito | infinity |
| $\sum$ | suma de | sum of |
| $\prod$ | producto de | product of |
| $\int$ | integral de | integral of |
| $\partial$ | parcial de | partial of |
| $\nabla$ | gradiente | gradient of |
| $\ge$ | mayor o igual que | greater than or equal to |
| $\le$ | menor o igual que | less than or equal to |
| $\ne$ | distinto de | not equal to |
| $\approx$ | aproximadamente | approximately |
| $\equiv$ | equivalente a | equivalent to |
| $\propto$ | proporcional a | proportional to |
| $\in$ / $\notin$ | pertenece a / no pertenece a | in / not in |
| $\subset$ / $\supset$ | subconjunto de / superconjunto de | subset of / superset of |
| $\cup$ / $\cap$ | unión / intersección | union / intersection |
| $\forall$ / $\exists$ | para todo / existe | for all / there exists |

### Vector Calculus in Electrodynamics & Classical Mechanics

In advanced treatises on electromagnetism (Jackson, Griffiths, Zangwill) and analytical mechanics (Goldstein, Abraham & Marsden), vector differential operators are vocalized with their exact physical meaning before the TTS engine fragments them:

- **Divergence:** $\nabla \cdot \mathbf{E}$, $\nabla \cdot \mathbf{B}$ $\rightarrow$ `"divergencia de E"`, `"divergencia de B"` (ES) / `"divergence of E"`, `"divergence of B"` (EN).
- **Curl:** $\nabla \times \mathbf{E}$, $\nabla \times \mathbf{B}$ $\rightarrow$ `"rotacional de E"`, `"rotacional de B"` (ES) / `"curl of E"`, `"curl of B"` (EN).
- **Laplacian:** $\nabla^2 V$, $\nabla^2 \mathbf{A}$, $\nabla^2 \psi$ $\rightarrow$ `"laplaciano de V"`, `"laplaciano de A"` (ES) / `"Laplacian of V"`, `"Laplacian of A"` (EN), supporting both `∇²` and post-NFKC `∇2`.
- **Spatiotemporal Partial Derivatives:** $\frac{\partial}{\partial t}$, $\frac{\partial}{\partial x}$, $\frac{\partial}{\partial r}$, $\frac{\partial}{\partial \theta}$, $\frac{\partial}{\partial \phi}$ $\rightarrow$ `"parcial respecto a t"`, `"parcial respecto a x"` (ES) / `"partial with respect to t"`, `"partial with respect to x"` (EN).
- **Parenthetical Negative Factors & Parity Signs:** Factors like `(-1)` or `(-n)` are verbalized as `(minus 1)` (EN) / `(menos 1)` (ES) to prevent eSpeak from dropping the minus sign. When part of an alternating parity exponent (`(-1)^n`, `(-1)^{n}`, `(-1)^{\hat{n}}` or extracted PDF artifact `(−1) n`), they expand smoothly to `"minus 1 to the n"` (EN) / `"menos 1 a la n"` (ES).

---

## 8. Fractions & Fundamental Constants

1. **Reduced Planck Constant ($\hbar$):**
   - Raw variations: `\hbar`, `\bar{h}`, `¯h`, `h¯` $\rightarrow$ normalized to `ħ`.
   - Spoken form: `"h barra"` (ES) / `"h-bar"` (EN).
2. **Ohm Sign & Capital Delta:**
   - Unicode `Ω` (U+2126) $\rightarrow$ `Ω` (U+03A9).
   - Increment `∆` (U+2206) $\rightarrow$ `Δ` (U+0394).
3. **Typographic Fraction Slash (`⁄` / U+2044):**
   - Normalized to standard `/` for fluent vocalization: `δ⁄2g` $\rightarrow$ `"delta sobre 2g"` (ES) / `"delta over 2g"` (EN).
4. **Broken Vertical Extraction Fractions:**
   - Multi-line fractions: `1 2 ω` $\rightarrow$ `1/2 ω` $\rightarrow$ `"un medio omega"` (ES) / `"one half omega"` (EN).
   - Expressions like `(n + 1 2)ω` $\rightarrow$ `(n + 1/2)ω`.
   - Operator fractions such as `Ω 2 σ_z` or `ω0 2 sz` $\rightarrow$ `Ω / 2 σ_z` $\rightarrow$ `"Omega sobre 2 sigma z"` (ES) / `"Omega over 2 sigma z"` (EN).

---

## 9. Narrative Literature, Novels & Poetry

Reading narrative prose, classical novels, and poetry collections presents acoustic and typographic challenges entirely distinct from scientific texts:

### Digital Ebook Repository Filtering
E-books converted to PDF from digital repositories (such as Lectulandia, ePubLibre, FreeLibros) contain promotional footer watermarks on every page:
- `www.lectulandia.com - Página 25`
- `www.epublibre.org - Página 10 de 100`
- `Página 25` or `Pág. 12`
- **Treatment:** Cleanly scrubbed prior to paragraph re-composition, preventing voices from interrupting stories hundreds of times.

### Printed Pagination Markers (`[24]`, `[140]`)
In critical digital editions and poetry, physical folio numbers frequently appear isolated between stanzas or before trailing punctuation:
```text
O un boceto a pluma botánico
[27]
.
Alabeada por los vientos
```
- **Treatment:** Bracketed page numbers are eliminated and orphaned punctuation is reattached (`O un boceto a pluma botánico.`).

### Word-spacing Tab Character Normalization (`\t`)
Scanned and OCR-extracted books often use `\t` characters to simulate justified margins:
- `La\tcámara\toscura\tdel\tojo` $\rightarrow$ `La cámara oscura del ojo`.

### Epistolary Dates, Theater & Literary Divisions
ReadGoblin identifies structural breaks in epistolary novels, classic plays, and epic works to populate clean navigation marks (*ticks*) across the seek-bar:
- **Letters and diaries:** `4 de mayo de 1771`, `26 de mayo`, `16 de junio`, `May 4th, 1771`.
- **Literary and theatrical divisions:** `Libro Primero`, `Libro Segundo`, `Libro 1`, `Book One`, `Acto I`, `Escena II`, `Canto I`, `Jornada Primera`, `Jornada Segunda`, `Jornada Tercera` (Golden Age theater), `Cuadro Primero`, `Cuadro Segundo`, `Sainete Primero`.
- **Special sections and cast lists:** `El editor al lector`, `Prólogo`, `Epílogo`, `Prefacio`, `Nota del autor`, `Dramatis Personae`, `Personajes`, `Reparto`, `Elenco`, `Loa`, `Entremés`.
- **Numbered poems:** `5. HISTORIA DE UNA BAÑERA`, `65. UNA LECCIÓN DE VENGANZA`.

### Suppression of Character Dialogue Cues in Plays
In dramatic works (plays by Sor Juana Inés de la Cruz, Elena Garro, Goethe, Shakespeare), speaker names appear in capital letters before each line hundreds of times:
- `DOÑA ANA`, `DOÑA LEONOR`, `FAUSTO`, `MEFISTÓFELES`, `GENERAL DIÉGUEZ`, `CORONEL BAUTISTA`, `SOLDADO SANDOVAL`, `GENERAL ACOSTA: FISCAL`, `EL DIRECTOR`, `EL POETA`.
- **Treatment:** ReadGoblin detects honorific prefixes (`DOÑA`, `DON`, `SEÑOR`, `GENERAL`, `CORONEL`, `SOLDADO`, `ABOGADO`), courtroom/theatrical roles (`FISCAL`, `PRESIDENTE`, `AGENTE`), archetypes (`EL POETA`, `EL DIRECTOR`), and tracks candidate repetition across the document ($\ge 3$ occurrences). All dialogue markers are suppressed from heading detection to keep the seek-bar clean.

### Suppression of Book Running Page Headers
In scanned and printed books, chapter titles repeat on odd and even pages alongside page numbers:
- `24 LA PROMESA`, `26 LA PROMESA`, `28 LA PROMESA`, `1602 ANTONIO MUXÁN FUELLES`, `2 Foundations of Mechanics`, `4 Foundations of Mechanics`.
- **Treatment:** ReadGoblin correlates candidate base titles (in both ALL-CAPS and Title Case) across multiple page numbers, suppressing repetitive folio headers while preserving genuine chapter and section titles.

### Suppression of Printed Tables of Contents (TOC)
In scientific monographs and textbooks, initial printed tables of contents list chapter titles alongside terminal page numbers:
- `CHAPTER 1 Systems of Linear Equations 1`
- `CHAPTER 2 Matrix Algebra 34`
- `8.8 Neutrino types and masses 164 vi Contents`
- `14.2 The Ampere-Maxwell Law 456`
- `Acknowledgments xi`, `PREFACIO VII`, `222 xiii`
- **Treatment:** ReadGoblin differentiates legitimate chapter headings (`CHAPTER 1`, `1. Introduction`) from table-of-contents lines by identifying trailing Arabic or Roman page numbers, preventing duplicate entries on the navigation seek-bar.

### Equation, Scientific Notation & Solutions Manual Filtering
In physics solutions manuals and theoretical monographs, isolated formula fragments frequently mimic section headings:
- Scientific notation with powers of 10: `0 V Ceff v 1.584 x 10~12`
- Theoretical physics index series: `1.1 Ecuaciones de movimiento. 3 m i f i j`
- Primed variables and standalone voltage starts: `2 V e' 2 V 4 eo`, `1 V`
- **Treatment:** Heading candidates containing base-10 exponents (`x 10^`, `x 10~`), trailing single-letter index sequences (`m i f i j`), and primed electrical variables are strictly filtered out.

### Numbered Footnote & Archival Citation Filtering
In historical works, social science books, and research papers, numbered footnotes begin with digits that heading algorithms can confuse with sections:
- `2. Stuart McCook, States of Nature: Science, Agriculture and Environment in the...`
- `3. Warren Dean, Brazil and the struggle for rubber (Cambridge: Cambridge...`
- `5. Chris J. Sheperd, “Imperial Science: The Rockefeller Foundation...`
- `11. Respecto al tema “cienciaimperio” existen muchas...`
- `22. NACP, Records of the Office of Inter-American Affairs, RG 59...`
- `33. New York Botanical Garden...`
- `4 Comisión Nacional de Evaluación de la Política...`
- **Treatment:** A multi-layered heuristic filter identifies footnotes by analyzing the presence of publishers, parenthetical publication years, quotation marks around article titles, archival collections (*NACP, NARA, Records, Botanical Garden, Library*), and explanatory sentence openers (*Respecto a, Véase, Fuente, According to*). Authentic sections like `1. Introduction`, `2. Methodology`, and `3. Economic Growth` remain 100% intact.

### Spanish & Romance Narrative Dialogue Dashes
In Spanish narrative fiction with em-dash dialogue quotations (`-`):
- `-Nadie quiso escucharle -me contó-, y no abrían sus mensajes;`
- **Treatment:** Phonetically mapped to `Nadie quiso escucharle, me contó, y no abrían sus mensajes;`, allowing the voice to deliver the natural dramatic dialogue pause without uttering the word "guion" or "menos".
- A dash after a colon only marks speech (`dijo: —Vámonos` → `dijo: Vámonos`), and a dash never leaves a stray space before the comma it becomes (`señor —respondió` → `señor, respondió`).

### Redacted / Anonymized Historical Literary Names
In 18th- and 19th-century novels (Goethe, Stendhal, Dostoevsky, Austen):
- `el conde de M***` $\rightarrow$ `"el conde de M"`
- `the town of W***` $\rightarrow$ `"the town of W"`
- The voice gracefully omits reciting asterisks while maintaining historical prose elegance.

### Asterisms & Scene Dividers
- `* * *`, `***`, `~ ~ ~` $\rightarrow$ Cleaned into gentle narrative transitions without uttering asterisk symbols.

### Endnote Return Hyperlinks (`<<`, `>>`)
- In translator and scholarly endnotes (`(N. del T.) <<`), trailing `<<` symbols are stripped to prevent voices from reading *"less than less than"*.

---

## 9b. Scholarly Reading Refinements (EN/ES)
All of these are pronunciation fixes applied in `sanitize_for_tts` (ingestion keeps the original orthography), except the journal boilerplate, which `LayoutStage` removes.
- **Numeric ranges:** `10–20 mg` → "10 to 20"; `pp. 45–47`, `1990–1995` and en-dash ranges read as "to"/"a"; real subtraction is untouched.
- **Exponents & subscripts:** scientific notation (`1.2×10⁻³`), unit exponents (`m s⁻¹`), powers, sums and integrals; plain subscripts lose underscores/braces (`m_H` → "m H").
- **Arrows, comparisons, minus signs:** `→`, `⇒`, `≤`, `≥`, `≈` and the typographic minus are spoken; `|x| < 1` stays literal.
- **References:** `[12]`, `[1–3]`, `Eq. (3)`, `Ref. 24`, `refs 25–27` are verbalized or removed; author-year brackets are kept as text.
- **Units & symbols:** SI/biology units spoken in full with singular/plural (`50 ng/mL` → "50 nanograms per milliliter"), ions (`Ca²⁺`), `°C`; ambiguous single letters (`g`, `h`, `s`, `K`) require a space after the number.
- **Abbreviations:** `cf.`, `viz.`, `Dept.`, `Univ.`, month abbreviations before dates, `Ud./Vd.`, `s. XIX`, roman numerals after chapter/volume labels.
- **Journal/book boilerplate:** copyright lines, `Journal | Vol` running headers, ISSN footers, stand-alone DOI lines, article-type labels and Gutenberg wrappers are dropped. The `(Received … published …)` history line is deliberately kept (it is its own paragraph).
- **Dates:** ISO `2020-12-05` → "December 5, 2020" / "5 de diciembre de 2020"; `2020-2021` is still a range.
- **Glued footnote markers:** `regulated1,2`, `regulación3-5`, `editor.1 Next` lose the note number, but only after a lowercase word with a typical suffix (`-ed`, `-ion`, `-ción`, `-ado`…), so `CO2`, `base64`, `html5` and `B12` are never touched.
- **Shifted math fonts (RMP, PRL, OSA):** when a document shows the font signature (radical bars `ffiffi…` or `¼` plus at least four shifted glyphs), the ingestion repairs `¼`/`1/4` → `=`, `ffiffi… x p` → `√(x)`, `hxi` → `⟨x⟩`, `þ` → `+`, `ð…Þ` → parentheses, `@`/`!` → ħ/ω and `R`/`Z` before `∞` → `∫`. Without the signature none of this runs, so Icelandic words, exclamations, e-mails and recipe fractions are untouched.
- **Layout furniture:** lines that repeat on three or more pages once digits are masked (running headers, download stamps, `Author et al.` folios) are removed; plain title-case lines need five repeats. Author-contact footnotes, publisher link labels (`[CrossRef]`, `[PubMed]`) and TOC dot leaders are dropped as well.
- **Hyphenation:** a word that occurs both hyphenated and joined takes the document's majority spelling (`ex-citation`/`excitation`, `rotatingwave`/`rotating-wave`); proper-name compounds keep the hyphen.
- **Language detection:** documents over 12 000 characters use three windows and a majority vote, so long author lists do not flip an English paper to Spanish.
- **Web links:** URLs, `www.` addresses and DOIs are skipped by default; `sanitize_for_tts(..., speak_links=True)` restores the spoken form (`link to python dot org`, `DOI reference`). E-mail addresses are still spoken. This flag is the hook for a future settings toggle.
- **Known limits:** HTML tags in plain text, `N-1` with a capital letter, and `|f(x) − f(y)| < ε` (kept literal for an existing test).

---

## 10. Special Scientific Font Decoding & WinAnsi Shifts (APS / Rev. Mod. Phys. / Oxford)

During testing with a broad range of scientific PDFs, we found that documents compiled by publishers such as the *American Physical Society* (APS), *Reviews of Modern Physics*, and *Oxford University Press* frequently use proprietary or non-standard font encodings when lacking an embedded ToUnicode CMap. ReadGoblin implements dedicated disassembly layers to restore their mathematical meaning:

### Hexadecimal Figure & Diagram Decoding (`/Gxx`)
Some textbook publishers encode diagram axis labels using `/G` glyph names followed by their ASCII hexadecimal code:
```text
/G41/G6D/G70/G6C/G69/G74/G75/G64/G65 /G46/G72/G65/G71/G75/G65/G6E/G63/G79/G20/G28/G6B/G48/G7A/G29
```
- **Automatic Decoding:** Converts ASCII hexadecimal pairs into legible alphanumeric text:
  - `/G41.../G65` $\rightarrow$ `Amplitude`
  - `/G46.../G29` $\rightarrow$ `Frequency (kHz)`
  - `/G30 /G35/G30 /G31/G30/G30` $\rightarrow$ `0 50 100`
- **Special Mapped Glyphs:**
  - `/GF1` $\rightarrow$ `⟩` (Dirac ket closure, e.g., `/G7C/G65/GF1` $\rightarrow$ `|e⟩`)
  - `/GBD` $\rightarrow$ `|` (Dirac vertical bar)
  - `/GB5` $\rightarrow$ `µ` (microsecond prefix: `µs`)
  - `/GB1` $\rightarrow$ `±` (plus or minus)
  - `/GB0` $\rightarrow$ `°` (degrees)

### WinAnsi Font Shifts in Reviews of Modern Physics & APS
In approximately ~15% of APS theoretical physics articles, the embedded font remaps fundamental mathematical operators to extended WinAnsi characters:
- `ð` (eth) $\rightarrow$ `(` *(opening parenthesis)*
- `Þ` (capital thorn) $\rightarrow$ `)` *(closing parenthesis)*
- `þ` (small thorn) $\rightarrow$ `+` *(plus sign)*
- `¼` (vulgar fraction one quarter) $\rightarrow$ `=` *(equals sign when acting as a relational operator)*
- `/C1/C1/C1` $\rightarrow$ `...` *(ellipsis / continuation dots)*

**Restoration Example:**
| Raw Extracted Text | Healed by ReadGoblin | Final Spoken TTS Output |
| :--- | :--- | :--- |
| `ˆH0 ¼ ℏω ˆa† ˆa þ ℏΩ ˆb† ˆb. ð18Þ` | `H0 = ℏω a† a + ℏΩ b† b. (18)` | *"H sub zero equals h-bar omega a dagger a plus h-bar omega b dagger b. Eighteen"* |
| `ω(x) ≈ ω0 þ x ∂ω/∂x þ/C1/C1/C1 .` | `ω(x) ≈ ω0 + x ∂ω/∂x + ... .` | *"omega of x approximately equal to omega zero plus x partial derivative of omega..."* |

### Adobe MathematicalPi Fonts (`/H...`)
In quantum physics and condensed matter papers formatted with `MathematicalPi-One` and `MathematicalPi-Three` fonts, formulas expose raw `/H` glyph tags:
- `/H20849` $\rightarrow$ `(`
- `/H20850` $\rightarrow$ `)`
- `/H20841` and `/H20856` $\rightarrow$ `|` and `⟩` (Dirac Kets: `/H20841N−/H20856` $\rightarrow$ `|N−⟩`)
- `/H20855` $\rightarrow$ `⟨` (Dirac Bras)
- `/H6036` $\rightarrow$ `ħ` (reduced Planck constant)
- `/H9024` $\rightarrow$ `Δ` (capital Delta)
- `/H9268` $\rightarrow$ `σ` (Pauli matrix)
- `/H92750` / `/H9275` $\rightarrow$ `ω` (angular frequency)
- `/H9261` $\rightarrow$ `g` (coupling constant)
- `/H9278` $\rightarrow$ `ψ` (wavefunction psi)
- `/H20881` $\rightarrow$ `√` (square root)
- `/H33355` / `/H11011` $\rightarrow$ `≪` (much less than)
- `/H33356` $\rightarrow$ `≫` (much greater than)

**Restoration Example:**
```text
H = 1 2 /H6036/H9024/H9268ˆx + /H6036/H9261/H9268ˆz(aˆ† + aˆ) + /H6036/H92750aˆ†aˆ. /H208491/H20850
  ↓
H = 1/2 ħ Δ σ_x + ħ g σ_z (a† + a) + ħ ω a† a. (1)
```

### Diacritics in Surnames & Bibliographic References (`y`)
- Recombines detached acute and grave diacritics over the letter `y` in Czech and Slavic author names: `Drobn` y` $\rightarrow$ `Drobný`, `Stránsk` y` $\rightarrow$ `Stránský`.

---

## 11. Structured Document Ingestion (Markdown, HTML & EPUB)

ReadGoblin standardizes structured document formats (Markdown, HTML, EPUB) into clean, pause-delineated paragraphs while stripping site navigation, non-content boilerplate, and malformed tags without compromising mathematical expressions or nested semantics.

### Markdown Ingestion (`MarkdownReader`)

- **Thematic Breaks Precedence:**
  Thematic break lines (`---`, `***`, `___`) are matched with high priority via `^([-*_]\s*){3,}$` before bullet or list parsing. This prevents asterisms and scene dividers (e.g. `* * *`) from being misclassified as bullet list items.
- **List Item Segmentation & Pausing:**
  - Unordered lists (`-`, `*`, `+`) and ordered lists (`1.`, `2.`, etc.) are segmented into independent paragraphs. This ensures the speech engine inserts natural cadence pauses between list items rather than rushing them as a single continuous sentence.
  - Stateful `in_list` tracking guarantees that sequential numbered items (e.g., `1. first`, `2. second`) always break into distinct paragraphs even when buffers are non-empty, preventing list collapse.
- **Selective HTML Stripping:**
  - Instead of aggressive generic tag removal (`<[^>]+>`) which corrupts mathematical comparisons (e.g., `a < b and c > d`) and autolinks (`<https://...>`):
  - Stripping uses an explicit known-HTML tag whitelist (`br|p|div|span|b|i|em|strong|a|img|sup|sub|u|s|ul|ol|li|h[1-6]|table|tr|td|th|hr|kbd|mark|small|details|summary`).

### HTML & EPUB Ingestion (`HtmlReader` / `EpubReader`)

- **Container-Scoped `<header>` Preservation:**
  - Global website headers (top-level `<header>`) are suppressed as site navigation chrome.
  - Headers nested inside semantic content containers (`<article>`, `<section>`, `<main>`) are preserved as document or section titles.
- **EPUB Mode (`ignore_site_chrome=False`):**
  - In EPUB documents, chapter titles frequently appear in `<body><header>` or `<section><header>`. EPUB mode preserves `<header>` elements unconditionally.
  - Navigation elements (`<nav>`, such as EPUB3 `nav.xhtml` tables of contents) and footers (`<footer>`) remain strictly excluded across all modes.
- **Fault-Tolerant Container Purge for Malformed Markup:**
  - Web scrapes and converted documents frequently leave ignorable tags unclosed (e.g., `<article><nav>unclosed...`).
  - When closing a semantic container (`</article>`, `</section>`, `</main>`) or `</body>`, `_HTMLContentExtractor` automatically purges the ignorable tag stack, preventing trailing content in the document from being lost.


## 9c. User-Selectable Reading Rules

`readgoblin.speech.reading_options.ReadingOptions` (frozen dataclass, part of the sanitize cache key) holds the
speech-stage rules: `skip_links`, `skip_emails`, `strip_footnote_marks`, `spell_dates`. Profiles: `standard`
(intermediate: also skips e-mails, affiliations and captions; references, tables and formula condensing stay on), `content_only` (every rule on; the factory setting when nothing is saved), `literal`. The active options are persisted in QSettings
(`reading_rules/*`) and edited from the **Reading → Reading Rules...** menu (`ui/reading_rules_dialog.py`).
`sanitize_for_tts(text, lang, speak_links=None, options=None)` uses the active options when none are passed.
Ingestion-stage rules (page furniture, affiliations, references) are not user-selectable yet.

Silence-over-paragraph rules (`skip_references`, `skip_affiliations`, both off by default): `text/skipping.py` finds the
bibliography (a 'References'-style heading up to the next heading, plus dense clusters of citation-like paragraphs) and the
front-matter affiliation/contact lines; `Coordinator.get_chunks()` replaces those chunks with `SILENT_CHUNK` (zero-width
space), so indices, highlighting and the on-screen text stay intact while playback and audio export skip them. For
translated text the original's silenced paragraphs are mapped one-to-one (the translation worker returns exactly one
translated paragraph per source paragraph, translating long ones in pieces); if the counts still differ, nothing is silenced. The `content_only` profile enables both.

Further refinements: SI units after numbers (W, J, V, Pa and prefixed forms, mA/µA/nA, `m/s`, `m/s2`; a bare `A` is never
read as amperes); collaboration author lists and merged multi-affiliation blocks count as front-matter for
`skip_affiliations`; verse with longer lines (ragged lines each opening with a capital after an unfinished line) is
kept as separate lines even without `preserve_verse`, and `sanitize_for_tts` adds a brief pause at unpunctuated verse-line ends.

`skip_captions` silences paragraphs that open with a figure/table label ('Figure 3.', 'Tabla 2:'); `skip_tables` silences
number-dominated blocks and tables printed row by row (equations and prose with a few numbers are kept). Both are off by
default and enabled by the `content_only` profile.

`condense_formulas` (speech stage, off by default): a run of at least seven math-like tokens containing three or more
strong ones (operators, Greek letters, `f(x)`, `x2`) is read as the word 'equation' / 'ecuación'; short alphabetic tokens that
are not function words count as variable names, capitalised abbreviations ('Fig.') stay words, and the closing punctuation
of the run is kept. Also new: signature-gated decoding of Wiley symbol-font control codes, TeX accent glyphs in Spanish books,
swash capitals, layout slugs, dingbat runs, roman-numeral running headers, and `$` used as an integral sign.
