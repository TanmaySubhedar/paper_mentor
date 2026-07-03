# Graph Report - .  (2026-07-02)

## Corpus Check
- Corpus is ~18,173 words - fits in a single context window. You may not need a graph.

## Summary
- 213 nodes · 575 edges · 18 communities (17 shown, 1 thin omitted)
- Extraction: 98% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 8 edges (avg confidence: 0.57)
- Token cost: 146,097 input · 0 output

## Community Hubs (Navigation)
- [[_COMMUNITY_QC Validation & Retry Runner|QC Validation & Retry Runner]]
- [[_COMMUNITY_Pipeline Orchestration & State|Pipeline Orchestration & State]]
- [[_COMMUNITY_Config & LLM Call Infrastructure|Config & LLM Call Infrastructure]]
- [[_COMMUNITY_LaTeX Validation & Repair|LaTeX Validation & Repair]]
- [[_COMMUNITY_Concept Registry|Concept Registry]]
- [[_COMMUNITY_Generator Prompt Templates|Generator Prompt Templates]]
- [[_COMMUNITY_Agent Graph & Vault Storage|Agent Graph & Vault Storage]]
- [[_COMMUNITY_Codebase Docs & Overview Generator|Codebase Docs & Overview Generator]]
- [[_COMMUNITY_PDF Parsing|PDF Parsing]]
- [[_COMMUNITY_arXiv Fetch & Nougat OCR|arXiv Fetch & Nougat OCR]]
- [[_COMMUNITY_Section Walkthrough & Synthesis|Section Walkthrough & Synthesis]]
- [[_COMMUNITY_Proof Deep-dive & Quality Gen|Proof Deep-dive & Quality Gen]]
- [[_COMMUNITY_Equation Glossary Generator|Equation Glossary Generator]]
- [[_COMMUNITY_Package Root|Package Root]]

## God Nodes (most connected - your core abstractions)
1. `run_with_qc()` - 38 edges
2. `Codebase Onboarding Guide` - 35 edges
3. `AgentState` - 30 edges
4. `Feature 1: Node-Level Mathematical QC Spec` - 20 edges
5. `handle_qc_outcome()` - 18 edges
6. `QCResult` - 15 edges
7. `models.yaml LLM Provider Config` - 14 edges
8. `run_agent()` - 13 edges
9. `_run_pipeline()` - 13 edges
10. `detect_structure()` - 13 edges

## Surprising Connections (you probably didn't know these)
- `Pragmatic Orchestrator Over Full LangGraph` --semantically_similar_to--> `run_with_qc()`  [INFERRED] [semantically similar]
  codebase.md → papermentor/qc/runner.py
- `Two Retry Layers Must Not Multiply Silently` --rationale_for--> `run_with_qc()`  [EXTRACTED]
  roadmap/features/feature1.md → papermentor/qc/runner.py
- `Pilot Node is generate_equation_glossary, not generate_overview` --references--> `generate_overview()`  [EXTRACTED]
  roadmap/features/feature1.md → papermentor/tools/generators.py
- `Escalation Reuses Existing Primitives` --references--> `check_synthesis_quality()`  [EXTRACTED]
  roadmap/features/feature1.md → papermentor/tools/generators.py
- `Codebase Onboarding Guide` --references--> `run_agent()`  [EXTRACTED]
  codebase.md → papermentor/agent/graph.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **PaperMentor 9-Phase Generation Pipeline** — tools_structure_detection_detect_structure, tools_generators_generate_overview, tools_generators_generate_prerequisites, tools_generators_generate_section_walkthrough, tools_generators_generate_proof_deepdive, tools_generators_generate_equation_glossary, tools_generators_generate_synthesis, tools_generators_check_synthesis_quality, tools_vault_save_final_notes [EXTRACTED 1.00]
- **QC Validation Framework** — qc_core_qcmanager, qc_core_qcresult, qc_core_validationresult, qc_core_qcvalidator, validators_latex_latexvalidator, qc_runner_run_with_qc, qc_profiles_qc_profiles [EXTRACTED 1.00]
- **PaperMentor Architectural Design Decisions** — codebase_multi_provider_llm_support, codebase_json_checkpointing, codebase_pragmatic_orchestrator, codebase_text_truncation_strategy, codebase_dual_tool_export, codebase_exponential_backoff_jitter, codebase_vault_based_storage [EXTRACTED 1.00]

## Communities (18 total, 1 thin omitted)

### Community 0 - "QC Validation & Retry Runner"
Cohesion: 0.13
Nodes (18): run_with_qc Must Accept Arbitrary Positional/Keyword Args, Protocol, QCManager, QCResult, QCValidator, build_retry_feedback(), Convert QC issues into a short instruction block for the retry prompt.      Vali, handle_qc_outcome() (+10 more)

### Community 1 - "Pipeline Orchestration & State"
Cohesion: 0.17
Nodes (31): AgentState, PaperSection, TheoremChunk, JSON Checkpointing Over Database, qc_results is a new AgentState key, _build_equation_glossary(), _build_initial_state(), _build_overview_section() (+23 more)

### Community 2 - "Config & LLM Call Infrastructure"
Cohesion: 0.13
Nodes (19): Any, Exponential Backoff with Jitter for Rate Limits, Two Retry Layers Must Not Multiply Silently, _expand_vault_path(), get_model_config(), _load_models_yaml(), _resolve_models(), Settings (+11 more)

### Community 3 - "LaTeX Validation & Repair"
Cohesion: 0.22
Nodes (14): Feature 1: Node-Level Mathematical QC Spec, retry_chunk(), build_latex_repair_prompt(), ValidationResult, extract_latex(), LatexExpr, Detect $$...$$ (display) and $...$ (inline) expressions.      Does not double-co, QC_PROFILES Registry (+6 more)

