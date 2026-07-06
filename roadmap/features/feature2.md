# Feature 2: End-User Experience for Math-Heavy Readers

## Goal

Feature 1 guarantees every artifact is *well-formed* (valid LaTeX, validated, repairable). Feature 2 makes the output *trustworthy and usable* for the actual target user: a student or research intern working through a paper heavy with proofs, theorems, and notation.

Three current design choices quietly break the experience for exactly this user:

1. **PDF extraction destroys math before anything sees it** — PyMuPDF mangles display equations into garbled Unicode, so every downstream generator reconstructs math from noise. No QC layer can recover fidelity the input never had.
2. **Truncation cuts proofs to their first paragraph** — proofs are truncated to 2,000 chars and sections to 3,000 (`generators.py:_truncate_text`), but a real proof is 5–20× that. The current "deep-dive" explains the opening of a proof while reading as if it were complete.
3. **Generated explanations carry no provenance** — QC validates LaTeX syntax, not mathematical correctness. An LLM proof explanation can be fluently wrong, and a student by definition can't tell.

## Explicitly Out of Scope (Backlog, not this feature)

* Semantic validators (`MathematicalCoverageValidator`, `SymbolConsistencyValidator`, `ProofExplanationValidator`) and `"proof"`/`"theorem"` QC profiles — that is **Feature 3**, which builds on this feature's ground-truth equations (2.1) and symbol table (2.4)
* QC dashboard / metrics aggregation
* Batch mode / arXiv-category watch mode
* Parallelizing generation phases (noted in the LangGraph decision record below; separate effort)

## Decision Record: LangGraph

**Do not adopt LangGraph now; remove `langgraph` and `langchain-anthropic` from dependencies.**

The pipeline is a straight line, and the hand-rolled JSON checkpointing already covers persistence/resume. LangGraph would genuinely buy only three things:

- **Parallel fan-out** over sections/theorems — achievable with `asyncio.gather` + a rate-limit semaphore, no framework needed
- **Human-in-the-loop interrupts** — `needs_human_input` is currently set but never handled; a CLI prompt loop suffices
- **Dependency-ordered proof generation** over the theorem DAG — the one truly graph-shaped part of the domain, currently approximated by the linear `running_proof_summary`

Revisit LangGraph if/when dependency-ordered parallel proof scheduling is built. Until then it is dead weight and attack surface. The `*_tool` dual-export pattern can remain (cheap) but is no longer justification for carrying the dependency.

---

## Item 2.1 — LaTeX-Source Ingestion (highest leverage in the entire project)

**Files:** `papermentor/tools/latex_source.py` (new), `papermentor/tools/structure_detection.py`, `papermentor/agent/state.py`, `papermentor/main.py`

**Description:**
Most arXiv papers publish their LaTeX source at `arxiv.org/e-print/<id>` (a tarball). Parse the `.tex` instead of the PDF and the pipeline gets, for free: equations **verbatim**, `\begin{theorem}`/`\begin{lemma}`/`\begin{proof}` environments, labels, and cross-references. Structure detection becomes near-deterministic for LaTeX papers, and Feature 1's "preserve equations verbatim" system-prompt rule becomes actually achievable instead of aspirational.

**Requirements:**
- Fetch the e-print tarball; resolve the main `.tex` file (look for `\documentclass`); flatten `\input`/`\include`; strip comments
- **Security note:** the tarball is untrusted input — extract with member-name validation (reject absolute paths and `..` components), cap total extracted size, extract to a temp dir inside the vault. This inherits the path-traversal findings from the security review; do not extract naively
- Deterministic structure-detection path over LaTeX environments (`section`, `theorem`, `lemma`, `proposition`, `equation`, `align`), producing the same manifest schema the LLM path produces today
- `extraction_method` gains a `"latex_source"` variant; PDF + PyMuPDF (and Nougat when quality score < threshold) remain the fallback for source-less papers
- Fallback chain: latex_source → pymupdf → nougat, recorded in state

