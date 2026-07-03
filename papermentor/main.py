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
    check_budget,
    check_synthesis_quality,
    detect_structure,
    download_pdf,
    extract_text_pymupdf,
    fetch_arxiv_metadata,
    generate_equation_glossary,
    generate_overview,
    generate_proof_deepdive,
    generate_section_walkthrough,
    generate_synthesis,
    list_concepts,
    lookup_concept,
    save_chunk,
    save_final_notes,
    score_extraction_quality,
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
    console.print(Panel("Downloading PDF"))
    pdf_path = download_pdf(state["arxiv_id"], str(settings.vault_path))
    state["pdf_path"] = pdf_path
    _update_phase(state, "downloaded")

    console.print(Panel("Extracting text with PyMuPDF"))
    extraction = extract_text_pymupdf(pdf_path)
    state["raw_text"] = extraction["text"]
    state["extraction_method"] = "pymupdf"
    state["extraction_quality_score"] = score_extraction_quality(extraction["text"])
    _update_phase(state, "extracted")

    console.print(Panel("Extraction summary"))
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Metric")
    table.add_column("Value")
    table.add_row("PDF path", str(pdf_path))
    table.add_row("Page count", str(extraction["page_count"]))
    table.add_row("Chars extracted", str(extraction["char_count"]))
    table.add_row("Quality score", f"{state['extraction_quality_score']:.3f}")
    console.print(table)
    return state


def _detect_paper_structure(state: AgentState) -> AgentState:
    console.print(Panel("Detecting document structure"))
    manifest = detect_structure(state["raw_text"], state["arxiv_id"])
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
        walkthrough, qc_result = run_with_qc(
            generate_section_walkthrough,
            section["title"], section["raw_text"], state["arxiv_id"],
            profile="default", node=node_id, arxiv_id=state["arxiv_id"],
        )
        handle_qc_outcome(state, node_id, qc_result)
        section["output"] = walkthrough
        _save_chunk(state, node_id, walkthrough)
    _update_phase(state, "sections")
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
        proof_output, qc_result = run_with_qc(
            generate_proof_deepdive,
            theorem["label"], theorem["raw_text"],
            state["running_proof_summary"], theorem.get("dependencies", {}),
            state["arxiv_id"],
            profile="default", node=tid, arxiv_id=state["arxiv_id"],
        )
        handle_qc_outcome(state, tid, qc_result)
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
    state["final_notes_path"] = save_final_notes(
        state["arxiv_id"],
        state["paper_title"],
        state["authors"],
        state["completed_outputs"],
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
    if chunk == "overview":
        return "overview"
    if chunk == "prerequisites":
        return "prerequisites"
    if chunk == "eq_glossary":
        return "glossary"
    if chunk == "synthesis":
        return "synthesis"
    if chunk.startswith("section_"):
        return "sections"
    if chunk.startswith("theorem_"):
        return "theorems"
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
    return chunk in {"overview", "prerequisites", "eq_glossary", "synthesis"}


@app.command()
def retry(arxiv_id: str, chunk: str):
    """Retry a specific chunk by setting it back to pending."""
    try:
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
