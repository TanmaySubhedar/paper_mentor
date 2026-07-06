# PaperMentor — Quickstart

Prerequisites

- Python 3.11
- Set `VAULT_PATH` to a writable folder for paper outputs
- API keys for whichever LLM provider you use (Anthropic, OpenAI, Google, Groq) — see `.env.example`

Quickstart (uv-managed)

This project uses `uv` to manage the development environment and run commands. First install `uv` into your global Python environment:

```powershell
pip install uv
```

Then use `uv` to install dependencies and run the project. `uv` will manage an isolated environment for you.

```powershell
uv install                 # install project dependencies from pyproject.toml
uv run papermentor process 2301.01234   # process a paper

# resume processing or retry a chunk
uv run papermentor resume 2301.01234
uv run papermentor retry 2301.01234 overview

# ask a question about an already-processed paper
uv run papermentor ask 2301.01234 "why does Lemma 3.2 give the bound?"

# run tests
uv run pytest -q
```
```

4. Resume or retry a chunk:

```powershell
python -m papermentor.main resume 2301.01234
python -m papermentor.main retry 2301.01234 overview
```

Configuration & keys

- Model/provider settings are in `models.yaml`. Switch providers with the `LLM_PROVIDER` environment variable.
- The app uses `litellm` to abstract provider APIs. Supply provider-specific credentials in your environment as required by each provider.

Testing

Run unit tests locally:

```powershell
pytest -q
```

Developer resources

- In-depth code and architecture: [codebase.md](codebase.md)
- Main orchestrator and CLI: `papermentor/main.py` and `papermentor/agent/graph.py`
- Tools and generators: `papermentor/tools/` (LLM calls, PDF parsing, vault persistence)

Contributing

- Keep `models.yaml` updated when adding new LLM tasks.
- Tools are exported both as raw functions and `*_tool` wrappers for future LangGraph integration.

If you want, I can also add a short CI workflow and an integration test that runs an end-to-end flow using mocked LLM calls.
