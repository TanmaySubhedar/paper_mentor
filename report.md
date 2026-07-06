# PaperMentor — Codebase Analysis & Roadmap Report

*Date: 2026-07-03 · Scope: full codebase, Feature 1 (roadmap/features/feature1.md) implementation audit, security review, and next-step recommendations.*

---

## 1. Executive Summary

PaperMentor is an agentic pipeline that turns arXiv papers into structured, LaTeX-correct study notes. The codebase is in **good shape for its stage**: clean modular layout, a resumable checkpointed pipeline, multi-provider LLM support, and — as of the recently merged `feat/latex-compatible-output` branch — a complete node-level QC framework with validation, retry, and a two-tier (deterministic + LLM) repair engine.

**Headline results:**

- **Feature 1 is effectively fully implemented.** 16 of 18 tasks are ✅ complete with spec-matching behavior; 2 are ⚠️ partial (details in §4). The full test suite passes: **41 passed, 0 failed**.
- **One high-severity security issue**: LLM-derived strings (concept names, section IDs) flow unsanitized into filesystem paths, enabling path traversal via a prompt-injected paper (§6).
- **One functional bug**: the daily token budget "hard stop" documented in CLAUDE.md is **not enforced on the main pipeline** — only on QC retries and repairs (§6).
- **One configuration bug**: the `anthropic` provider's `quality_check` task points at `openai/gpt-4o-mini`, so an Anthropic-only setup crashes at the quality-check phase (§5).
- The biggest structural risk is **orchestrator duplication**: `main.py:_run_pipeline()` and `agent/graph.py:run_agent()` are two parallel implementations of the same pipeline that have already drifted (§5).

---

## 2. What the Project Is and Where It Stands

### Purpose
Transform an arXiv ID into `notes_final.md`: overview → prerequisites (with a reusable cross-paper concept registry) → per-section walkthroughs → proof deep-dives → equation glossary → synthesis → quality check. All math must be valid MathJax/Obsidian-renderable LaTeX — this is the product's core differentiator, and Feature 1 built the enforcement machinery for it.

### Current state (per the knowledge graph: 213 nodes, 575 edges, 18 communities)
- `run_with_qc()` is now the most-connected node in the codebase (38 edges) — the QC wrapper genuinely mediates every generator call, exactly as the Feature 1 spec intended.
- Core abstractions: `AgentState` (checkpointed TypedDict), `QCResult`/`QCManager`, `handle_qc_outcome()`, `models.yaml` provider config, `_run_model()` → `call_llm_with_backoff()`.
- No import cycles detected. Subsystems are cleanly separated (arxiv fetch, PDF parsing, structure detection, generators, QC, vault, budget).
- Recent commit history shows disciplined incremental delivery: system-prompt math rules → QC core → repair engine → runner → per-concept prereq gating → full pipeline wiring → Retry-After fix.

### Test coverage
41 tests across 6 files, all passing. QC is well covered (`test_qc_runner.py`: 9 tests, `test_qc_repair.py`: 12 tests, `test_graph.py`: 4 QC-focused tests). Gaps: no tests for `structure_detection.py`, `vault.py`, `budget_tracker.py`, `arxiv.py`, or an end-to-end mocked pipeline run.

---

## 3. Architecture Assessment

**Strengths**
- **Checkpoint/resume design** — JSON state after every phase makes crash recovery and per-chunk retry genuinely work; this is rare discipline for a project this young.
- **QC escalation ladder** — validate → deterministic auto-fix (free) → targeted LLM repair (cheap, budget-gated per expression) → full node regeneration with feedback → `needs_human_input`. This is a well-designed cost-aware repair strategy and is implemented exactly in that order (`papermentor/qc/runner.py:69-138`).
- **Concept registry** — cross-paper concept reuse is a real moat: the more papers processed, the cheaper and more consistent future runs get.
- **Provider abstraction** — `models.yaml` + `LLM_PROVIDER` cleanly supports Anthropic/Google/OpenAI/Groq, including free-tier operation with aggressive truncation and backoff.

