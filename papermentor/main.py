from __future__ import annotations

import dataclasses
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .agent.graph import run_prerequisites_pipeline
from .agent.state import AgentState
from .config import settings
from .qc.runner import MAX_RETRIES, handle_qc_outcome, run_with_qc
from .tools import (
    add_wikilinks,
    blockquote_theorem_statement,
    build_reading_order,
    check_budget,
    check_synthesis_quality,
    deepdive_proof_chunked,
    detect_structure,
    download_pdf,
    enrich_final_chunks,
    extract_text_nougat,
    extract_text_pymupdf,
    fetch_arxiv_metadata,
    generate_ask_answer,
    generate_equation_glossary,
    generate_overview,
    generate_symbol_table,
    generate_synthesis,
    get_latex_source,
    harvest_symbols,
    walkthrough_section_chunked,
    list_concepts,
    lookup_concept,
    save_chunk,
    save_final_notes,
    score_extraction_quality,
    validate_arxiv_id,
)

app = typer.Typer()
concepts_app = typer.Typer()
app.add_typer(concepts_app, name="concepts")
console = Console()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _checkpoint_path(arxiv_id: str) -> Path:
    return Path(settings.vault_path) / "papers" / arxiv_id / "checkpoint.json"


def _save_state(state: AgentState) -> None:
    path = _checkpoint_path(state["arxiv_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_state(arxiv_id: str) -> AgentState:
    path = _checkpoint_path(arxiv_id)
    if not path.exists():
        raise FileNotFoundError(f"No checkpoint found for {arxiv_id}")
    raw = path.read_text(encoding="utf-8")
    state = json.loads(raw)
    state.setdefault("qc_results", {})
    return state


def _build_initial_state(arxiv_id: str, metadata: dict[str, object]) -> AgentState:
    return AgentState(
        messages=[],
        arxiv_id=arxiv_id,
        paper_title=str(metadata.get("title", "")),
        paper_abstract=str(metadata.get("abstract", "")),
        authors=list(metadata.get("authors", [])),
        pdf_path=None,
        raw_text=None,
        extraction_method=None,
        extraction_quality_score=0.0,
        paper_manifest=None,
        sections=[],
        theorems=[],
        equations=[],
        detected_prereq_concepts=[],
        unknown_prereq_concepts=[],
        running_proof_summary="",
        completed_outputs={},
        tokens_used_session=0,
        budget_status="ok",
        current_phase="init",
        needs_human_input=False,
        human_input_reason=None,
        human_input_response=None,
        final_notes_path=None,
        qc_results={},
    )


def _update_phase(state: AgentState, phase: str) -> AgentState:
    state["current_phase"] = phase
    _save_state(state)
    return state


def _render_summary(state: AgentState) -> None:
    console.print(
        Panel(f"Completed paper processing for [bold]{state['arxiv_id']}[/bold].")
    )
    if state["final_notes_path"]:
        console.print(f"Final notes saved to [bold]{state['final_notes_path']}[/bold]")
    if state["needs_human_input"]:
        console.print(
            Panel(
                f"Human input required: [bold]{state['human_input_reason']}[/bold]",
                title="Attention",
                style="yellow",
            )
        )


def _save_chunk(state: AgentState, chunk_id: str, markdown: str) -> None:
    save_chunk(state["arxiv_id"], chunk_id, markdown)
    state["completed_outputs"][chunk_id] = markdown
    _save_state(state)


def _compose_chunk_summary(state: AgentState) -> str:
    pieces = []
    for key, value in state["completed_outputs"].items():
        if not value or key == "synthesis":
            continue
        pieces.append(f"### {key}\n{value}")
    return "\n\n".join(pieces)


def _prepare_paper(state: AgentState) -> AgentState:
    # Fallback chain: latex_source -> pymupdf -> nougat.
    console.print(Panel("Fetching arXiv LaTeX source"))
    tex = None
    try:
        tex = get_latex_source(state["arxiv_id"], str(settings.vault_path))
    except Exception as exc:
        logger.warning("LaTeX source fetch failed, falling back to PDF: %s", exc)

    if tex:
        state["raw_text"] = tex
        state["extraction_method"] = "latex_source"
        state["extraction_quality_score"] = score_extraction_quality(tex)
        _update_phase(state, "downloaded")
        _update_phase(state, "extracted")
        console.print(
            f"Using LaTeX source ({len(tex)} chars, "
            f"quality {state['extraction_quality_score']:.3f})"
        )
        return state

    console.print(Panel("No LaTeX source available — downloading PDF"))
    pdf_path = download_pdf(state["arxiv_id"], str(settings.vault_path))
    state["pdf_path"] = pdf_path
    _update_phase(state, "downloaded")

    console.print(Panel("Extracting text with PyMuPDF"))
    extraction = extract_text_pymupdf(pdf_path)
    state["raw_text"] = extraction["text"]
    state["extraction_method"] = "pymupdf"
    state["extraction_quality_score"] = score_extraction_quality(extraction["text"])

    quality_threshold = float(settings.extraction.get("quality_threshold", 0.0))
    if state["extraction_quality_score"] < quality_threshold and settings.nougat_enabled:
        console.print(Panel("Low extraction quality — trying Nougat OCR"))
        nougat_fn = getattr(extract_text_nougat, "func", extract_text_nougat)
        result = nougat_fn(pdf_path)
        nougat_text = result.get("text") if isinstance(result, dict) else None
        if nougat_text and score_extraction_quality(nougat_text) > state[
            "extraction_quality_score"
        ]:
            state["raw_text"] = nougat_text
            state["extraction_method"] = "nougat"
            state["extraction_quality_score"] = score_extraction_quality(nougat_text)
    _update_phase(state, "extracted")

    console.print(Panel("Extraction summary"))
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Metric")
    table.add_column("Value")
    table.add_row("PDF path", str(pdf_path))
    table.add_row("Extraction method", str(state["extraction_method"]))
    table.add_row("Page count", str(extraction["page_count"]))
    table.add_row("Chars extracted", str(extraction["char_count"]))
    table.add_row("Quality score", f"{state['extraction_quality_score']:.3f}")
    console.print(table)
    return state


def _detect_paper_structure(state: AgentState) -> AgentState:
    console.print(Panel("Detecting document structure"))
    manifest = detect_structure(
        state["raw_text"], state["arxiv_id"], state.get("extraction_method")
    )
    state["paper_manifest"] = manifest
    state["sections"] = manifest.get("sections", [])
    state["theorems"] = manifest.get("theorems", [])
    state["equations"] = manifest.get("equations", [])
    state["detected_prereq_concepts"] = manifest.get("detected_prereq_concepts", [])
    state["unknown_prereq_concepts"] = manifest.get("unknown_prereq_concepts", [])
    _update_phase(state, "structured")
    return state


def _build_overview_section(state: AgentState) -> AgentState:
    console.print(Panel("Generating paper overview"))
    introduction = (state.get("paper_manifest") or {}).get("introduction_text", "")
    overview, qc_result = run_with_qc(
        generate_overview,
        state["paper_abstract"], introduction, state["arxiv_id"],
        profile="default", node="overview", arxiv_id=state["arxiv_id"],
    )
    handle_qc_outcome(state, "overview", qc_result)
    _save_chunk(state, "overview", overview)
    _update_phase(state, "overview")
    return state


def _build_prerequisites_section(state: AgentState) -> AgentState:
    unknown = state.get("unknown_prereq_concepts") or []
    if unknown:
        console.print(Panel("Generating prerequisite concepts"))
        prereq = run_prerequisites_pipeline(
            state, unknown, state["raw_text"] or "", state["arxiv_id"]
        )
        _save_chunk(state, "prerequisites", prereq)
    else:
        state["completed_outputs"][
            "prerequisites"
        ] = "No unknown prerequisite concepts detected."
        _save_state(state)
    _update_phase(state, "prerequisites")
    return state


def _build_section_walkthroughs(state: AgentState) -> AgentState:
    if not state["sections"]:
        state["completed_outputs"]["sections"] = "No sections detected."
        _update_phase(state, "sections")
        return state

    console.print(Panel("Generating section walkthroughs"))
    for section in state["sections"]:
        node_id = f"section_{section['id']}"
        if section.get("output"):
            continue
        walkthrough, qc_result = walkthrough_section_chunked(
            section["title"], section["raw_text"], state["arxiv_id"], node_id
        )
        handle_qc_outcome(state, node_id, qc_result)
        section["output"] = walkthrough
        _save_chunk(state, node_id, walkthrough)
    _update_phase(state, "sections")
    return state


def _build_symbol_table(state: AgentState) -> AgentState:
    if not state["equations"]:
        state["completed_outputs"]["symbol_table"] = "No equations detected."
        _update_phase(state, "symbols")
        return state

    console.print(Panel("Generating notation table"))
    harvested = harvest_symbols(state["equations"], state["sections"])
    if not harvested:
        state["completed_outputs"]["symbol_table"] = ""
        _update_phase(state, "symbols")
        return state
    context = state["paper_abstract"] + "\n\n" + (
        (state.get("paper_manifest") or {}).get("introduction_text", "")
    )
    table_md, qc_result = run_with_qc(
        generate_symbol_table,
        json.dumps(harvested, ensure_ascii=False), context, state["arxiv_id"],
        profile="default", node="symbol_table", arxiv_id=state["arxiv_id"],
    )
    handle_qc_outcome(state, "symbol_table", qc_result)
    _save_chunk(state, "symbol_table", table_md)
    _update_phase(state, "symbols")
    return state


def _build_proof_deepdives(state: AgentState) -> AgentState:
    if not state["theorems"]:
        state["completed_outputs"]["theorems"] = "No theorems detected."
        _update_phase(state, "theorems")
        return state

    console.print(Panel("Generating proof deep dives"))
    for theorem in state["theorems"]:
        tid = f"theorem_{theorem['id']}"
        if theorem.get("output"):
            continue
        proof_output, qc_result = deepdive_proof_chunked(
            theorem["label"], theorem["raw_text"],
            state["running_proof_summary"], theorem.get("dependencies", {}),
            state["arxiv_id"], tid,
        )
        handle_qc_outcome(state, tid, qc_result)
        statement = blockquote_theorem_statement(theorem["label"], theorem["raw_text"])
        if statement:
            proof_output = statement + "\n\n" + proof_output
        theorem["output"] = proof_output
        state["running_proof_summary"] += f"\n{proof_output}"
        _save_chunk(state, tid, proof_output)
    _update_phase(state, "theorems")
    return state


def _build_equation_glossary(state: AgentState) -> AgentState:
    if not state["equations"]:
        state["completed_outputs"]["eq_glossary"] = "No equations detected."
        _update_phase(state, "glossary")
        return state

    console.print(Panel("Generating equation glossary"))
    glossary, qc_result = run_with_qc(
        generate_equation_glossary,
        json.dumps(state["equations"], ensure_ascii=False), state["arxiv_id"],
        profile="default", node="eq_glossary", arxiv_id=state["arxiv_id"],
    )
    handle_qc_outcome(state, "eq_glossary", qc_result)
    _save_chunk(state, "eq_glossary", glossary)
    _update_phase(state, "glossary")
    return state


def _build_synthesis(state: AgentState) -> AgentState:
    console.print(Panel("Generating final synthesis"))
    summary = _compose_chunk_summary(state)
    synthesis, qc_result = run_with_qc(
        generate_synthesis,
        summary, state["arxiv_id"],
        profile="default", node="synthesis", arxiv_id=state["arxiv_id"],
    )
    handle_qc_outcome(state, "synthesis", qc_result)
    _save_chunk(state, "synthesis", synthesis)
    quality = check_synthesis_quality(synthesis, state["arxiv_id"])
    if quality.get("verdict") != "pass":
        state["needs_human_input"] = True
        state["human_input_reason"] = (
            quality.get("retry_instruction") or "Quality check indicated retry."
        )
    final_chunks = enrich_final_chunks(
        state["completed_outputs"],
        state["sections"],
        state.get("unknown_prereq_concepts") or [],
    )
    state["final_notes_path"] = save_final_notes(
        state["arxiv_id"],
        state["paper_title"],
        state["authors"],
        final_chunks,
    )
    _update_phase(state, "done")
    return state


def _run_pipeline(state: AgentState) -> AgentState:
    if state["current_phase"] == "init":
        state = _prepare_paper(state)
    if state["current_phase"] == "downloaded":
        state = _prepare_paper(state)
    if state["current_phase"] == "extracted":
        state = _detect_paper_structure(state)
    if state["current_phase"] == "structured":
        state = _build_overview_section(state)
    if state["current_phase"] == "overview":
        state = _build_prerequisites_section(state)
    if state["current_phase"] == "prerequisites":
        state = _build_section_walkthroughs(state)
    if state["current_phase"] == "sections":
        state = _build_symbol_table(state)
    if state["current_phase"] == "symbols":
        state = _build_proof_deepdives(state)
    if state["current_phase"] == "theorems":
        state = _build_equation_glossary(state)
    if state["current_phase"] == "glossary":
        state = _build_synthesis(state)
    return state


@app.command()
def process(
    arxiv_id: str, addon: list[str] = typer.Option(None, "--addon", show_default=False)
):
    """Process a single arXiv paper and print extraction quality."""
    try:
        arxiv_id = validate_arxiv_id(arxiv_id)
        logger.info("Starting process for %s", arxiv_id)
        console.print(Panel(f"Fetching metadata for [bold]{arxiv_id}[/bold]"))
        metadata = fetch_arxiv_metadata(arxiv_id)
        state = _build_initial_state(arxiv_id, metadata)
        console.print(f"Title: [bold]{state['paper_title']}[/bold]")
        console.print(f"Authors: [bold]{', '.join(state['authors'])}[/bold]")
        state = _run_pipeline(state)
        _render_summary(state)
    except Exception as exc:
        logger.exception("Processing failed for %s: %s", arxiv_id, exc)
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


@app.command()
def resume(arxiv_id: str, input: Optional[str] = None):
    """Resume processing a paper from its checkpointed thread ID."""
    try:
        arxiv_id = validate_arxiv_id(arxiv_id)
        logger.info("Resuming processing for %s", arxiv_id)
        state = _load_state(arxiv_id)
        console.print(Panel(f"Resuming at phase [bold]{state['current_phase']}[/bold]"))
        if input:
            state["human_input_response"] = input
            _save_state(state)
        state = _run_pipeline(state)
        _render_summary(state)
    except FileNotFoundError:
        logger.warning("No checkpoint found for %s", arxiv_id)
        console.print(f"[red]No checkpoint found for {arxiv_id}.[/red]")
        raise typer.Exit(code=1)
    except Exception as exc:
        logger.exception("Resume failed for %s: %s", arxiv_id, exc)
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


def _map_retry_phase(chunk: str) -> Optional[str]:
    """Map a chunk id to the phase that BUILDS it, so retry actually re-runs it.

    _run_pipeline dispatches on the phase preceding each builder (e.g. the
    overview is built when current_phase == "structured"), so retry must
    rewind to that preceding phase.
    """
    if chunk == "overview":
        return "structured"
    if chunk == "prerequisites":
        return "overview"
    if chunk == "symbol_table":
        return "sections"
    if chunk == "eq_glossary":
        return "theorems"
    if chunk == "synthesis":
        return "glossary"
    if chunk.startswith("section_"):
        return "prerequisites"
    if chunk.startswith("theorem_"):
        return "symbols"
    return None


def _reset_chunk(state: AgentState, chunk: str) -> bool:
    if chunk in state["completed_outputs"]:
        state["completed_outputs"].pop(chunk, None)
    if chunk.startswith("section_"):
        for section in state["sections"]:
            if f"section_{section['id']}" == chunk:
                section.pop("output", None)
                return True
    if chunk.startswith("theorem_"):
        for theorem in state["theorems"]:
            if f"theorem_{theorem['id']}" == chunk:
                theorem.pop("output", None)
                return True
    return chunk in {"overview", "prerequisites", "symbol_table", "eq_glossary", "synthesis"}


@app.command()
def retry(arxiv_id: str, chunk: str):
    """Retry a specific chunk by setting it back to pending."""
    try:
        arxiv_id = validate_arxiv_id(arxiv_id)
        logger.info("Retrying chunk %s for %s", chunk, arxiv_id)
        state = _load_state(arxiv_id)
        phase = _map_retry_phase(chunk)
        if phase is None or not _reset_chunk(state, chunk):
            logger.warning("Unknown or unsupported retry chunk: %s", chunk)
            console.print(f"[red]Unknown or unsupported retry chunk:[/red] {chunk}")
            raise typer.Exit(code=1)
        state["current_phase"] = phase
        _save_state(state)
        console.print(
            Panel(
                f"Retrying chunk [bold]{chunk}[/bold] from phase [bold]{phase}[/bold]."
            )
        )
        state = _run_pipeline(state)
        _render_summary(state)
    except FileNotFoundError:
        logger.warning("No checkpoint found for %s", arxiv_id)
        console.print(f"[red]No checkpoint found for {arxiv_id}.[/red]")
        raise typer.Exit(code=1)
    except Exception as exc:
        logger.exception("Retry failed for %s chunk %s: %s", arxiv_id, chunk, exc)
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


_ASK_BLOCK_CAP_CHARS = 6000
_ASK_TOTAL_CAP_CHARS = 24000


def _select_ask_context(state: AgentState, question: str) -> list[tuple[str, str]]:
    """Pick the chunks most relevant to the question (keyword match, no LLM).

    Always includes the overview; adds theorems whose label matches, sections
    whose title/text matches, the notation table on notation-ish questions,
    and matching registry concepts. Capped so free-tier prompts stay sane.
    """
    import re as _re

    tokens = {t for t in _re.findall(r"[a-z0-9.]+", question.lower()) if len(t) > 2}

    def matches(text: str) -> bool:
        lowered = (text or "").lower()
        return any(token in lowered for token in tokens)

    outputs = state.get("completed_outputs", {})
    blocks: list[tuple[str, str]] = []

    if outputs.get("overview"):
        blocks.append(("overview", outputs["overview"]))
    if outputs.get("symbol_table") and matches("symbol notation table denote"):
        blocks.append(("symbol_table", outputs["symbol_table"]))

    for theorem in state.get("theorems", []) or []:
        tid = f"theorem_{theorem.get('id')}"
        if matches(theorem.get("label", "")) or matches(theorem.get("raw_text", "")):
            statement = theorem.get("raw_text", "")
            explanation = outputs.get(tid, "")
            blocks.append((tid, (statement + "\n\n" + explanation).strip()))

    for section in state.get("sections", []) or []:
        sid = f"section_{section.get('id')}"
        if matches(section.get("title", "")) or matches(section.get("raw_text", "")):
            blocks.append((sid, outputs.get(sid) or section.get("raw_text", "")))

    for concept in state.get("unknown_prereq_concepts", []) or []:
        if matches(concept):
            cached = lookup_concept(concept)
            if cached:
                blocks.append((f"concept_{concept}", cached))

    if len(blocks) <= 1 and outputs.get("synthesis"):
        blocks.append(("synthesis", outputs["synthesis"]))

    trimmed: list[tuple[str, str]] = []
    total = 0
    for name, text in blocks:
        text = (text or "")[:_ASK_BLOCK_CAP_CHARS]
        if not text.strip():
            continue
        if total + len(text) > _ASK_TOTAL_CAP_CHARS:
            break
        trimmed.append((name, text))
        total += len(text)
    return trimmed


@app.command()
def ask(arxiv_id: str, question: str):
    """Ask a question about an already-processed paper, grounded in its notes."""
    try:
        arxiv_id = validate_arxiv_id(arxiv_id)
        state = _load_state(arxiv_id)
    except FileNotFoundError:
        console.print(
            f"[red]No checkpoint found for {arxiv_id}.[/red] "
            f"Process the paper first: papermentor process {arxiv_id}"
        )
        raise typer.Exit(code=1)
    except ValueError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)

    budget = check_budget()
    if budget["status"] == "hard_stop":
        console.print(
            "[red]Daily token budget exhausted — refusing to make new LLM calls. "
            "Try again tomorrow or raise daily_token_limit in models.yaml.[/red]"
        )
        raise typer.Exit(code=1)

    context_blocks = _select_ask_context(state, question)
    if not context_blocks:
        console.print(
            "[red]No generated notes found in the checkpoint to ground an answer. "
            "Run or resume processing first.[/red]"
        )
        raise typer.Exit(code=1)

    console.print(
        Panel(
            f"Answering from {len(context_blocks)} chunk(s): "
            + ", ".join(name for name, _ in context_blocks)
        )
    )
    try:
        answer = generate_ask_answer(question, context_blocks, arxiv_id)
    except Exception as exc:
        logger.exception("Ask failed for %s: %s", arxiv_id, exc)
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print(Panel(answer, title=f"Q: {question}"))


@app.command()
def stats():
    """Print budget usage stats."""
    data = check_budget()
    table = Table(show_header=True, header_style="bold green")
    table.add_column("Metric")
    table.add_column("Value")
    table.add_row("Tokens used today", str(data["tokens_used_today"]))
    table.add_row("Tokens remaining", str(data["tokens_remaining"]))
    table.add_row("Status", data["status"])
    table.add_row("Percent used", f"{data['percent_used']:.2%}")
    console.print(table)


@concepts_app.command("list")
def concepts_list():
    """List all known concepts."""
    concepts = list_concepts()
    if not concepts:
        console.print("No concepts found.")
        return
    table = Table(show_header=True, header_style="bold blue")
    table.add_column("Concept slug")
    for slug in concepts:
        table.add_row(slug)
    console.print(table)


@concepts_app.command("show")
def concepts_show(name: str):
    """Show a saved concept by name."""
    content = lookup_concept(name)
    if content is None:
        console.print(f"[red]Concept not found:[/red] {name}")
        raise typer.Exit(code=1)
    console.print(Panel(content, title=name))


if __name__ == "__main__":
    app()
