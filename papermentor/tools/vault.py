from datetime import date
from pathlib import Path
from typing import Dict

from langchain_core.tools import tool

from papermentor.config import settings
from papermentor.tools.enrich import PROVENANCE_LEGEND


def save_chunk(arxiv_id: str, chunk_id: str, markdown: str) -> str:
    """Save a markdown chunk for an arXiv paper into the vault."""
    base_dir = Path(settings.vault_path) / "papers" / arxiv_id / "chunks"
    base_dir.mkdir(parents=True, exist_ok=True)
    file_path = base_dir / f"{chunk_id}.md"
    file_path.write_text(markdown, encoding="utf-8")
    return str(file_path)


save_chunk_tool = tool()(save_chunk)


def save_final_notes(
    arxiv_id: str, title: str, authors: list[str], chunks: dict[str, str]
) -> str:
    """Write the final stitched notes file for a paper."""
    base_dir = Path(settings.vault_path) / "papers" / arxiv_id
    base_dir.mkdir(parents=True, exist_ok=True)
    ordered_chunks = []
    for key in ["overview", "prerequisites", "symbol_table"]:
        if key in chunks and chunks[key]:
            ordered_chunks.append((key, chunks[key]))
    section_keys = sorted([k for k in chunks if k.startswith("section_")])
    for key in section_keys:
        ordered_chunks.append((key, chunks[key]))
    theorem_keys = sorted(
        [k for k in chunks if k.startswith("theorem_")],
        key=lambda x: int("".join(filter(str.isdigit, x)) or 0),
    )
    for key in theorem_keys:
        ordered_chunks.append((key, chunks[key]))
    if "eq_glossary" in chunks:
        ordered_chunks.append(("eq_glossary", chunks["eq_glossary"]))
    if "synthesis" in chunks:
        ordered_chunks.append(("synthesis", chunks["synthesis"]))
    front_matter = """---
"""
    front_matter += f"title: {title}\n"
    front_matter += f"authors: {authors}\n"
    front_matter += f"arxiv_id: {arxiv_id}\n"
    front_matter += f"processed_date: {date.today().isoformat()}\n"
    front_matter += "tags: [ml-paper, theoretical-ml]\n"
    front_matter += "---\n\n"
    front_matter += PROVENANCE_LEGEND + "\n\n"
    body = front_matter + "\n\n".join(content for _, content in ordered_chunks)
    output_path = base_dir / "notes_final.md"
    output_path.write_text(body, encoding="utf-8")
    return str(output_path)


save_final_notes_tool = tool()(save_final_notes)