**Weaknesses**
- **Two orchestrators.** `main.py:_run_pipeline()` (what the CLI actually runs) and `agent/graph.py:run_agent()` (what the docs describe) duplicate the entire phase sequence. They have already diverged: `run_agent()` has **no checkpointing at all** — no `_save_state` calls — so anyone invoking it directly loses the resume guarantee. Every future phase must be added twice or the paths drift further.
- **`codebase.md` is stale** — it predates the entire QC subsystem and documents signatures that have since changed (e.g. `generate_equation_glossary` is now `(equations_json, arxiv_id)`).
- **Feedback injection is heuristic** — `_inject_feedback_into_args` (`qc/runner.py:24-35`) appends retry feedback to the *largest string positional arg*. Works for all current generators, but a future generator whose largest string isn't the content argument would silently mis-inject.
- **LangGraph is a dependency but unused** — `build_graph()` is a placeholder; `langgraph` + `langchain-anthropic` sit in runtime deps adding install weight and attack surface for zero current value.

---

## 4. Feature 1 Implementation Audit (task-by-task)

Verified against code with file:line evidence. Full suite: **41 passed**.

| Task | Description | Status | Evidence / Notes |
|---|---|---|---|
| 1.1 | Math rules in system prompt | ✅ | `agent/prompts/system.py:26-44` — all six required rules, appended as a delimited section |
| 1.2 | QC core classes | ✅ | `qc/core.py:5-49` — `ValidationResult`, `QCResult`, `QCValidator` protocol, `QCManager`; unknown profile raises clear `KeyError`; pure logic, no I/O |
| 1.3 | Profile registry | ✅ | `qc/profiles.py:3-7` — only `"default"`, with the required future-work comment |
| 1.4 | LaTeX extraction utility | ✅ | `qc/latex_utils.py:13-110` — handles escaped `\$`, no `$$`/`$` double-count, document order; goes beyond spec by emitting unclosed expressions as malformed entries |
| 1.5 | `LatexValidator` | ✅ | `qc/validators/latex.py:20-90`; `pylatexenc` added to `pyproject.toml:18`. Minor: pylatexenc import is try/except-guarded — if missing, the parse check silently weakens |
| 1.6 | `qc_results` state + safe checkpoint loading | ✅ | `agent/state.py:48`; `main.py:62` `setdefault`; stored as plain dicts via `dataclasses.asdict` — old checkpoints load without `KeyError` |
| 1.7 | `run_with_qc` wrapper | ✅ | `qc/runner.py:38-144`, `MAX_RETRIES=3`; budget checked at top of every attempt, `hard_stop` breaks. Note: spec's acceptance text ("exactly MAX_RETRIES calls") contradicts its own pseudocode; implementation follows the pseudocode (1 initial + 3 retries), and tests assert that |
| 1.8 | Retry feedback injection | ✅ | `qc/feedback.py:9-29` with generic fallback. **Deviation:** injects into the largest string arg heuristically instead of documented per-call-site choices |
| 1.9 | QC reporting + per-phase persistence | ✅ CLI / ⚠️ `run_agent` | CLI path checkpoints after every node (`main.py:118-121`). `graph.py:run_agent()` — the file the spec targeted — never checkpoints |
| 1.10 | Budget-gated retries | ✅ | `tests/test_qc_runner.py:97-145` — hard_stop mid-retry halts further calls; token recording via `_run_model` not bypassed |
| 1.11 | Pilot on eq_glossary | ✅ | `main.py:258-266`, `graph.py:138-146`. Deviation: glossary signature changed to `(equations_json, arxiv_id)`; `running_proof_summary` no longer passed. Style: inline `__import__("json")` at `graph.py:140` |
| 1.12 | Rollout to all nodes | ✅ | All six node types wired in both orchestrators. Prereq QC runs **before** `save_concept()` and failing concepts are not cached (`graph.py:56-61`, verified by test). `retry` re-enters `_run_pipeline`, so retried chunks flow through QC |
| 1.13 | Consolidated escalation helper | ✅ | `handle_qc_outcome` (`qc/runner.py:147-160`) — appends (not overwrites) `human_input_reason`; used at all ~11 call sites |
| 2.1 | Deterministic auto-fix | ✅ | `qc/repair.py:18-49` — missing delimiter fixed; ambiguous brace → `None`; already-valid → `None` (all spec edge cases tested) |
| 2.2 | Revalidate → fix → revalidate | ✅ | `repair.py:52-71` — replacements applied back-to-front by offset; multi-expression integrity tested |
| 2.3 | LLM targeted repair | ✅ | `repair.py:101-147` — hard_stop returns `None` with zero LLM calls; `record_token_usage("latex_repair")` once; garbage responses rejected by `_looks_like_latex`; `latex_repair` present in models.yaml for **all four providers**. Minor: `` .strip("`") `` won't fully clean a ```` ```latex ```` fenced response |
| 2.4 | Full escalation strategy | ✅ | `runner.py:69-138` — exact spec order (budget → auto-fix → LLM repair → regeneration), all three acceptance scenarios covered by tests |
| 2.5 | End-to-end repair validation | ⚠️ | All three test fixture classes exist and pass. The **manual E2E run** on a real paper (with `latex_repair` entries in `usage_log.jsonl` and a spot-checked `notes_final.md`) is not evidenced anywhere in the repo — treat as not done |

