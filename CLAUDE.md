# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```powershell
# Install dependencies (uv-managed)
uv install

# Run the CLI
uv run papermentor process 2301.01234
uv run papermentor resume 2301.01234
uv run papermentor retry 2301.01234 overview
uv run papermentor ask 2301.01234 "why does Lemma 3.2 give the bound?"
uv run papermentor stats
uv run papermentor concepts list

# Run tests
uv run pytest -q                              # all tests
uv run pytest tests/test_graph.py -v          # specific file
uv run pytest tests/test_graph.py::test_run_agent  # specific test
```

Alternative (without uv):
```powershell
python -m papermentor.main process 2301.01234
pytest -q
```

## Architecture Overview

PaperMentor transforms arXiv papers into structured study notes via a multi-phase agentic pipeline. The orchestrator in `papermentor/agent/graph.py:run_agent()` sequences tool calls through 9 phases: structure detection → overview → prerequisites → section walkthroughs → proof deep-dives → equation glossary → synthesis → quality check → save final notes.

All processing state lives in `AgentState` (a TypedDict in `papermentor/agent/state.py`). After each phase, state is serialized to `<VAULT_PATH>/papers/<arxiv_id>/checkpoint.json`, enabling full resume/retry on crash.

**Key subsystems:**
- `papermentor/config.py` — loads `models.yaml`, resolves which LLM models to use via `LLM_PROVIDER` env var. Call `get_model_config("task_name")` to look up a task's model.
- `papermentor/tools/llm_utils.py` — `call_llm_with_backoff()` wraps all litellm calls with exponential backoff + jitter. Every generator must go through this — never call `litellm.completion()` directly.
- `papermentor/tools/generators.py` — all content generators follow the same pattern: truncate inputs → build prompt via `papermentor/agent/prompts/` → call `_run_model(task_name, prompt, arxiv_id)` → record token usage.
- `papermentor/tools/vault.py` — saves individual chunks under `<vault>/papers/<arxiv_id>/chunks/` and stitches them into `notes_final.md` with YAML frontmatter.
- `papermentor/tools/concept_registry.py` — persistent cross-paper concept store at `<vault>/concepts/`. Always `lookup_concept()` before generating a new one.

**LLM provider switching:** Set `LLM_PROVIDER=anthropic|google|openai|groq` in `.env`. Provider-specific model IDs and token limits are in `models.yaml`. Adding a new generator requires adding its task entry to `models.yaml` for each provider.

**Tool export pattern:** Every tool is exported twice from `papermentor/tools/__init__.py` — raw function (used by `run_agent`) and `*_tool` StructuredTool wrapper (reserved for future LangGraph integration). Maintain this dual export when adding new tools.

**Math output requirements:** All LLM-generated content must use valid LaTeX — inline `$...$` and display `$$...$$`. The system prompt in `papermentor/agent/prompts/system.py` enforces this. Never use plain-text math expressions (e.g. `O(1/t)` must be `$O(1/t)$`). Output must render in MathJax and Obsidian.

## Configuration

Environment variables (copy `.env.example` to `.env`):
```
VAULT_PATH=./vault_test
ANTHROPIC_API_KEY=...
LLM_PROVIDER=anthropic   # optional, defaults to default_provider in models.yaml
NOUGAT_ENABLED=false
```

`models.yaml` controls per-task model selection and daily token budget thresholds. At 95% of `daily_token_limit`, the orchestrator halts new LLM calls.

## Adding a New Generator

1. Add prompt builder in `papermentor/agent/prompts/`
2. Add generator function in `papermentor/tools/generators.py` — truncate inputs, call `_run_model`, record tokens
3. Add `*_tool` wrapper: `my_generator_tool = tool()(my_generator)`
4. Export both from `papermentor/tools/__init__.py`
5. Add task config to `models.yaml` for every provider
6. Integrate into `run_agent()` in `papermentor/agent/graph.py` — call `_save_state()` after the phase
