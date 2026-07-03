import json
from pathlib import Path
from typing import Optional

from langchain_core.tools import tool

from papermentor.config import settings


def slugify_concept(name: str) -> str:
    return name.lower().strip().replace(" ", "_").replace("-", "_")


def _load_index(index_path: Path) -> dict[str, str]:
    if not index_path.exists():
        return {}
    with index_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _save_index(index_path: Path, index_data: dict[str, str]) -> None:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    with index_path.open("w", encoding="utf-8") as fh:
        json.dump(index_data, fh, indent=2)


def lookup_concept(concept_name: str) -> Optional[str]:
    """Look up a concept's saved markdown by name."""
    slug = slugify_concept(concept_name)
    concepts_dir = Path(settings.vault_path) / "concepts"
    index_path = concepts_dir / "index.json"
    index = _load_index(index_path)
    if slug not in index:
        return None
    concept_path = concepts_dir / f"{slug}.md"
    if not concept_path.exists():
        return None
    return concept_path.read_text(encoding="utf-8")


lookup_concept_tool = tool()(lookup_concept)


def save_concept(concept_name: str, markdown: str, source_paper_id: str) -> str:
    """Save a concept markdown entry and update the index."""
    slug = slugify_concept(concept_name)
    concepts_dir = Path(settings.vault_path) / "concepts"
    concepts_dir.mkdir(parents=True, exist_ok=True)
    index_path = concepts_dir / "index.json"
    index = _load_index(index_path)
    concept_path = concepts_dir / f"{slug}.md"
    content = f"<!-- sourced from: {source_paper_id} -->\n\n{markdown}"
    concept_path.write_text(content, encoding="utf-8")
    index[slug] = str(concept_path.name)
    _save_index(index_path, index)
    return slug


save_concept_tool = tool()(save_concept)


def list_concepts() -> list[str]:
    """List all known concept slugs in the vault."""
    concepts_dir = Path(settings.vault_path) / "concepts"
    index_path = concepts_dir / "index.json"
    index = _load_index(index_path)
    return sorted(index.keys())


list_concepts_tool = tool()(list_concepts)
