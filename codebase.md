# PaperMentor Codebase Onboarding Guide

## 1. Project Overview

### What PaperMentor Does

PaperMentor is an **agentic machine learning system** that automatically transforms academic research papers (from arXiv) into comprehensive, reader-friendly study notes. Rather than passively extracting text, it actively analyzes paper structure, identifies key concepts, and generates explanatory content using large language models (LLMs).

### The Problem It Solves

Reading academic papers is cognitively demanding. Papers are dense, assume domain expertise, and often hide key insights behind mathematical notation and formal language. PaperMentor addresses this by:

- **Extracting structure**: Automatically identifying sections, theorems, equations, and logical dependencies
- **Generating explanations**: Creating layperson-friendly walkthroughs of complex sections and proofs
- **Building concept graphs**: Identifying prerequisite knowledge and storing reusable explanations across papers
- **Synthesizing insights**: Producing final consolidated notes that connect theory to broader context

### Intended Users

- **ML researchers** rapidly onboarding on new papers
- **Students** studying theoretical ML or mathematics
- **Domain practitioners** needing quick paper comprehension without deep study time
- **Teams** building institutional knowledge across published research

### Architectural Approach

PaperMentor uses a **multi-phase agentic workflow** orchestrated via:

1. **LLM-based document understanding** (via litellm, supporting multiple providers: Anthropic, Google, OpenAI, Groq)
2. **Structured state management** with JSON-based checkpointing for recovery
3. **Tool-oriented design** with interchangeable generators and detectors
4. **Budget-aware execution** with token tracking and rate-limit backoff

The system decomposes paper understanding into discrete, callable phases (detect structure → generate prerequisites → walkthrough sections → synthesize). Each phase is independently testable and resumable.

---

## 2. High-Level Architecture

### Major Subsystems

```mermaid
graph TB
    subgraph Input ["Input & Metadata"]
        ArxivAPI["arXiv API<br/>(fetch paper metadata)"]
        PDFDownload["PDF Download<br/>(via httpx)"]
    end
    
    subgraph Extraction ["Text Extraction"]
        PyMuPDF["PyMuPDF<br/>(extract + strip refs)"]
        Nougat["Nougat Runner<br/>(optional OCR)"]
        QualityScore["Quality Scorer<br/>(detect corruption)"]
    end
    
    subgraph Analysis ["Document Analysis"]
        StructureDetect["Structure Detection<br/>(LLM + heuristic)"]
        ConceptRegistry["Concept Registry<br/>(lookup, save)"]
    end
    
    subgraph Generation ["Content Generation"]
        GenOverview["Generate Overview"]
        GenPrereqs["Generate Prerequisites"]
        GenSectionWalk["Generate Section Walkthrough"]
        GenProof["Generate Proof Deep-Dive"]
        GenEqGlossary["Generate Equation Glossary"]
        GenSynthesis["Generate Synthesis"]
    end
    
    subgraph Storage ["Persistence Layer"]
        VaultFS["Vault Filesystem<br/>(papers/, concepts/)"]
        Checkpoint["Checkpoint System<br/>(JSON state)"]
    end
    
    subgraph Orchestration ["Orchestration & CLI"]
        RunAgent["run_agent<br/>(pragmatic orchestrator)"]
        CLI["Typer CLI<br/>(process/resume/retry)"]
        BudgetTracker["Budget Tracker<br/>(token accounting)"]
    end
    
    Input --> Extraction
    Extraction --> Analysis
    Analysis --> Generation
    Generation --> Storage
    Storage --> Orchestration
    Orchestration -->|state| Storage
    Generation -->|call via backoff| LLMProvider["LLM Provider<br/>(litellm)"]
    Analysis -->|call via backoff| LLMProvider
    LLMProvider -->|rate-limit retry| Generation
```

### Data Flow

1. **User invokes**: `papermentor process <arxiv_id>`
2. **Fetch metadata**: Query arXiv API for title, abstract, authors
3. **Download PDF**: Stream PDF from arXiv into vault
4. **Extract text**: PyMuPDF parses pages, strips references, quality-scores output
5. **Detect structure**: LLM analyzes raw text (with heuristic fallback) to extract:
   - Paper sections (Introduction, Related Work, Methods, etc.)
   - Theorems and proofs
   - Equations
   - Prerequisites concepts mentioned but not defined
6. **Generate content**:
   - For each unknown concept: generate definition + context (saves to concept registry)
   - For each section: generate walkthrough (saves as chunk)
   - For each theorem: generate proof deep-dive (saves as chunk)
   - Generate overview, synthesis, equation glossary (saves as chunks)
7. **Quality check**: LLM validates synthesis quality
8. **Save final notes**: Stitch all chunks into single markdown with YAML frontmatter
9. **Checkpoint**: After each phase, save state to JSON for recovery

### Key Execution Paths

**Main Pipeline** (file: [papermentor/main.py](papermentor/main.py)):
```
process_paper(arxiv_id)
  → _build_initial_state(arxiv_id)
  → _prepare_paper(state)        # download + extract
  → run_agent(state)              # orchestrate generators
  → _save_state(state)            # checkpoint final
  → _render_summary()
```

**Resume/Retry** (file: [papermentor/main.py](papermentor/main.py)):
```
resume_paper(arxiv_id)
  → _load_state(arxiv_id)         # restore checkpoint
  → run_agent(state)              # continue from last phase
  → _save_state(state)

retry_chunk(arxiv_id, chunk_id)
  → _load_state(arxiv_id)
  → Call specific generator (e.g., generate_overview)
  → save_chunk(arxiv_id, chunk_id, output)
```

### Important External Dependencies

| System | Purpose | Why Used |
|--------|---------|----------|
| **litellm** | LLM abstraction layer | Supports Anthropic, Google, OpenAI, Groq with unified API |
| **arxiv** | arXiv API client (v4.0.0) | Fetch paper metadata and validate IDs |
| **pymupdf (fitz)** | PDF text extraction | Fast, accurate text extraction with page iteration |
| **nougat** | OCR for scanned PDFs (optional) | Fallback for PDFs with poor digital text |
| **langchain-core** | Tool/agent primitives | Structured tool definitions for future LangGraph integration |
| **langgraph** | Graph-based orchestration (reserved) | Planned upgrade from current pragmatic orchestrator |
| **typer** | CLI framework | Type-safe, auto-documented command definitions |
| **httpx** | HTTP client | Download PDFs from arXiv with streaming |
| **pyyaml** | Config parsing | Load provider-specific model configs from models.yaml |

---

## 3. Repository Structure

