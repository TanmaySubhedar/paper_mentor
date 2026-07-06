"""Post-generation enrichment: provenance markers, wikilinks, reading order.

The reader must always be able to tell what is quoted from the paper
(blockquotes) versus generated explanation (prose). Wikilinks connect the
notes to the cross-paper concept registry at the point of first use.
"""

import re

from papermentor.qc.latex_utils import extract_latex
from papermentor.tools.concept_registry import slugify_concept

_STATEMENT_CAP_CHARS = 1500
_PROOF_MARKER = re.compile(r"(?:\\begin\{proof\}|(?:^|\n)\s*Proof\.?\s*(?:\n|$))")

PROVENANCE_LEGEND = (
    "> [!note] Legend: blockquotes (like this one) quote the paper verbatim; "
    "regular prose is generated explanation — verify it against the source."
)


def blockquote_theorem_statement(label: str, raw_text: str) -> str:
    """Render the theorem statement (verbatim, pre-proof) as a blockquote."""
    match = _PROOF_MARKER.search(raw_text)
    statement = raw_text[: match.start()] if match else raw_text
    statement = statement.strip()
    if len(statement) > _STATEMENT_CAP_CHARS:
        statement = statement[:_STATEMENT_CAP_CHARS].rsplit(" ", 1)[0] + " […]"
    if not statement:
        return ""
    quoted = "\n".join(
        f"> {line}" if line.strip() else ">" for line in statement.splitlines()
    )
    return f"> **{label} (verbatim from the paper).**\n{quoted}"


def _masked_spans(text: str) -> list[tuple[int, int]]:
    """Character spans that must never be rewritten: math and existing wikilinks."""
    spans = [(expr.start, expr.end) for expr in extract_latex(text)]
    spans += [(m.start(), m.end()) for m in re.finditer(r"\[\[[^\]]*\]\]", text)]
    return spans


def _in_masked_span(spans: list[tuple[int, int]], start: int, end: int) -> bool:
    return any(start < span_end and end > span_start for span_start, span_end in spans)


def add_wikilinks(text: str, concept_names: list[str]) -> str:
    """Wikilink the first mention of each registry concept, outside math spans."""
    # Longest names first so "stochastic gradient descent" wins over "gradient descent"
    for name in sorted(set(concept_names), key=len, reverse=True):
        name = name.strip()
        if not name:
            continue
        slug = slugify_concept(name)
        spans = _masked_spans(text)
        pattern = re.compile(rf"(?<![\w\[]){re.escape(name)}(?![\w\]])", re.IGNORECASE)
        for match in pattern.finditer(text):
            if _in_masked_span(spans, match.start(), match.end()):
                continue
            text = (
                text[: match.start()]
                + f"[[{slug}|{match.group(0)}]]"
                + text[match.end():]
            )
            break  # first mention only
    return text


def enrich_final_chunks(
    chunks: dict[str, str],
    sections: list[dict],
    concept_names: list[str],
) -> dict[str, str]:
    """Deterministic final-stitch pass: wikilinks in sections, reading order.

    Applied just before save_final_notes. Never touches math (masked via
    extract_latex spans) and never calls an LLM.
    """
    if not concept_names:
        return chunks
    enriched = dict(chunks)
    for key, text in enriched.items():
        if key.startswith("section_") and text:
            enriched[key] = add_wikilinks(text, concept_names)
    reading_order = build_reading_order(sections, concept_names)
    if reading_order and enriched.get("prerequisites"):
        enriched["prerequisites"] = (
            enriched["prerequisites"] + "\n\n" + reading_order
        )
    return enriched


def build_reading_order(sections: list[dict], concept_names: list[str]) -> str:
    """Suggest which concepts to read before which sections.

    Derived from which sections mention which concepts — no LLM call.
    Returns "" when there is nothing useful to say.
    """
    lines: list[str] = []
    for section in sections:
        raw = (section.get("raw_text") or "") + " " + (section.get("title") or "")
        mentioned = [
            name
            for name in concept_names
            if name.strip() and re.search(re.escape(name.strip()), raw, re.IGNORECASE)
        ]
        if mentioned:
            links = ", ".join(f"[[{slugify_concept(n)}|{n.strip()}]]" for n in mentioned)
            title = section.get("title") or f"Section {section.get('id', '?')}"
            lines.append(f"- Before **{title}**, read: {links}")
    if not lines:
        return ""
    return "### Suggested reading order\n\n" + "\n".join(lines)
