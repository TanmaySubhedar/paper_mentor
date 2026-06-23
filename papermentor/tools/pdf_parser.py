import re
from pathlib import Path
from typing import Dict

import fitz
from langchain_core.tools import tool


def extract_text_pymupdf(pdf_path: str) -> dict[str, object]:
    """Extract text from a PDF using PyMuPDF and strip references."""
    doc = fitz.open(pdf_path)
    pages = []
    for page in doc:
        pages.append(page.get_text())
    text = "\n".join(pages)
    truncated = text
    match = re.search(r"(?m)^\s*(References|Bibliography|REFERENCES)\s*$", text)
    if match:
        truncated = text[: match.start()].rstrip()
    return {
        "text": truncated,
        "page_count": len(doc),
        "char_count": len(truncated),
    }


extract_text_pymupdf_tool = tool()(extract_text_pymupdf)


def score_extraction_quality(text: str) -> float:
    """Score PDF text extraction quality based on corruption and math signals."""
    if not text:
        return 0.0
    corruption_matches = len(re.findall(r"\ufffd", text))
    corruption_matches += len(re.findall(r"[ï¬ï¬‚]", text))
    corruption_ratio = min(1.0, corruption_matches / max(1, len(text) / 1000))
    score = 1.0 - (corruption_ratio * 3)
    if re.search(r"(?:\\[a-zA-Z]+|[∀∃∈∉≤≥∇∂∑∏∫])", text):
        score += 0.1
    if re.search(r"\b(Theorem|Lemma|Proof|Proposition)\b", text):
        score += 0.1
    return max(0.0, min(1.0, score))


score_extraction_quality_tool = tool()(score_extraction_quality)