```
paper_mentor/
├── papermentor/                    # Main package
│   ├── __init__.py                 # Package init
│   ├── main.py                     # CLI entry point + orchestration
│   ├── config.py                   # Settings loading + model resolution
│   ├── agent/                      # Agentic orchestration
│   │   ├── __init__.py
│   │   ├── state.py                # AgentState TypedDict definition
│   │   ├── graph.py                # run_agent() orchestrator + build_graph() placeholder
│   │   └── prompts/                # LLM prompt templates
│   │       ├── system.py           # System prompt
│   │       ├── structure_detection.py
│   │       ├── section1_overview.py
│   │       ├── section2_prereqs.py
│   │       ├── section3_walkthrough.py
│   │       ├── section4_proof.py
│   │       ├── section5_glossary.py
│   │       └── section6_7_synthesis.py
│   └── tools/                      # Tool implementations
│       ├── __init__.py             # Re-exports all tools + ALL_TOOLS list
│       ├── arxiv.py                # fetch_arxiv_metadata, download_pdf
│       ├── pdf_parser.py           # extract_text_pymupdf, score_extraction_quality
│       ├── structure_detection.py  # detect_structure (LLM + heuristic)
│       ├── generators.py           # All content generators (overview, prereqs, walkthrough, proof, glossary, synthesis, quality check)
│       ├── concept_registry.py     # lookup_concept, save_concept, list_concepts
│       ├── vault.py                # save_chunk, save_final_notes
│       ├── budget_tracker.py       # check_budget, record_token_usage
│       ├── nougat_runner.py        # extract_text_nougat (optional OCR)
│       └── llm_utils.py            # call_llm_with_backoff (exponential backoff retry)
├── tests/                          # Unit tests
│   ├── test_graph.py               # run_agent orchestration test
│   ├── test_pdf_parser.py          # PDF extraction test
│   ├── test_concept_registry.py    # Concept registry test
│   └── __init__.py
├── models.yaml                     # Provider-specific LLM configs + token budgets
├── .env.example                    # Template environment variables
├── pyproject.toml                  # Project metadata + dependencies
├── README.md                       # User-facing quickstart
└── codebase.md                     # This file
```

### Directory Purposes

#### `papermentor/`
The main package containing all application logic. Organized by responsibility (agent orchestration, tools, config).