**Verdict:** Sprint 1 and Sprint 2 are done to a high standard. The two ⚠️ items are (a) `run_agent()` lacking checkpointing (really a symptom of the dual-orchestrator problem), and (b) the un-run manual validation for 2.5 — one real paper run away from closure.

---

## 5. Configuration & Hygiene Issues

1. **`models.yaml:36` — cross-provider misconfiguration (functional bug).** The `anthropic` provider's `quality_check` uses `openai/gpt-4o-mini`. With only `ANTHROPIC_API_KEY` set, every run fails at the quality-check phase. Fix: point it at an Anthropic model.
2. **`models.yaml:134` — `temperature: 0.`** (parses as 0.0 but is clearly a typo).
3. **Dated model IDs.** `claude-sonnet-4-5` / `claude-haiku-3-5` are one-to-two generations old. Refresh to current models (e.g. Haiku 4.5 for the cheap tasks) for better quality per dollar — especially for structure detection, where output quality gates the whole pipeline.
4. **`pyproject.toml:21` — `pytest>=9.1.0` in runtime dependencies** (also duplicated in dev extras as `>=8.0.0`). Move to dev only.
5. **`uv.lock` is gitignored** (`.gitignore:7`). Installs are unreproducible and silently pick up new `litellm` majors. Commit the lockfile.
6. **README.md is broken** — stray code fence around line 30, an orphaned "4." step, and a leftover conversational AI closing line ("If you want, I can also add a short CI workflow…"). Unprofessional for a public repo; rewrite.
7. **`.env.example` is incomplete** — missing `LLM_PROVIDER`, `GEMINI_API_KEY`/`GOOGLE_API_KEY`, and `GROQ_API_KEY` despite all four providers being supported.
8. **`codebase.md` is stale** relative to the QC subsystem and changed signatures.
9. **`datetime.utcnow()`** in `budget_tracker.py:18,52` is deprecated on Python 3.12+.
10. **Dead config surface** — `Settings.anthropic_api_key`/`openai_api_key` (`config.py:72-73`) are loaded but never used (litellm reads env vars directly).

---

## 6. Security Review

Checked: secrets hygiene, path handling, deserialization, subprocess use, network, prompt-injection surface, DoS/cost controls.

### Findings