**Acceptance criteria:**
- For a known math-heavy paper with published source, the manifest's equations match the source `.tex` byte-for-byte (modulo whitespace)
- A paper with no e-print source falls back to the PDF path with no behavior change
- A malicious tarball containing `../evil.tex` or an absolute path member is rejected, not extracted

**Why first:** every downstream generator improves at once; it also de-risks Feature 3's semantic validators, which need ground-truth equations to compare against.

---

## Item 2.2 — Chunked, Untruncated Proof Walkthroughs

**Files:** `papermentor/tools/generators.py`, `papermentor/agent/prompts/section4_proof.py`, `models.yaml`

**Description:**
Replace truncation with **chunk-and-stitch** for proofs and long sections: split at logical steps, walk through each chunk with running context, join the outputs into one walkthrough.

**Requirements:**
- Split long proof/section text at paragraph or proof-step boundaries into chunks sized to the provider's context budget
- Each chunk's generation receives a short running summary of prior chunks (same pattern as `running_proof_summary`)
- Stitched output is a single markdown chunk per node — no change to vault layout, QC wiring (`run_with_qc` wraps each chunk generation), or state schema beyond per-node chunk counts
- Aggressive truncation becomes a **per-provider setting** in `models.yaml` (e.g. `truncate_chars` under the groq provider) rather than the hardcoded default

**Acceptance criteria:**
- A proof longer than 10,000 chars produces a walkthrough that covers its final step (verifiable by asserting content from the tail of the proof appears in the output, with mocked LLM echoing input markers)
- Groq provider still truncates per its config; Anthropic/OpenAI/Google do not truncate by default
- Each chunk generation goes through `run_with_qc` and records token usage individually

---

## Item 2.3 — `papermentor ask`: Interactive Q&A Over a Processed Paper

**Files:** `papermentor/main.py`, `papermentor/agent/prompts/ask.py` (new), `models.yaml` (new `ask` task per provider)

**Description:**
`papermentor ask 2301.01234 "why does Lemma 3.2 give the bound in Theorem 3.1?"` — answered from state the pipeline already persists (checkpoint, chunks, manifest, concept registry). Students don't study by reading one long document; they study by interrogating the step they're stuck on. The notes are the map; the Q&A is the tutor. This is the feature that turns a summarizer into a *mentor*.