#### `papermentor/agent/`
Houses orchestration logic and LLM prompt engineering. 
- **state.py**: Defines `AgentState` TypedDict that persists across phases (checkpoint structure)
- **graph.py**: Contains `run_agent()` which sequences tool calls; `build_graph()` is a placeholder for future LangGraph integration
- **prompts/**: Modular prompt builders used by generators to construct user messages for LLMs

#### `papermentor/tools/`
All tool implementations. Each tool is exported both as:
- Raw function: `generate_overview(abstract, intro, arxiv_id) -> str`
- StructuredTool wrapper: `generate_overview_tool` (for LangGraph compatibility)

Files organized by concern:
- **arxiv.py**: Input fetching (metadata, PDF download)
- **pdf_parser.py**: Text extraction and quality scoring
- **structure_detection.py**: Document structure analysis
- **generators.py**: LLM-based content generation for each section type
- **concept_registry.py**: Persistent concept knowledge base
- **vault.py**: Output persistence (chunks + final notes)
- **budget_tracker.py**: Token accounting and daily limits
- **llm_utils.py**: Shared retry logic (exponential backoff on rate limits)

#### `models.yaml`
Central configuration for all LLM models. Supports provider-based switching via `LLM_PROVIDER` env var.

Example structure:
```yaml
default_provider: anthropic
providers:
  anthropic:
    structure_detection:
      litellm_id: anthropic/claude-sonnet-4-5
      max_tokens: 4096
      temperature: 0
  google:
    structure_detection:
      litellm_id: gemini/gemini-2.5-flash
      max_tokens: 4096
      temperature: 0
```

---

## 4. Component Deep Dive

### Core State Management: `AgentState` ([papermentor/agent/state.py](papermentor/agent/state.py))

All processing phases update a single TypedDict containing:

```python
class AgentState(TypedDict):
    messages: list                              # LLM message history
    arxiv_id: str                               # Paper identifier
    paper_title: str                            # From metadata
    paper_abstract: str                         # From metadata
    authors: list[str]                          # List of author names
    pdf_path: Optional[str]                     # Local PDF location
    raw_text: Optional[str]                     # Extracted text content
    extraction_method: Optional[Literal["pymupdf", "nougat"]]
    extraction_quality_score: float             # 0.0 to 1.0 (heuristic)
    paper_manifest: Optional[dict]              # Detected structure output
    sections: list[PaperSection]                # Detected sections
    theorems: list[TheoremChunk]                # Detected theorems
    equations: list[dict]                       # Detected equations
    detected_prereq_concepts: list[str]         # Required concepts
    unknown_prereq_concepts: list[str]          # Concepts needing explanation
    running_proof_summary: str                  # Accumulated theorem proofs
    completed_outputs: dict[str, str]           # Keyed chunks: "overview", "prerequisites", "section_1", "theorem_1", etc.
    tokens_used_session: int                    # Running total
    budget_status: Literal["ok", "warning", "hard_stop"]
    current_phase: str                          # For resumption tracking
    needs_human_input: bool                     # Flag for manual intervention
    human_input_reason: Optional[str]           # Why human input needed
    human_input_response: Optional[str]         # User-provided response
    final_notes_path: Optional[str]             # Output file location
```

**Persistence**: AgentState is serialized to JSON at `<vault>/papers/<arxiv_id>/checkpoint.json` after each phase, enabling full recovery on crash or manual retry.

### Configuration & Model Resolution: `config.py` ([papermentor/config.py](papermentor/config.py))

Responsibilities:
- Load `models.yaml` and parse provider configurations
- Resolve which LLM models to use based on `LLM_PROVIDER` env var (or fallback to `default_provider`)
- Provide `get_model_config(task_name)` lookup function

Key function: `_resolve_models(data: dict[str, Any]) -> dict[str, Any]`

When called, it:
1. Checks for `providers` key in models.yaml
2. Reads `LLM_PROVIDER` env var (if set, use that provider; else use `default_provider`)
3. Returns the provider's model config dict

Example usage in generators:
```python
cfg = get_model_config("overview")  # Returns {"litellm_id": "anthropic/claude-haiku-3-5", "max_tokens": 3000, "temperature": 0.3}
```

### Orchestration Engine: `run_agent()` ([papermentor/agent/graph.py](papermentor/agent/graph.py))

The orchestrator is a **pragmatic, resumable pipeline** that:

1. Detects document structure (calls `detect_structure()`)
2. Generates overview (calls `generate_overview()` for abstract + introduction)
3. Generates prerequisites (calls `generate_prerequisites()` for unknown concepts)
4. Generates section walkthroughs (loops over detected sections)
5. Generates proof deep-dives (loops over detected theorems)
6. Generates equation glossary (consolidates extracted equations)
7. Generates final synthesis (calls `generate_synthesis()` with all chunks)
8. Quality checks synthesis (calls `check_synthesis_quality()`)
9. Saves final notes (calls `save_final_notes()`)

Key property: **Resumable**. Each step saves state to checkpoint. If interrupted, `resume_paper(arxiv_id)` loads the last checkpoint and continues from where it left off.

### Text Extraction & Quality Scoring

#### PyMuPDF Extraction ([papermentor/tools/pdf_parser.py](papermentor/tools/pdf_parser.py))

```python
extract_text_pymupdf(pdf_path: str) -> dict:
    """Extract text from PDF and strip references section."""
    # 1. Open PDF with fitz (PyMuPDF)
    # 2. Iterate pages, extract text
    # 3. Strip everything after "References" / "Bibliography"
    # 4. Return { "text": str, "page_count": int, "char_count": int }
```

**Why strip references?** References typically have minimal ML content and inflates token usage. Removing them improves signal-to-noise for LLM processing.

#### Quality Scoring

```python
score_extraction_quality(text: str) -> float:
    """Score 0.0-1.0 based on corruption detection and math signal presence."""
    # Penalize for common corruption artifacts (Unicode replacement chars, mojibake)
    # Reward for presence of mathematical notation (LaTeX, math symbols)
    # Reward for academic keywords (Theorem, Lemma, Proof, Proposition)
    # Return clamped score: max(0.0, min(1.0, score))
```

Returns 0.0–1.0 score. Low scores (< 0.5) may trigger fallback to Nougat OCR (if enabled).

### Document Structure Detection ([papermentor/tools/structure_detection.py](papermentor/tools/structure_detection.py))

Detects:
- **Sections**: "Introduction", "Related Work", "Methods", etc.
- **Theorems**: "Theorem 3.1", "Lemma 2", "Proposition X", etc.
- **Equations**: Inline ($...$) and display ($$...$$) math
- **Prerequisites**: Undefined concepts referenced in text

#### Two-Path Approach

**Path 1: LLM-based** (Primary)
```
→ Prompt LLM with full raw text
→ Ask it to parse JSON describing sections, theorems, equations
→ Exception handling + fallback to heuristic on failure
```

**Path 2: Heuristic Fallback** (Robustness)
```
→ Regex-based section detection (look for "Section 1", "1.", "# Heading" patterns)
→ Regex-based theorem detection (look for "Theorem \d", "Lemma", "Proposition")
→ Regex-based equation detection (look for $...$ and $$...$$ delimiters)
→ Simple text chunking if no sections found
```

Both paths return identical structure:
```json
{
  "introduction_text": "...",
  "sections": [
    {"id": "1", "title": "Related Work", "raw_text": "...", "status": "pending", "output": null},
    ...
  ],
  "theorems": [
    {"id": "1", "label": "Theorem 3.1", "raw_text": "...", "dependencies": [], "status": "pending", "output": null},
    ...
  ],
  "equations": [
    {"id": "1", "latex": "...", "description": ""}
  ],
  "unknown_prereq_concepts": ["gradient descent", "neural network", ...]
}
```

### Content Generators ([papermentor/tools/generators.py](papermentor/tools/generators.py))

All generators follow the same pattern:

```python
def generate_X(inputs..., arxiv_id: str) -> str:
    # 1. Truncate large inputs (e.g., paper_context to 2000 chars)
    # 2. Build prompt using build_X_prompt() from prompts/ module
    # 3. Call _run_model(task_name, prompt, arxiv_id)
    # 4. Record token usage via record_token_usage()
    # 5. Return LLM response string
```

Generators include:
- `generate_overview()`: Explain the paper's core contribution in simple terms
- `generate_prerequisites()`: Define unknown concepts for each concept
- `generate_section_walkthrough()`: Explain a section line-by-line
- `generate_proof_deepdive()`: Explain the proof of a theorem with dependencies
- `generate_equation_glossary()`: Explain key equations
- `generate_synthesis()`: Create a unified narrative connecting all pieces
- `check_synthesis_quality()`: LLM validates the synthesis quality

#### Text Truncation Strategy

To avoid token limit errors on free-tier providers (especially Groq with 6000 TPM limit):

```python
def _truncate_text(text: str, max_chars: int = 3000) -> str:
    """Rough heuristic: 1 character ≈ 0.25 tokens (varies by text)."""
    if len(text) <= max_chars:
        return text
    truncated = text[:max_chars].rsplit(" ", 1)[0]  # Cut at word boundary
    return truncated + " [... truncated ...]"
```

Each generator truncates appropriately:
- `generate_prerequisites()`: Truncate paper_context to 2000 chars
- `generate_section_walkthrough()`: Truncate section_text to 3000 chars
- `generate_proof_deepdive()`: Truncate theorem_text to 2000 chars

#### Model Invocation via Backoff Retry ([papermentor/tools/llm_utils.py](papermentor/tools/llm_utils.py))

All LLM calls use `call_llm_with_backoff()`:

```python
def call_llm_with_backoff(
    fn: Callable,
    *args,
    max_retries: int = 5,
    initial_delay: float = 1.0,
    **kwargs
) -> Any:
    """Call LLM with exponential backoff on rate limit errors."""
    attempt = 0
    while True:
        try:
            return fn(*args, **kwargs)
        except RateLimitError as exc:
            # Exponential backoff: 1s, 2s, 4s, 8s, 16s, + random jitter
            # Max 5 retries
        except Exception as exc:
            # If exception message contains "rate limit", "tpm", "quota", etc.
            # → Treat as rate limit and retry with backoff
            # Otherwise → Raise immediately
```

**Why?** Free-tier providers (Groq, Google, OpenAI) enforce strict token-per-minute (TPM) limits. Aggressive retries with exponential backoff prevent total failure and allow work to complete during low-traffic periods.

### Concept Registry ([papermentor/tools/concept_registry.py](papermentor/tools/concept_registry.py))

Persistent, cross-paper concept knowledge base.

```python
lookup_concept(concept_name: str) -> Optional[str]:
    """Return saved markdown for a concept, or None if unknown."""
    # Slugify name ("Neural Networks" → "neural_networks")
    # Check index at <vault>/concepts/index.json
    # If found, read from <vault>/concepts/{slug}.md

save_concept(concept_name: str, markdown: str, source_paper_id: str) -> str:
    """Save concept and update index."""
    # Slugify name
    # Write markdown to <vault>/concepts/{slug}.md (with source comment)
    # Update index.json
    # Return slug

list_concepts() -> list[str]:
    """Return all known concept slugs."""
```

**Design rationale**: Concepts are reusable across papers. If "gradient descent" is explained in paper A and referenced in paper B, we look it up first. If found, we cite the existing explanation. If not, we generate a new one and save it.

### Vault Persistence ([papermentor/tools/vault.py](papermentor/tools/vault.py))

#### Chunk-Based Storage

During processing, individual pieces are saved as markdown chunks:

```
<vault>/papers/<arxiv_id>/chunks/
  ├── overview.md                    # Single overview chunk
  ├── prerequisites.md               # Single prerequisites chunk
  ├── section_1.md
  ├── section_2.md
  ├── theorem_1.md
  ├── theorem_2.md
  ├── eq_glossary.md
  └── synthesis.md
```

#### Final Notes Stitching

```python
save_final_notes(arxiv_id: str, title: str, authors: list, chunks: dict) -> str:
    """Stitch chunks into final markdown with YAML frontmatter."""
    # 1. Order chunks: overview → prerequisites → sections → theorems → eq_glossary → synthesis
    # 2. Prepend YAML frontmatter (title, authors, arxiv_id, date, tags)
    # 3. Join all chunks with newlines
    # 4. Write to <vault>/papers/<arxiv_id>/notes_final.md
    # 5. Return path
```

Output file: `<vault>/papers/<arxiv_id>/notes_final.md` (ready for reading or further processing)

### Budget Tracking ([papermentor/tools/budget_tracker.py](papermentor/tools/budget_tracker.py))

#### Recording Usage

```python
record_token_usage(task: str, model: str, input_tokens: int, output_tokens: int, arxiv_id: str) -> None:
    """Append JSON record to <vault>/.checkpoints/usage_log.jsonl"""
    # Timestamp (UTC), task name, model, token counts, arxiv_id
    # JSONL format for easy parsing/aggregation
```

#### Checking Budget

```python
check_budget() -> dict:
    """Return daily token usage status."""
    # Parse models.yaml budget section (daily_token_limit, soft_warning_threshold, hard_stop_threshold)
    # Sum tokens used today from usage_log.jsonl
    # Return {
    #   "tokens_used_today": int,
    #   "tokens_remaining": int,
    #   "status": "ok" | "warning" | "hard_stop",
    #   "percent_used": float
    # }
```

**Default thresholds** (from models.yaml):
- `soft_warning_threshold`: 0.75 (75% of daily limit)
- `hard_stop_threshold`: 0.95 (95% of daily limit)

When `hard_stop` is hit, the orchestrator halts new LLM calls to avoid overage charges.

---

## 5. Application Lifecycle

### Initialization

When a user runs `papermentor process <arxiv_id>`:

```
1. CLI parses arguments via typer.Typer
2. main.py:process_paper(arxiv_id) is called
3. Dotenv loads VAULT_PATH, LLM_PROVIDER, API keys from .env
4. config.py loads models.yaml and resolves provider-specific models
5. _build_initial_state(arxiv_id) creates a fresh AgentState
   → Fetches arXiv metadata (title, abstract, authors) via fetch_arxiv_metadata()
6. _prepare_paper(state) downloads and extracts text
   → download_pdf(arxiv_id, vault_path)
   → extract_text_pymupdf(pdf_path)
   → score_extraction_quality(text)
   → Update state with pdf_path, raw_text, extraction_method, extraction_quality_score
7. _save_state(state) checkpoints state to JSON
8. run_agent(state) begins main orchestration pipeline (see Orchestration)
```

### Configuration Loading

1. **Environment Variables** (.env):
   ```
   VAULT_PATH=/path/to/vault
   ANTHROPIC_API_KEY=sk-ant-...
   OPENAI_API_KEY=sk-...
   LLM_PROVIDER=anthropic|google|openai|groq  # Optional; defaults to "anthropic"
   NOUGAT_ENABLED=true|false
   ```

2. **models.yaml** (provider + task-specific settings):
   ```yaml
   default_provider: anthropic
   providers:
     anthropic:
       overview: { litellm_id: ..., max_tokens: ..., temperature: ... }
       ...
     google:
       overview: { litellm_id: ..., max_tokens: ..., temperature: ... }
       ...
   budget:
     daily_token_limit: 1000000
     soft_warning_threshold: 0.75
     hard_stop_threshold: 0.95
   ```

3. **Settings object** (config.Settings):
   - Resolved on module import
   - Immutable during runtime
   - Accessible via `from papermentor.config import settings`

### Main Processing Pipeline

```
run_agent(state) executes in this order:

1. DETECT STRUCTURE
   ├─ detect_structure(state["raw_text"], state["arxiv_id"])
   ├─ Returns: paper_manifest with sections, theorems, equations
   └─ Saves manifest to state

2. GENERATE OVERVIEW
   ├─ generate_overview(state["paper_abstract"], intro_text, arxiv_id)
   ├─ Saves to state["completed_outputs"]["overview"]
   └─ Calls save_chunk()

3. GENERATE PREREQUISITES
   ├─ For each unknown concept:
   │  ├─ lookup_concept() → if exists, use cached version
   │  ├─ else: generate_prerequisites(concepts, paper_context, arxiv_id)
   │  └─ save_concept() → persist for future papers
   └─ Saves to state["completed_outputs"]["prerequisites"]

4. GENERATE SECTION WALKTHROUGHS
   ├─ For each detected section:
   │  ├─ generate_section_walkthrough(title, text, arxiv_id)
   │  ├─ Saves to state["completed_outputs"][f"section_{id}"]
   │  └─ Calls save_chunk()
   └─ Running text for next phases appended to state

5. GENERATE PROOF DEEP-DIVES
   ├─ For each detected theorem:
   │  ├─ generate_proof_deepdive(label, text, running_proof_summary, dependencies, arxiv_id)
   │  ├─ Saves to state["completed_outputs"][f"theorem_{id}"]
   │  └─ Updates running_proof_summary
   └─ Calls save_chunk()

6. GENERATE EQUATION GLOSSARY
   ├─ generate_equation_glossary(equations, running_proof_summary, arxiv_id)
   ├─ Saves to state["completed_outputs"]["eq_glossary"]
   └─ Calls save_chunk()

7. GENERATE SYNTHESIS
   ├─ generate_synthesis(abstract, completed_chunks_text, arxiv_id)
   ├─ Saves to state["completed_outputs"]["synthesis"]
   └─ Calls save_chunk()

8. QUALITY CHECK
   ├─ check_synthesis_quality(state["completed_outputs"]["synthesis"], arxiv_id)
   ├─ If quality < threshold:
   │  ├─ Set needs_human_input = True
   │  └─ Set human_input_reason = "Synthesis quality too low"
   └─ Calls save_chunk()

9. SAVE FINAL NOTES
   ├─ save_final_notes(arxiv_id, title, authors, state["completed_outputs"])
   ├─ Returns final_notes_path
   └─ Set state["final_notes_path"] = final_notes_path

10. CHECKPOINT & RENDER
    ├─ _save_state(state)
    ├─ _render_summary(state)
    └─ Return state
```

Each phase:
- Calls `_update_phase(state, phase_name)` to track progress
- Saves state checkpoint for recovery
- Handles exceptions with logging

### Resumption & Retry Workflows

#### Resume (`papermentor resume <arxiv_id>`)
```
1. _load_state(arxiv_id) → Load checkpoint.json
2. Check current_phase in state
3. If phase incomplete, re-run it
4. Continue to next phase
5. Goto step "Main Processing Pipeline" at next pending phase
```

#### Retry Single Chunk (`papermentor retry <arxiv_id> <chunk_id>`)
```
1. _load_state(arxiv_id)
2. Parse chunk_id (e.g., "overview", "theorem_1", "section_2")
3. Call appropriate generator function
4. _save_chunk(state, chunk_id, markdown) → Update state + save chunk
5. Optionally, regenerate synthesis to include updated chunk
```

---

## 6. Data Model

### Core Entities

#### Paper
```
ArxivID (primary key)
├─ title: str
├─ abstract: str
├─ authors: List[str]
├─ pdf_url: str
├─ published: datetime
├─ categories: List[str]
└─ local_state:
    ├─ pdf_path: str (vault)
    ├─ raw_text: str
    └─ extraction_quality_score: float
```

#### PaperSection
```
id: str (e.g., "1", "2", ...)
├─ title: str
├─ raw_text: str (from PDF)
├─ status: "pending" | "done" | "failed"
└─ output: str (generated markdown explanation)
```

#### TheoremChunk
```
id: str (e.g., "3.1", "5", ...)
├─ label: str (e.g., "Theorem 3.1")
├─ type: str (e.g., "theorem", "lemma", "proposition")
├─ raw_text: str (from PDF)
├─ dependencies: List[str] (other theorem IDs this one depends on)
├─ complexity: str (heuristic: "simple", "moderate", "complex")
├─ status: "pending" | "in_progress" | "done" | "failed"
└─ output: str (generated proof explanation)
```

#### Concept
```
slug: str (primary key, e.g., "gradient_descent")
├─ name: str (display name)
├─ markdown: str (definition + context)
├─ source_paper_id: str (arxiv_id where first defined)
└─ usage_count: int (how many papers reference it)
```

#### Equation
```
id: str (e.g., "1", "2", ...)
├─ latex: str (LaTeX code)
├─ description: str (plain English explanation)
└─ first_appeared_in: str (section or theorem ID)
```

### Relationships

```mermaid
graph TB
    Paper["Paper<br/>(arxiv_id)"]
    Section["Section<br/>(id)"]
    Theorem["Theorem<br/>(id)"]
    Concept["Concept<br/>(slug)"]
    Equation["Equation<br/>(id)"]
    
    Paper -->|has many| Section
    Paper -->|has many| Theorem
    Paper -->|has many| Equation
    Paper -->|references| Concept
    Theorem -->|depends on| Theorem
    Concept -->|defined in| Paper
```

### Business Rules

1. **Prerequisite Concepts**: Concepts mentioned in a paper but not formally defined are marked as "unknown_prereq_concepts" and assigned to prerequisites generation phase.

2. **Theorem Dependencies**: Theorems can depend on other theorems. Deep-dives for dependent theorems incorporate outputs of dependency theorems.

3. **Concept Reuse**: Before generating a concept explanation, `lookup_concept()` is called. If the concept exists, it's reused. This creates a cross-paper knowledge graph.

4. **Budget Hard Stop**: When daily token usage hits `hard_stop_threshold`, no new LLM calls are initiated. Existing work is saved but subsequent papers are not processed.

5. **Resumability**: After each phase, state is checkpointed. If a phase fails, subsequent `resume` commands restart from the last successful checkpoint.

---

## 7. Key Workflows

### Workflow 1: Process a New Paper End-to-End

**Trigger**: User runs `papermentor process 2301.01234`

**Steps**:
1. Fetch metadata from arXiv (title, abstract, authors)
2. Download PDF to `<vault>/papers/2301.01234/paper.pdf`
3. Extract text with PyMuPDF, strip references, score quality
4. Save checkpoint (downloaded phase)
5. Detect document structure (sections, theorems, equations, unknown concepts)
6. Save checkpoint (structure detected phase)
7. For each unknown concept:
   - Lookup concept in registry
   - If not found, generate definition and save to registry
8. Generate overview (explain paper's core contribution)
9. Generate walkthroughs for each detected section
10. Generate proofs for each detected theorem (with dependencies)
11. Generate equation glossary
12. Generate synthesis (unified narrative)
13. Quality-check synthesis; flag if poor quality
14. Stitch all chunks into final markdown with YAML frontmatter
15. Save to `<vault>/papers/2301.01234/notes_final.md`
16. Display summary to user

**Components involved**: arxiv.py, pdf_parser.py, structure_detection.py, generators.py, concept_registry.py, vault.py, budget_tracker.py, llm_utils.py

**Sequence Diagram**:
```mermaid
sequenceDiagram
    participant User
    participant CLI as main.py
    participant Orchestrator as run_agent
    participant ArxivTool as arxiv.py
    participant Extractors as pdf_parser.py
    participant StructureDetection
    participant Generators
    participant Registry as concept_registry.py
    participant Vault as vault.py
    participant LLM as LLM Provider

    User ->> CLI: process 2301.01234
    CLI ->> CLI: Build initial state
    CLI ->> ArxivTool: fetch_arxiv_metadata
    ArxivTool ->> LLM: Query arXiv API
    LLM -->> ArxivTool: Metadata
    ArxivTool ->> CLI: {title, abstract, authors}
    CLI ->> CLI: Download PDF
    CLI ->> Extractors: extract_text_pymupdf
    Extractors -->> CLI: {text, page_count, quality_score}
    CLI ->> CLI: Checkpoint: "downloaded"
    CLI ->> Orchestrator: run_agent(state)
    Orchestrator ->> StructureDetection: detect_structure
    StructureDetection ->> LLM: Prompt: analyze structure
    LLM -->> StructureDetection: JSON: sections, theorems, equations
    StructureDetection ->> Orchestrator: manifest
    Orchestrator ->> Generators: generate_overview
    Generators ->> LLM: Prompt: explain paper
    LLM -->> Generators: Markdown
    Generators ->> Vault: save_chunk("overview", ...)
    Orchestrator ->> Registry: lookup_concept
    Registry -->> Orchestrator: Not found
    Orchestrator ->> Generators: generate_prerequisites
    Generators ->> LLM: Prompt: define concept
    LLM -->> Generators: Markdown
    Generators ->> Registry: save_concept
    Orchestrator ->> Generators: generate_section_walkthrough (for each section)
    Generators ->> LLM: Prompt: explain section
    LLM -->> Generators: Markdown
    Generators ->> Vault: save_chunk
    Orchestrator ->> Generators: generate_proof_deepdive (for each theorem)
    Generators ->> LLM: Prompt: explain proof
    LLM -->> Generators: Markdown
    Generators ->> Vault: save_chunk
    Orchestrator ->> Generators: generate_synthesis
    Generators ->> LLM: Prompt: synthesize
    LLM -->> Generators: Markdown
    Generators ->> Vault: save_chunk
    Orchestrator ->> Generators: check_synthesis_quality
    Generators ->> LLM: Prompt: validate quality
    LLM -->> Generators: Score
    Orchestrator ->> Vault: save_final_notes
    Vault ->> Vault: Stitch chunks + frontmatter
    Vault -->> Orchestrator: /path/to/notes_final.md
    CLI ->> CLI: Render summary
    CLI -->> User: "Completed! Notes saved to ..."
```

### Workflow 2: Resume Processing on Failure

**Trigger**: User runs `papermentor resume 2301.01234` (after a crash or manual stop)

**Steps**:
1. Load checkpoint from `<vault>/papers/2301.01234/checkpoint.json`
2. Extract `current_phase` (e.g., "section_walkthroughs_in_progress")
3. Resume from that phase:
   - If "section_walkthroughs_in_progress", restart section generation from last checkpoint
   - If phase successfully completed, move to next phase
4. Continue until all phases done
5. Save final state

**Key**: State is idempotent. Re-running a phase that was already completed overwrites its output, so the same phase can be run multiple times safely.

### Workflow 3: Retry Individual Chunk

**Trigger**: User runs `papermentor retry 2301.01234 section_1`

**Steps**:
1. Load checkpoint from `<vault>/papers/2301.01234/checkpoint.json`
2. Parse chunk_id (e.g., "section_1")
3. Extract the relevant section from `state["sections"]`
4. Call appropriate generator: `generate_section_walkthrough(section_title, section_text, arxiv_id)`
5. Update `state["completed_outputs"]["section_1"]` with new output
6. Call `_save_chunk()` to persist new chunk
7. Regenerate synthesis (to incorporate updated section)
8. Save final state

---

## 8. Development Guide

### Running the Project Locally

#### 1. Setup Environment

```bash
# Clone/navigate to project
cd paper_mentor

# Create virtual environment (Python 3.11+)
python -m venv .venv
.\.venv\Scripts\activate

# Install dependencies
pip install -U pip
pip install -e .
```

#### 2. Configure Environment Variables

Create `.env` file (copy from `.env.example`):

```
VAULT_PATH=./vault_test
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
LLM_PROVIDER=anthropic
NOUGAT_ENABLED=false
```

#### 3. Run CLI

```bash
# Process a paper
python -m papermentor.main process 2301.01234

# Resume processing
python -m papermentor.main resume 2301.01234

# Retry a specific chunk
python -m papermentor.main retry 2301.01234 overview

# Check token usage stats
python -m papermentor.main stats

# List/show concepts
python -m papermentor.main concepts list
python -m papermentor.main concepts show gradient_descent
```

### Build Process

No explicit build step. PaperMentor is a pure Python package with no compilation.

Dependencies are pinned in `pyproject.toml` and locked in `uv.lock` (if using `uv` package manager).

### Testing Strategy

#### Unit Tests

Located in `tests/`:
- `test_graph.py`: Tests `run_agent()` orchestration with mock state
- `test_pdf_parser.py`: Tests PDF extraction quality scorer
- `test_concept_registry.py`: Tests concept lookup/save/list

Run tests:
```bash
pytest                           # Run all
pytest tests/test_graph.py       # Specific file
pytest tests/test_graph.py::test_run_agent  # Specific test
pytest -v                        # Verbose output
```

#### Integration Tests (Planned)

- End-to-end paper processing with a small test PDF
- Resume/retry workflows with checkpoint simulation
- Token budget enforcement

#### Testing Best Practices

1. **Mock External APIs**: Mock `arxiv.Client()`, `litellm.completion()` to avoid real API calls
2. **Use Fixtures**: Create reusable test fixtures for AgentState, mock responses
3. **Deterministic**: Use fixed arxiv_id, mock LLM outputs for reproducibility
4. **Isolate Vault**: Use temp directory for vault during tests (don't pollute real vault)

### Common Development Tasks

#### Add a New Generator Function

1. **Create prompt builder** in `papermentor/agent/prompts/section_X_Y.py`:
   ```python
   def build_my_section_prompt(param1: str, param2: str) -> str:
       return f"""
       System context here...
       
       Param1: {param1}
       Param2: {param2}
       """
   ```

2. **Add generator to** `papermentor/tools/generators.py`:
   ```python
   def generate_my_section(param1: str, param2: str, arxiv_id: str) -> str:
       prompt = build_my_section_prompt(param1, param2)
       return _run_model("my_section_task", prompt, arxiv_id)
   
   generate_my_section_tool = tool()(generate_my_section)
   ```

3. **Export from** `papermentor/tools/__init__.py`:
   ```python
   from .generators import generate_my_section, generate_my_section_tool
   
   __all__ = [
       ...,
       "generate_my_section",
       ...
   ]
   ```

4. **Add model config to** `models.yaml`:
   ```yaml
   providers:
     anthropic:
       my_section_task:
         litellm_id: anthropic/claude-haiku-3-5
         max_tokens: 2000
         temperature: 0.2
   ```

5. **Integrate into** `papermentor/agent/graph.py` (in `run_agent()`):
   ```python
   result = generate_my_section(param1, param2, state["arxiv_id"])
   state["completed_outputs"]["my_section"] = result
   save_chunk(state["arxiv_id"], "my_section", result)
   ```

6. **Add unit test** in `tests/test_my_section.py`:
   ```python
   from papermentor.tools.generators import generate_my_section
   from unittest.mock import patch
   
   @patch("papermentor.tools.generators._run_model")
   def test_generate_my_section(mock_run_model):
       mock_run_model.return_value = "Generated output"
       result = generate_my_section("param1", "param2", "test_arxiv_id")
       assert "Generated output" in result
   ```

#### Switch LLM Provider

```bash
# Use Google AI Studio
LLM_PROVIDER=google python -m papermentor.main process 2301.01234

# Use OpenAI
LLM_PROVIDER=openai python -m papermentor.main process 2301.01234

# Use Groq (free tier)
LLM_PROVIDER=groq python -m papermentor.main process 2301.01234
```

Or set permanently in `.env`:
```
LLM_PROVIDER=groq
```

#### Debug LLM Calls

Add logging to see exact prompts and responses:

```python
import logging
logging.basicConfig(level=logging.DEBUG)

# Now calls to _run_model() will log full prompt + response
```

#### Profile Token Usage

```bash
python -m papermentor.main stats
```

Returns:
```
Token Usage Stats (UTC):
  Today: 45,230 / 1,000,000 (4.5%)
  Status: ok
  Remaining: 954,770
```

---

## 9. Important Design Decisions

### 1. Multi-Provider LLM Support via litellm

**Decision**: Use litellm abstraction instead of provider-specific SDKs.

**Why**: Enables easy switching between Anthropic, Google, OpenAI, Groq without code changes. Only `models.yaml` + `LLM_PROVIDER` env var change.

**Trade-offs**:
- ✅ Flexibility and cost optimization (use free tiers or cheapest provider)
- ✅ Vendor lock-in mitigation
- ❌ Slightly higher latency (litellm adds routing layer)
- ❌ Error messages are normalized, losing provider-specific context

### 2. JSON Checkpointing Over Database

**Decision**: Use JSON files for state persistence instead of SQLite/PostgreSQL.

**Why**: 
- No external database dependency (simpler deployment)
- Human-readable for debugging
- Atomic per-paper (no locking contention)
- Easy to version control or backup

**Trade-offs**:
- ✅ Zero infrastructure
- ✅ Rapid iteration during development
- ❌ Not suitable for > 1M papers (scalability limit)
- ❌ No transactions across multiple papers

**Mitigation**: If scaling beyond single-user/small-team usage, migrate to PostgreSQL with ORM (SQLAlchemy).

### 3. Pragmatic Orchestrator Over Full LangGraph

**Decision**: Use `run_agent()` function instead of full LangGraph/Anthropic integration.

**Why**:
- Faster initial development (no graph compilation)
- Easier to debug (straightforward Python control flow)
- Testable without LangGraph complexity
- Allows simple state inspection

**Trade-offs**:
- ✅ Lower barrier to entry
- ✅ Faster iteration
- ❌ No built-in graph visualization
- ❌ Missing LangGraph's parallel node execution
- ❌ No automatic memoization/caching

**Migration path**: `build_graph()` is a placeholder. When ready, wire up full LangGraph with nodes for each phase.

### 4. Text Truncation for Token Budgets

**Decision**: Truncate large inputs to ~2000-3000 characters before sending to LLM.

**Why**: Free-tier providers (Groq 6000 TPM) have strict rate limits. Truncation reduces per-request token count, allowing more throughput.

**Trade-offs**:
- ✅ Enables free-tier usage
- ✅ Reduces latency (smaller prompts)
- ❌ Information loss (may miss nuanced details in tail of input)
- ❌ Heuristic approximation (1 char ≈ 0.25 tokens varies by text)

**Mitigation**: Truncation is applied intelligently:
- Prerequisites: Truncate to most relevant parts of paper (beginning + context around concept mentions)
- Sections: Truncate to section start (most important for understanding)
- Theorems: Truncate to theorem statement + proof (skip auxiliary lemmas)

### 5. Dual Tool Export (Raw + StructuredTool)

**Decision**: Every tool exported twice: raw function + `*_tool` StructuredTool wrapper.

**Why**: Prepares for future LangGraph integration (which requires StructuredTool objects) while maintaining simple direct function calls for current orchestrator.

**Trade-offs**:
- ✅ No refactoring needed when switching to LangGraph
- ✅ Flexibility (use whichever form is convenient)
- ❌ Code duplication (conceptually same thing, two exports)

**Example**:
```python
# Raw function (used by run_agent)
def generate_overview(abstract: str, intro: str, arxiv_id: str) -> str:
    ...

# StructuredTool wrapper (for LangGraph)
generate_overview_tool = tool()(generate_overview)

# Export both
__all__ = ["generate_overview", "generate_overview_tool"]
```

### 6. Exponential Backoff with Jitter for Rate Limits

**Decision**: Use `2^attempt * initial_delay + random()` backoff on rate-limit errors.

**Why**: 
- Exponential growth prevents thundering herd (all retries at once)
- Random jitter breaks synchronization (don't all retry at same time)
- Max retries (5) prevent infinite loops

**Trade-offs**:
- ✅ Robust to temporary quota exhaustion
- ✅ Prevents cascade failures
- ❌ Increases latency on rate limit (can wait up to 30s + jitter)
- ❌ May retry non-retriable errors (if provider's error message ambiguous)

**Mitigation**: Catch explicit `litellm.exceptions.RateLimitError` first; only retry error messages containing "rate limit", "tpm", "quota", etc.

### 7. Vault-Based Storage Over Cloud Sync

**Decision**: Store all outputs locally in `VAULT_PATH` instead of syncing to cloud storage.

**Why**: 
- No cloud dependency (works offline after initial download)
- Privacy (papers stored locally, no upload to third party)
- Faster reads (local filesystem vs. cloud API calls)

**Trade-offs**:
- ✅ Privacy and autonomy
- ✅ No cloud costs
- ❌ No automatic backup (user responsible)
- ❌ Not shared across machines (local only)

**Mitigation**: User can manually rsync vault to backup location or integrate cloud sync tool separately.

---

## 10. Contributor Quick Start

### Recommended Learning Path

1. **Read README.md** (~5 min): Get high-level project overview
2. **Skim config.py** (~5 min): Understand settings loading and provider selection
3. **Read agent/state.py** (~5 min): Understand what AgentState contains
4. **Skim agent/graph.py:run_agent()** (~10 min): See orchestration flow
5. **Pick one tool file** (e.g., tools/generators.py) and read it thoroughly (~15 min):
   - Understand how one generator works
   - See how `_run_model()` is called
   - See text truncation and token recording
6. **Run local test** (~5 min):
   ```bash
   pytest tests/test_concept_registry.py -v
   ```
   This tests a simple component without LLM calls.

7. **Trace a small feature**:
   - Pick `lookup_concept()` in tools/concept_registry.py
   - Follow it: what calls it? (answer: generate_prerequisites in generators.py)
   - What does it call? (answer: _load_index which reads JSON)
   - Trace back to understand the full flow

**Time estimate**: 60 minutes → solid understanding of architecture and ready to contribute.

### Critical Concepts to Understand

1. **AgentState TypedDict**: All processing is state mutations. Understand what fields exist and why (see agent/state.py).

2. **LLM Provider Switching**: Know how LLM_PROVIDER env var → models.yaml → get_model_config() → litellm.completion(). This is key to free-tier support.

3. **Checkpointing**: Understand JSON serialization of state to `<vault>/papers/<arxiv_id>/checkpoint.json`. This enables resume/retry.

4. **Tool Export Pattern**: Every tool is exported raw + as `*_tool`. Understand why (future LangGraph compat).

5. **Text Truncation Strategy**: Know why large inputs are truncated (~1 char ≈ 0.25 tokens), and how each generator chooses its truncation limit.

6. **Rate Limit Backoff**: Understand `call_llm_with_backoff()`. This is what allows free-tier usage without crashes.

### Files to Read First (Priority Order)

1. **[README.md](README.md)** (5 min): Project overview
2. **[papermentor/agent/state.py](papermentor/agent/state.py)** (5 min): Core state structure
3. **[papermentor/config.py](papermentor/config.py)** (10 min): Config loading + provider selection
4. **[papermentor/agent/graph.py](papermentor/agent/graph.py)** (15 min): Main orchestrator (`run_agent`)
5. **[papermentor/tools/arxiv.py](papermentor/tools/arxiv.py)** (5 min): Input fetching
6. **[papermentor/tools/structure_detection.py](papermentor/tools/structure_detection.py)** (15 min): Document analysis
7. **[papermentor/tools/generators.py](papermentor/tools/generators.py)** (20 min): Content generation (pick one generator to understand pattern)
8. **[papermentor/tools/llm_utils.py](papermentor/tools/llm_utils.py)** (5 min): Rate limit backoff
9. **[models.yaml](models.yaml)** (5 min): LLM configuration

**Total**: ~85 minutes → deep understanding of full system.

### Common Pitfalls

#### Pitfall 1: Forgetting to Export New Tools

**Problem**: You create a new generator function but it's not callable from the CLI.

**Why**: Tools must be exported in `papermentor/tools/__init__.py` and added to `run_agent()` in graph.py.

**Fix**:
```python
# In tools/__init__.py
from .generators import my_new_generator, my_new_generator_tool
__all__ = [..., "my_new_generator", ...]

# In agent/graph.py:run_agent()
result = my_new_generator(...)
state["completed_outputs"]["my_chunk"] = result
```

#### Pitfall 2: Forgetting to Update models.yaml

**Problem**: You add a new task name (e.g., "my_new_task") in _run_model() but models.yaml doesn't have config for it.

**Why**: `get_model_config("my_new_task")` will raise KeyError.

**Fix**: Add to models.yaml for each provider:
```yaml
providers:
  anthropic:
    my_new_task:
      litellm_id: anthropic/claude-haiku-3-5
      max_tokens: 2000
      temperature: 0.2
```

#### Pitfall 3: Not Checkpointing State After Important Steps

**Problem**: You add a new phase but don't call `_save_state()` after it. If it fails, user can't resume.

**Why**: Checkpoint is the recovery mechanism. Without it, failed phases can't resume.

**Fix**: In `run_agent()` after each phase:
```python
# ... do work ...
_save_state(state)
# or in main.py, _update_phase(state, "phase_name") which calls _save_state internally
```

#### Pitfall 4: Truncating Text Incorrectly

**Problem**: You add input text to a generator but don't truncate, causing token budget overruns on free tier.

**Why**: Large inputs → many tokens → hit rate limit quickly.

**Fix**: Use `_truncate_text(text, max_chars=2000)` before passing to model:
```python
def my_generator(large_text: str, arxiv_id: str) -> str:
    large_text = _truncate_text(large_text, max_chars=2000)  # Prevent runaway tokens
    prompt = build_my_prompt(large_text)
    return _run_model("my_task", prompt, arxiv_id)
```

#### Pitfall 5: Not Calling `call_llm_with_backoff()`

**Problem**: You call `litellm.completion()` directly, and hit a rate limit. It fails permanently instead of retrying.

**Why**: Free-tier providers throw RateLimitError frequently. Direct calls don't retry.

**Fix**: Wrap with backoff:
```python
# DON'T do this:
response = litellm.completion(model=..., messages=..., ...)

# DO this:
response = call_llm_with_backoff(
    litellm.completion,
    model=...,
    messages=...,
    ...
)
```

### Debugging Tips

#### 1. Enable Verbose Logging

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

Now all calls to `logger.debug()`, `logger.warning()`, `logger.exception()` are printed.

#### 2. Inspect Checkpoint State

```bash
cat vault_test/papers/2301.01234/checkpoint.json | python -m json.tool
```

Prints pretty JSON. Check `current_phase`, `completed_outputs`, `raw_text` (first 500 chars).

#### 3. Inspect Usage Log

```bash
tail -20 vault_test/.checkpoints/usage_log.jsonl
```

Shows recent token usage by task/model. Each line is JSON record.

#### 4. Test a Single Generator

```python
from papermentor.tools.generators import generate_overview
from papermentor.config import settings
from unittest.mock import patch

# Mock LLM call
with patch("papermentor.tools.generators._run_model") as mock_run_model:
    mock_run_model.return_value = "Test output"
    result = generate_overview("abstract text", "intro text", "test_arxiv_id")
    print(result)
```

#### 5. Disable External API Calls

```python
import pytest
from unittest.mock import patch

@patch("papermentor.tools.arxiv.arxiv.Client")
def test_with_mock_arxiv(mock_client):
    mock_client.return_value.results.return_value = [mock_paper]
    # Your test here
```

---

## Conclusion

PaperMentor is a well-structured agentic system for transforming academic papers into study notes. The codebase prioritizes:

- **Modularity**: Each tool is independent and testable
- **Resumability**: Checkpointing enables crash recovery
- **Flexibility**: LLM provider switching allows cost optimization
- **Pragmatism**: Orchestrator uses simple Python control flow, not complex graph abstractions

For new contributors:
1. Start with README + config.py + state.py (understand foundations)
2. Read graph.py to see orchestration flow
3. Pick one tool file and understand its pattern
4. Trace a small feature end-to-end (e.g., concept lookup)
5. Run tests to validate understanding
6. Start small (fix a bug, add a docstring, improve a test)
7. Ask questions—the codebase is new and documentation is the best teacher

Good luck, and welcome to the project!