**HIGH — LLM-output-derived filesystem paths (path traversal / arbitrary `.md` write).**
`concept_registry.py:10-11,51-53` — `slugify_concept()` only lowercases and replaces spaces/hyphens; it does not strip `/`, `\`, or `..`. Concept names come from the LLM's structure-detection output, which is derived from **untrusted paper text**. `save_concept()` writes `concepts_dir / f"{slug}.md"`. Same class of issue in `vault.py:12-15`: `chunk_id` is built from `section["id"]`, taken verbatim from LLM output. A paper crafted with prompt-injection text (e.g. a "prerequisite concept" named `..\..\..\Users\<user>\evil`) can make the pipeline write attacker-influenced markdown to an arbitrary path ending in `.md` — pathlib traverses `..`, and joining an absolute component replaces the base path entirely.
*Fix:* allowlist-sanitize before path construction (`re.sub(r"[^a-z0-9_]", "", slug)`; validate `section["id"]` against `^\w{1,20}$`) **and** assert `resolved.is_relative_to(vault_root)` before every write.

**MEDIUM — Unvalidated `arxiv_id` in CLI paths.**
`main.py:46-47`, `arxiv.py:36-43`, `vault.py:12,26` — `arxiv_id` is used raw in checkpoint/vault paths (only an `arxiv:` prefix is stripped). `resume "..\..\..\target"` reads/writes `checkpoint.json` at an arbitrary path. Self-inflicted for a personal CLI, but becomes real the moment this is wrapped in a web service or batch runner.
*Fix:* validate at CLI entry with `re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?|[a-z-]+(\.[A-Z]{2})?/\d{7}", arxiv_id)`.

**MEDIUM — Budget hard-stop not enforced on the primary pipeline.**
`main.py:295-314` and `graph.py:66-171` never call `check_budget()` before the main generation phases — only QC retries (`qc/runner.py:70`) and LaTeX repair (`qc/repair.py:105`) are gated. CLAUDE.md and the roadmap both state the orchestrator halts at 95% of `daily_token_limit`; it doesn't. A batch of papers will sail past the limit as long as first-pass generations succeed.
*Fix:* gate each phase (or `_run_model` itself) on `check_budget()["status"] != "hard_stop"`.

**MEDIUM — Concept-registry poisoning (architectural).**
LLM-generated concept explanations derived from untrusted paper text are persisted cross-paper (`graph.py:56-57`) and re-served verbatim into every future paper's notes. A malicious paper can plant misleading content that contaminates all subsequent outputs. QC validates LaTeX structure only, not content provenance.
*Fix:* keep the source-paper attribution prominent, treat registry entries as untrusted when re-injected into prompts, and consider a review step before registry promotion.

**LOW — Rich-markup and YAML frontmatter injection.**
`main.py:327-328` prints paper title/authors inside rich markup f-strings (a title containing `[red]...` alters console rendering); `vault.py:47-49` writes title/authors into YAML frontmatter unescaped (a title containing `---` or newlines breaks/injects frontmatter fields in Obsidian).
*Fix:* `rich.markup.escape()` for console output; build frontmatter with `yaml.safe_dump`.

**LOW — Unpinned dependencies** (see §5 items 4-5): `>=` floors only with the lockfile ignored means silent upgrades of a large-attack-surface dependency (`litellm`).

### Verified clean
- **Secrets:** `.env` gitignored; no keys in the working tree or anywhere in git history (searched for `sk-ant`, `sk-`, `AIza`, `gsk_`); `.env.example` contains only empty values; usage logs and test vaults ignored.
- **YAML:** `yaml.safe_load` used (`config.py:27`). No `eval`/`exec`/`pickle` anywhere.
- **Subprocess:** `nougat_runner.py:21-26` uses list argv, no `shell=True` — no injection.
- **Network:** `httpx` with default TLS verification, fixed `https://arxiv.org` host, explicit timeout, `raise_for_status()` checked. No SSRF surface.
- **DoS/cost controls in QC:** backoff capped at 5 retries / 30s (+Retry-After); QC retries capped at 3 and budget-gated; per-expression repair budget-checked per call.

---

## 7. Recommended Next Steps

### Now (fixes, ~a day of work)
1. **Sanitize all LLM-derived path components** (HIGH security fix above) — slug allowlist + `is_relative_to(vault_root)` guard in `concept_registry.py` and `vault.py`; validate `arxiv_id` format at CLI entry.
2. **Enforce the budget hard-stop in `_run_model()`** — one gate covers every LLM call, matching the documented behavior.
3. **Fix `models.yaml`**: anthropic `quality_check` → an Anthropic model; `temperature: 0.` typo; refresh model IDs.
4. **Dependency hygiene**: move pytest to dev extras, drop unused `langgraph`/`langchain-anthropic` (or start actually using them), commit `uv.lock`.
5. **Fix README.md** and complete `.env.example`.
6. **Close Feature 1 Task 2.5**: run one real paper end-to-end with a deliberately broken generator output; confirm `latex_repair` entries in `usage_log.jsonl` and a clean `notes_final.md`.

