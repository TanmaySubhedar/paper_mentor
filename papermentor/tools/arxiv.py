import re
from pathlib import Path
from typing import Optional

import arxiv
import httpx
from langchain_core.tools import tool


def fetch_arxiv_metadata(arxiv_id: str) -> dict[str, object]:
    """Fetch metadata for an arXiv paper given its ID."""
    normalized = arxiv_id.strip()
    normalized = re.sub(r"^arxiv:", "", normalized, flags=re.I)

    client = arxiv.Client()
    search = arxiv.Search(id_list=[normalized])

    result = next(client.results(search), None)

    if result is None:
        raise ValueError(f"Could not find arXiv paper {arxiv_id}")

    return {
        "title": result.title,
        "abstract": result.summary,
        "authors": [author.name for author in result.authors],
        "pdf_url": result.pdf_url,
        "published": result.published.isoformat() if result.published else "",
        "categories": result.categories or [],
    }


fetch_arxiv_metadata_tool = tool()(fetch_arxiv_metadata)


def download_pdf(arxiv_id: str, vault_path: str) -> str:
    """Download the arXiv paper PDF into the vault path."""
    normalized = arxiv_id.strip()
    normalized = re.sub(r"^arxiv:", "", normalized, flags=re.I)
    target_dir = Path(vault_path) / "papers" / normalized
    target_dir.mkdir(parents=True, exist_ok=True)
    output_path = target_dir / "paper.pdf"
    url = f"https://arxiv.org/pdf/{normalized}"
    with httpx.stream("GET", url, follow_redirects=True, timeout=60.0) as response:
        response.raise_for_status()
        with output_path.open("wb") as fh:
            for chunk in response.iter_bytes():
                fh.write(chunk)
    return str(output_path)
