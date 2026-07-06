import re
from pathlib import Path
from typing import Optional

import arxiv
import httpx
from langchain_core.tools import tool

# New-style (2301.01234, 2301.01234v2) or old-style (math.GT/0309136) IDs.
_ARXIV_ID_RE = re.compile(
    r"^(?:\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)$"
)


def validate_arxiv_id(arxiv_id: str) -> str:
    """Normalize and validate an arXiv ID; raise ValueError if malformed.

    IDs are used to build vault paths and arxiv.org URLs, so anything that
    doesn't match the arXiv ID grammar (e.g. path traversal like "../x")
    must be rejected before it reaches the filesystem.
    """
    normalized = re.sub(r"^arxiv:", "", arxiv_id.strip(), flags=re.I)
    if not _ARXIV_ID_RE.match(normalized):
        raise ValueError(f"Invalid arXiv ID: {arxiv_id!r}")
    return normalized


def fetch_arxiv_metadata(arxiv_id: str) -> dict[str, object]:
    """Fetch metadata for an arXiv paper given its ID."""
    normalized = validate_arxiv_id(arxiv_id)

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
    normalized = validate_arxiv_id(arxiv_id)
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