### Next (structural, ~a week)
7. **Kill the dual orchestrator.** Make `main.py:_run_pipeline()` a thin wrapper around a single pipeline implementation (or delete `run_agent()`'s duplicate body and have it delegate). Add checkpointing to whichever survives. This is the single biggest maintainability fix available.
8. **Add the missing test layers**: an end-to-end pipeline test with mocked LLM calls (the checkpointing/resume behavior is currently untested), plus units for `structure_detection`, `vault`, `budget_tracker`.
9. **Add CI** (GitHub Actions: ruff + pytest on push) — the repo already has ruff in dev extras but nothing runs it.
10. **Regenerate `codebase.md`** to cover the QC subsystem (the `/sync-codebase-docs` flow or `/graphify --update` can drive this).

### Later (value-add roadmap — what makes this "the best out there")
11. **Feature 2 — end-user experience for math-heavy readers**: see §8 for the full roadmap. This takes priority over everything below because it fixes the gap between well-formed output and *trustworthy, usable* output.
12. **Feature 3 — semantic QC** (already scoped in the roadmap backlog): `MathematicalCoverageValidator`, `SymbolConsistencyValidator`, `ProofExplanationValidator`, and `"proof"`/`"theorem"` QC profiles. The plug-in registry is ready for it.
13. **QC dashboard/metrics** (backlogged): aggregate pass rates, retry counts, repair success rates from `qc_results` + `usage_log.jsonl` — you already persist all the raw data.
14. **Parallelize independent phases**: section walkthroughs and proof deep-dives are embarrassingly parallel; async fan-out with per-provider rate limiting would cut wall-clock time by 3-5× on paid tiers. This is also the honest justification for finally adopting LangGraph — or removing it (see §8, LangGraph verdict).
15. **Batch mode + watch mode**: `papermentor process --batch ids.txt` and an arXiv-category watcher would turn this from a tool into a pipeline teams actually leave running.

---

## 8. Feature 2 Roadmap — End-User Experience (student / research-intern lens)

> Full implementable spec (files, requirements, acceptance criteria per item): [roadmap/features/feature2.md](roadmap/features/feature2.md)

Feature 1 guarantees the notes are *well-formed*. Feature 2 makes them *trustworthy and usable* for the actual target user: a student or research intern working through a paper heavy with proofs, theorems, and notation. The engineering (checkpointing, QC, repair, provider abstraction) is currently ahead of the product — three design choices quietly break the experience for exactly this user: PDF extraction destroys math before anything sees it, truncation cuts proofs to their first paragraph, and generated explanations carry no provenance a learner can use to know what to trust.

### 2.1 — LaTeX-source ingestion (highest leverage in the entire project)
Most arXiv papers publish their LaTeX source at `arxiv.org/e-print/<id>` (a tarball). Parse the `.tex` instead of the PDF and the pipeline gets, for free: equations **verbatim**, `\begin{theorem}`/`\begin{lemma}` environments, labels, and cross-references. Structure detection becomes near-deterministic for LaTeX papers, and "preserve equations verbatim" (a Feature 1 system-prompt rule) becomes actually achievable instead of aspirational — no QC layer can recover fidelity the input never had.
- *Implementation sketch:* new `tools/latex_source.py` (fetch tarball, resolve main `.tex`, flatten `\input`/`\include`, strip comments); a deterministic structure-detection path over LaTeX environments; keep PDF + PyMuPDF (and Nougat when quality score < threshold) as the fallback for source-less papers. `extraction_method` gains a `"latex_source"` variant.
- *Why first:* every downstream generator improves at once; it also de-risks Feature 3's semantic validators, which need ground-truth equations to compare against.

### 2.2 — Chunked, untruncated proof walkthroughs
Proofs are truncated to 2,000 chars and sections to 3,000 before generation (`generators.py:_truncate_text`), but a real proof is 5–20× that — so the current "deep-dive" explains the opening of a proof while reading as if it were complete. That is worse than useless for a learner. Replace truncation with **chunk-and-stitch**: split long proofs at logical steps, walk through each chunk with the running context, join the outputs. Make aggressive truncation a per-provider setting (Groq free tier) rather than the default behavior.

### 2.3 — `papermentor ask` — interactive Q&A over a processed paper
`papermentor ask 2301.01234 "why does Lemma 3.2 give the bound in Theorem 3.1?"` — answered from state the pipeline already persists (checkpoint, chunks, manifest, concept registry). Students don't study by reading one long document; they study by interrogating the step they're stuck on. The notes become the map; the Q&A becomes the tutor. This is the feature that turns a summarizer into a *mentor* — which is the product's name.
- *Implementation sketch:* new CLI command; load `checkpoint.json` + chunks, select relevant sections/theorems (keyword match first, embeddings later), one `ask` task entry in `models.yaml`, route through `_run_model` so budget/usage tracking applies.

### 2.4 — Notation/symbol table
Heavy-math papers live and die by notation. The equation glossary is close, but what a student needs on page 14 is "what was $\mathcal{F}_t$ again, and where was it defined?" Generate one table per paper: **symbol · meaning · where introduced**. With 2.1 in place, symbols can be harvested from LaTeX source deterministically and only the "meaning" column needs the LLM. Also the natural substrate for Feature 3's `SymbolConsistencyValidator`.

### 2.5 — Prerequisites ordered and linked at point of use
The concept registry is a real cross-paper asset; surface it where the reader actually is: Obsidian wikilinks (`[[gradient_descent]]`) inserted in the section where a concept first appears, plus a suggested reading order in the prerequisites chunk ("before section 4, read these two concept notes"). Longer term, a `papermentor graph` command exposing the concept↔paper graph — a feature no summarizer competitor has.

### 2.6 — Provenance markers (trust and honesty)
QC validates LaTeX syntax, not mathematical correctness — an LLM proof explanation can be fluently wrong, and a student by definition can't tell. Make the output honest rather than pretending to solve verification: quote theorem statements **verbatim** (from LaTeX source, per 2.1); cite the paper's own equation/section numbers at every step of a walkthrough; visually distinguish "quoted from the paper" (blockquote) from "generated explanation" (prose) so the reader knows what to trust and what to double-check.

### LangGraph verdict (decision record)
**Do not adopt LangGraph now; remove `langgraph` + `langchain-anthropic` from dependencies.** The pipeline is a straight line, and the hand-rolled JSON checkpointing already covers persistence/resume. Only three things LangGraph would genuinely buy: parallel fan-out (achievable with `asyncio.gather` + a rate-limit semaphore), human-in-the-loop interrupts (`needs_human_input` is currently set but never handled — a CLI prompt loop suffices), and dependency-ordered proof generation over the theorem DAG — the one truly graph-shaped part of the domain, currently approximated by the linear `running_proof_summary`. Revisit LangGraph if/when that dependency-ordered parallel proof scheduling is built; until then it is dead weight and attack surface.

### Suggested sequencing

| Order | Item | Why this order |
|---|---|---|
| 1 | 2.1 LaTeX-source ingestion | Root fix; everything downstream improves at once |
| 2 | 2.2 Chunked proofs | Core product promise for the target user; needs 2.1's clean input to shine |
| 3 | 2.6 Provenance markers | Cheap once 2.1 provides verbatim source; changes prompts + stitching only |
| 4 | 2.4 Symbol table | Mostly deterministic post-2.1; feeds Feature 3 |
| 5 | 2.3 `ask` command | Highest user value, but benefits from 2.1/2.2 improving the grounded context |
| 6 | 2.5 Wikilinks + reading order | Polish on the registry asset; independent, can be done anytime |

---

*Methodology: knowledge-graph-assisted architecture review (graphify: 213 nodes / 575 edges), plus two independent verification passes — a task-by-task audit of feature1.md against code with file:line evidence and a full test run (41 passed), and a security review covering path handling, secrets, deserialization, subprocess, network, and prompt-injection surfaces. All findings above were verified in the actual code.*
