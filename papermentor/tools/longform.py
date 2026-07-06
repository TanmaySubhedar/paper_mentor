"""Chunk-and-stitch generation for long proofs and sections.

Long inputs used to be truncated to their opening paragraphs, so a proof
deep-dive would silently explain only the start of a proof. Instead, split
the input at logical boundaries, walk through each chunk with a running
context of what came before, and stitch the outputs. Every chunk generation
goes through run_with_qc individually, so token usage and QC retries are
tracked per chunk.
"""

import logging

from papermentor.config import get_provider_limits
from papermentor.qc.core import QCResult, merge_qc_results
from papermentor.qc.runner import run_with_qc
from papermentor.tools.generators import (
    _split_into_chunks,
    generate_proof_deepdive,
    generate_section_walkthrough,
)

logger = logging.getLogger(__name__)

_RUNNING_CONTEXT_CHARS = 2000


def _chunk_size() -> int:
    return int(get_provider_limits().get("chunk_chars") or 12000)


def _running_context(base_summary: str, parts: list[str]) -> str:
    """Short tail of everything generated so far, for the next chunk's prompt."""
    combined = base_summary + "\n\n" + "\n\n".join(parts) if parts else base_summary
    return combined[-_RUNNING_CONTEXT_CHARS:]


def walkthrough_section_chunked(
    section_title: str, section_text: str, arxiv_id: str, node: str
) -> tuple[str, QCResult]:
    """Section walkthrough that covers the whole section, however long."""
    chunks = _split_into_chunks(section_text, _chunk_size())
    if len(chunks) <= 1:
        return run_with_qc(
            generate_section_walkthrough,
            section_title, section_text, arxiv_id,
            profile="default", node=node, arxiv_id=arxiv_id,
        )

    logger.info("Section %r split into %d chunks", section_title, len(chunks))
    parts: list[str] = []
    qc_results: list[QCResult] = []
    for i, chunk in enumerate(chunks, start=1):
        part_title = f"{section_title} (part {i}/{len(chunks)})"
        context = _running_context("", parts)
        chunk_input = (
            f"[Context from earlier parts of this section:]\n{context}\n\n{chunk}"
            if context.strip()
            else chunk
        )
        output, qc = run_with_qc(
            generate_section_walkthrough,
            part_title, chunk_input, arxiv_id,
            profile="default", node=f"{node}_part{i}", arxiv_id=arxiv_id,
        )
        parts.append(output)
        qc_results.append(qc)
    return "\n\n".join(parts), merge_qc_results(node, qc_results)


def deepdive_proof_chunked(
    theorem_label: str,
    theorem_text: str,
    running_summary: str,
    dependency_outputs: dict[str, str],
    arxiv_id: str,
    node: str,
) -> tuple[str, QCResult]:
    """Proof deep-dive that covers the whole proof, however long."""
    chunks = _split_into_chunks(theorem_text, _chunk_size())
    if len(chunks) <= 1:
        return run_with_qc(
            generate_proof_deepdive,
            theorem_label, theorem_text, running_summary, dependency_outputs,
            arxiv_id,
            profile="default", node=node, arxiv_id=arxiv_id,
        )

    logger.info("Proof %r split into %d chunks", theorem_label, len(chunks))
    parts: list[str] = []
    qc_results: list[QCResult] = []
    for i, chunk in enumerate(chunks, start=1):
        part_label = f"{theorem_label} (part {i}/{len(chunks)})"
        context = _running_context(running_summary, parts)
        output, qc = run_with_qc(
            generate_proof_deepdive,
            part_label, chunk, context, dependency_outputs, arxiv_id,
            profile="default", node=f"{node}_part{i}", arxiv_id=arxiv_id,
        )
        parts.append(output)
        qc_results.append(qc)
    return "\n\n".join(parts), merge_qc_results(node, qc_results)