### Community 4 - "Concept Registry"
Cohesion: 0.23
Nodes (14): concepts_list(), concepts_show(), List all known concepts., Show a saved concept by name., Path, list_concepts(), _load_index(), lookup_concept() (+6 more)

### Community 5 - "Generator Prompt Templates"
Cohesion: 0.19
Nodes (6): build_overview_prompt(), build_prereq_prompt(), build_walkthrough_prompt(), build_proof_prompt(), build_glossary_prompt(), build_synthesis_prompt()

### Community 6 - "Agent Graph & Vault Storage"
Cohesion: 0.16
Nodes (13): _handle_qc_outcome() helper, Run the high-level PaperMentor pipeline using tool functions.      This function, run_agent(), CLAUDE.md Developer Guide, Pragmatic Orchestrator Over Full LangGraph, Vault-Based Storage Over Cloud Sync, Escalation Reuses Existing Primitives, Mathematical Formatting Requirements Section (planned) (+5 more)

### Community 7 - "Codebase Docs & Overview Generator"
Cohesion: 0.22
Nodes (12): Dual Tool Export (Raw + StructuredTool), Codebase Onboarding Guide, Multi-Provider LLM Support via litellm, Text Truncation for Token Budgets, models.yaml LLM Provider Config, README.md Quickstart Guide, generate_overview(), generate_prerequisites() (+4 more)

### Community 8 - "PDF Parsing"
Cohesion: 0.33
Nodes (7): test_extract_text_pymupdf_truncates_references(), test_score_extraction_quality_handles_clean_text(), test_score_extraction_quality_penalizes_corruption(), extract_text_pymupdf(), Extract text from a PDF using PyMuPDF and strip references., Score PDF text extraction quality based on corruption and math signals., score_extraction_quality()

### Community 9 - "arXiv Fetch & Nougat OCR"
Cohesion: 0.31
Nodes (6): download_pdf(), fetch_arxiv_metadata(), Fetch metadata for an arXiv paper given its ID., Download the arXiv paper PDF into the vault path., extract_text_nougat(), Run Nougat on a PDF path and return parsed text if enabled.

### Community 10 - "Section Walkthrough & Synthesis"
Cohesion: 0.29
Nodes (6): build_graph(), Placeholder for future LangGraph/Anthropic agent wiring.      Currently returns, generate_section_walkthrough(), generate_synthesis(), Generate the final synthesis from all completed chunks., Generate a walkthrough explanation for a paper section.

### Community 11 - "Proof Deep-dive & Quality Gen"
Cohesion: 0.43
Nodes (6): record_token_usage(), check_synthesis_quality(), generate_proof_deepdive(), Generate a proof deep dive for the given theorem and dependencies., Check the quality of the generated synthesis output., _run_model()

### Community 12 - "Equation Glossary Generator"
Cohesion: 0.67
Nodes (3): Pilot Node is generate_equation_glossary, not generate_overview, generate_equation_glossary(), Generate an equation glossary from the extracted equations JSON.

## Ambiguous Edges - Review These
- `models.yaml LLM Provider Config` → `Multi-Provider LLM Support via litellm`  [AMBIGUOUS]
  models.yaml · relation: conceptually_related_to

## Knowledge Gaps
- **2 isolated node(s):** `Settings`, `papermentor`
  These have ≤1 connection - possible missing edges or undocumented components.
- **1 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What is the exact relationship between `models.yaml LLM Provider Config` and `Multi-Provider LLM Support via litellm`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **Why does `run_with_qc()` connect `QC Validation & Retry Runner` to `Pipeline Orchestration & State`, `Config & LLM Call Infrastructure`, `LaTeX Validation & Repair`, `Concept Registry`, `Agent Graph & Vault Storage`, `Codebase Docs & Overview Generator`, `Section Walkthrough & Synthesis`, `Proof Deep-dive & Quality Gen`, `Equation Glossary Generator`?**
  _High betweenness centrality (0.216) - this node is a cross-community bridge._
- **Why does `Feature 1: Node-Level Mathematical QC Spec` connect `LaTeX Validation & Repair` to `QC Validation & Retry Runner`, `Pipeline Orchestration & State`, `Agent Graph & Vault Storage`, `Codebase Docs & Overview Generator`?**
  _High betweenness centrality (0.129) - this node is a cross-community bridge._
- **Why does `Codebase Onboarding Guide` connect `Codebase Docs & Overview Generator` to `Pipeline Orchestration & State`, `Config & LLM Call Infrastructure`, `LaTeX Validation & Repair`, `Concept Registry`, `Agent Graph & Vault Storage`, `PDF Parsing`, `arXiv Fetch & Nougat OCR`, `Section Walkthrough & Synthesis`, `Proof Deep-dive & Quality Gen`, `Equation Glossary Generator`?**
  _High betweenness centrality (0.124) - this node is a cross-community bridge._
- **What connects `Placeholder for future LangGraph/Anthropic agent wiring.      Currently returns`, `Run the high-level PaperMentor pipeline using tool functions.      This function`, `Settings` to the rest of the system?**
  _38 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `QC Validation & Retry Runner` be split into smaller, more focused modules?**
  _Cohesion score 0.12698412698412698 - nodes in this community are weakly interconnected._
- **Should `Config & LLM Call Infrastructure` be split into smaller, more focused modules?**
  _Cohesion score 0.12666666666666668 - nodes in this community are weakly interconnected._