import json
import logging
from typing import Any

from papermentor.tools import (
    add_wikilinks,
    blockquote_theorem_statement,
    build_reading_order,
    deepdive_proof_chunked,
    detect_structure,
    enrich_final_chunks,
    generate_equation_glossary,
    generate_overview,
    generate_prerequisite_concept,
    generate_symbol_table,
    generate_synthesis,
    harvest_symbols,
    lookup_concept,
    save_chunk,
    save_concept,
    save_final_notes,
    slugify_concept,
    walkthrough_section_chunked,
)
from papermentor.qc.runner import handle_qc_outcome, run_with_qc

from .state import AgentState

logger = logging.getLogger(__name__)


def build_graph() -> object:
    """Placeholder for future LangGraph/Anthropic agent wiring.

    Currently returns a lightweight orchestrator via `run_agent`.
    """
    return None


def run_prerequisites_pipeline(
    state: AgentState, unknown_concepts: list[str], paper_context: str, arxiv_id: str
) -> str:
    """Generate prerequisite explanations one concept at a time.

    Each concept is QC'd before it is cached into the cross-paper concept
    registry, so malformed LaTeX never enters `save_concept()`. Concepts
    already in the registry are reused without regeneration or re-QC.
    """
    parts: list[str] = []
    for concept in unknown_concepts:
        cached = lookup_concept(concept)
        if cached is not None:
            parts.append(cached)
            continue

        node_id = f"prerequisite_{slugify_concept(concept)}"
        output, qc = run_with_qc(
            generate_prerequisite_concept,
            concept, paper_context, arxiv_id,
            profile="default", node=node_id, arxiv_id=arxiv_id,
        )
        handle_qc_outcome(state, node_id, qc)
        if qc.passed:
            save_concept(concept, output, arxiv_id)
        else:
            logger.warning(
                "Skipping concept registry cache for %r — QC failed", concept
            )
        parts.append(output)
    return "\n\n".join(parts)


def run_agent(state: AgentState) -> AgentState:
    """Run the high-level PaperMentor pipeline using tool functions.

    This function is a pragmatic integration point so external callers
    (CLI, tests, or higher-level agents) can reuse the same phase-driven
    logic implemented here without depending on the full LangGraph stack.
    """
    state.setdefault("qc_results", {})
    try:
        # 1. Detect structure
        logger.info("Agent: detecting structure")
        manifest = detect_structure(
            state["raw_text"], state["arxiv_id"], state.get("extraction_method")
        )
        state["paper_manifest"] = manifest
        state["sections"] = manifest.get("sections", [])
        state["theorems"] = manifest.get("theorems", [])
        state["equations"] = manifest.get("equations", [])

        # 2. Overview
        logger.info("Agent: generating overview")
        intro = (manifest or {}).get("introduction_text", "")
        overview, qc = run_with_qc(
            generate_overview,
            state["paper_abstract"], intro, state["arxiv_id"],
            profile="default", node="overview", arxiv_id=state["arxiv_id"],
        )
        handle_qc_outcome(state, "overview", qc)
        save_chunk(state["arxiv_id"], "overview", overview)
        state["completed_outputs"]["overview"] = overview

        # 3. Prerequisites
        unknown = manifest.get("unknown_prereq_concepts") or []
        if unknown:
            logger.info("Agent: generating prerequisites")
            prereq = run_prerequisites_pipeline(
                state, unknown, state.get("raw_text", "") or "", state["arxiv_id"]
            )
            save_chunk(state["arxiv_id"], "prerequisites", prereq)
            state["completed_outputs"]["prerequisites"] = prereq

        # 4. Sections
        for section in state.get("sections", []) or []:
            sid = f"section_{section['id']}"
            logger.info("Agent: generating walkthrough for %s", section.get("title"))
            out, qc = walkthrough_section_chunked(
                section.get("title", ""), section.get("raw_text", ""),
                state["arxiv_id"], sid,
            )
            handle_qc_outcome(state, sid, qc)
            save_chunk(state["arxiv_id"], sid, out)
            state["completed_outputs"][sid] = out

        # 4b. Notation table (deterministic harvest, LLM meanings only)
        if state.get("equations"):
            harvested = harvest_symbols(state["equations"], state.get("sections", []))
            if harvested:
                logger.info("Agent: generating notation table")
                context = state.get("paper_abstract", "") + "\n\n" + (
                    (manifest or {}).get("introduction_text", "")
                )
                table_md, qc = run_with_qc(
                    generate_symbol_table,
                    json.dumps(harvested, ensure_ascii=False), context,
                    state["arxiv_id"],
                    profile="default", node="symbol_table",
                    arxiv_id=state["arxiv_id"],
                )
                handle_qc_outcome(state, "symbol_table", qc)
                save_chunk(state["arxiv_id"], "symbol_table", table_md)
                state["completed_outputs"]["symbol_table"] = table_md

        # 5. Theorems / proofs
        for theorem in state.get("theorems", []) or []:
            tid = f"theorem_{theorem['id']}"
            logger.info(
                "Agent: generating proof deep dive for %s", theorem.get("label")
            )
            out, qc = deepdive_proof_chunked(
                theorem.get("label", ""), theorem.get("raw_text", ""),
                state.get("running_proof_summary", ""), theorem.get("dependencies", {}),
                state["arxiv_id"], tid,
            )
            handle_qc_outcome(state, tid, qc)
            statement = blockquote_theorem_statement(
                theorem.get("label", ""), theorem.get("raw_text", "")
            )
            if statement:
                out = statement + "\n\n" + out
            save_chunk(state["arxiv_id"], tid, out)
            state["completed_outputs"][tid] = out

        # 6. Equation glossary
        if state.get("equations"):
            logger.info("Agent: generating equation glossary")
            glossary, qc = run_with_qc(
                generate_equation_glossary,
                json.dumps(state["equations"], ensure_ascii=False),
                state["arxiv_id"],
                profile="default", node="eq_glossary", arxiv_id=state["arxiv_id"],
            )
            handle_qc_outcome(state, "eq_glossary", qc)
            save_chunk(state["arxiv_id"], "eq_glossary", glossary)
            state["completed_outputs"]["eq_glossary"] = glossary

        # 7. Synthesis
        logger.info("Agent: generating synthesis")
        parts = "\n\n".join(
            v for k, v in state["completed_outputs"].items() if k != "synthesis"
        )
        synth, qc = run_with_qc(
            generate_synthesis,
            parts, state["arxiv_id"],
            profile="default", node="synthesis", arxiv_id=state["arxiv_id"],
        )
        handle_qc_outcome(state, "synthesis", qc)
        save_chunk(state["arxiv_id"], "synthesis", synth)
        state["completed_outputs"]["synthesis"] = synth

        # save final notes (with deterministic wikilink/reading-order pass)
        final_chunks = enrich_final_chunks(
            state["completed_outputs"],
            state.get("sections", []) or [],
            manifest.get("unknown_prereq_concepts") or [],
        )
        final_path = save_final_notes(
            state["arxiv_id"],
            state["paper_title"],
            state.get("authors", []),
            final_chunks,
        )
        state["final_notes_path"] = final_path
        logger.info("Agent: finished; saved notes to %s", final_path)
        return state
    except Exception as exc:
        logger.exception("Agent run failed: %s", exc)
        raise