**Requirements:**
- New CLI command `ask <arxiv_id> <question>`; fails cleanly if no checkpoint exists ("process the paper first")
- Context selection: keyword-match the question against section titles, theorem labels, and concept slugs to pick relevant chunks (embeddings can come later — don't block on them); include the overview chunk always
- One `ask` task entry in `models.yaml` for every provider; route through `_run_model` so budget/usage tracking and backoff apply
- Answers must cite which chunk/section/theorem they drew from

**Acceptance criteria:**
- Asking about a theorem pulls that theorem's chunk (plus dependencies) into the prompt — verifiable with a mocked LLM asserting on prompt contents
- Token usage appears in `usage_log.jsonl` under task `ask`
- Budget `hard_stop` blocks the call with a clear message

---

## Item 2.4 — Notation/Symbol Table

**Files:** `papermentor/tools/generators.py`, `papermentor/agent/prompts/symbol_table.py` (new), `papermentor/agent/graph.py` / `papermentor/main.py` (new pipeline node), `models.yaml`

**Description:**
Heavy-math papers live and die by notation. The equation glossary is close, but what a student needs on page 14 is "what was $\mathcal{F}_t$ again, and where was it defined?" Generate one table per paper: **symbol · meaning · where introduced**.

**Requirements:**
- With 2.1 in place, harvest candidate symbols deterministically from LaTeX source (macros, subscripted letters, calligraphic/blackboard symbols); only the "meaning" column needs the LLM
- New pipeline node `symbol_table` (chunk + `completed_outputs` key + QC wiring via `run_with_qc`, `profile="default"`), placed after section walkthroughs so meanings can draw on generated context
- Rendered as a markdown table near the top of `notes_final.md`, after prerequisites

**Acceptance criteria:**
- For a paper with LaTeX source, every symbol appearing in ≥3 equations is present in the table with a non-empty meaning and a section reference
- Node participates in QC (`qc_results["symbol_table"]` populated) and checkpointing like every other node

**Note:** this table is the natural substrate for Feature 3's `SymbolConsistencyValidator`.

---

## Item 2.5 — Prerequisites Ordered and Linked at Point of Use

**Files:** `papermentor/tools/vault.py`, `papermentor/tools/concept_registry.py`, `papermentor/agent/graph.py`

**Description:**
Surface the concept registry where the reader actually is.

**Requirements:**
- Insert Obsidian wikilinks (`[[gradient_descent]]`) at the first mention of a registry concept inside each section walkthrough during final stitching (post-generation text pass — do not ask the LLM to emit wikilinks; deterministic replacement is reliable and free)
- Prerequisites chunk gains a suggested reading order: "before section 4, read [[concept_a]] and [[concept_b]]" — derivable from which sections mention which concepts (data already in the manifest)
- Longer term (not this feature): a `papermentor graph` command exposing the concept↔paper graph

**Acceptance criteria:**
- `notes_final.md` for a processed paper contains wikilinks that resolve inside an Obsidian vault rooted at `VAULT_PATH` (concept files are at `concepts/<slug>.md`)
- Wikilink insertion never fires inside math delimiters (`$...$` / `$$...$$`) — use Feature 1's `extract_latex` spans to mask math regions before replacement

---

## Item 2.6 — Provenance Markers (trust and honesty)

**Files:** `papermentor/agent/prompts/system.py`, `papermentor/agent/prompts/section4_proof.py`, `papermentor/tools/vault.py`

**Description:**
Make the output honest rather than pretending to solve verification: the reader must always know what is *quoted from the paper* versus *generated explanation*.

**Requirements:**
- Quote theorem statements **verbatim** (from LaTeX source, per 2.1) in a blockquote at the top of each proof deep-dive
- Walkthroughs cite the paper's own equation/section numbers at every step (system-prompt rule, appended as a delimited section like Feature 1's Task 1.1)
- Visual convention enforced at stitch time: blockquote = paper's words, prose = generated explanation; a one-line legend in the notes frontmatter/header explains the convention

**Acceptance criteria:**
- Every `theorem_*` chunk in `notes_final.md` begins with a blockquoted verbatim statement
- System-prompt diff is an appended, clearly-delimited section; no prompt-builder signatures change

---

## Suggested Sequencing

| Order | Item | Why this order |
|---|---|---|
| 1 | 2.1 LaTeX-source ingestion | Root fix; everything downstream improves at once |
| 2 | 2.2 Chunked proofs | Core product promise for the target user; needs 2.1's clean input to shine |
| 3 | 2.6 Provenance markers | Cheap once 2.1 provides verbatim source; changes prompts + stitching only |
| 4 | 2.4 Symbol table | Mostly deterministic post-2.1; feeds Feature 3 |
| 5 | 2.3 `ask` command | Highest user value, but benefits from 2.1/2.2 improving the grounded context |
| 6 | 2.5 Wikilinks + reading order | Polish on the registry asset; independent, can be done anytime |

## Outcome Summary

| Item | Outcome |
|---|---|
| 2.1 | Equations and theorem structure taken verbatim from arXiv LaTeX source; PDF path demoted to fallback |
| 2.2 | Proof walkthroughs cover entire proofs via chunk-and-stitch; truncation is a per-provider opt-in |
| 2.3 | `papermentor ask` answers questions grounded in already-persisted paper state |
| 2.4 | Per-paper symbol table: symbol · meaning · where introduced |
| 2.5 | Concept wikilinks at point of use + suggested reading order |
| 2.6 | Verbatim-vs-generated provenance convention throughout the notes |

## Backlog (explicitly deferred)

- Feature 3: semantic QC validators + `"proof"`/`"theorem"` profiles (builds on 2.1 ground truth and 2.4 symbol table)
- Embedding-based retrieval for `ask` (keyword matching ships first)
- `papermentor graph` concept-graph command
- Dependency-ordered parallel proof generation (the trigger for re-evaluating LangGraph)
