from .arxiv import download_pdf, fetch_arxiv_metadata
from .budget_tracker import check_budget, record_token_usage
from .concept_registry import (
    list_concepts,
    list_concepts_tool,
    lookup_concept,
    lookup_concept_tool,
    save_concept,
    save_concept_tool,
    slugify_concept,
)
from .generators import (
    check_synthesis_quality,
    check_synthesis_quality_tool,
    generate_equation_glossary,
    generate_equation_glossary_tool,
    generate_overview,
    generate_overview_tool,
    generate_prerequisite_concept,
    generate_prerequisite_concept_tool,
    generate_prerequisites,
    generate_prerequisites_tool,
    generate_proof_deepdive,
    generate_proof_deepdive_tool,
    generate_section_walkthrough,
    generate_section_walkthrough_tool,
    generate_synthesis,
    generate_synthesis_tool,
)
from .nougat_runner import extract_text_nougat
from .pdf_parser import (
    extract_text_pymupdf,
    extract_text_pymupdf_tool,
    score_extraction_quality,
    score_extraction_quality_tool,
)
from .structure_detection import detect_structure, detect_structure_tool
from .vault import save_chunk, save_chunk_tool, save_final_notes, save_final_notes_tool

ALL_TOOLS = [
    fetch_arxiv_metadata,
    download_pdf,
    extract_text_pymupdf_tool,
    score_extraction_quality_tool,
    check_budget,
    record_token_usage,
    lookup_concept_tool,
    save_concept_tool,
    list_concepts_tool,
    generate_overview_tool,
    generate_prerequisite_concept_tool,
    generate_prerequisites_tool,
    generate_section_walkthrough_tool,
    generate_proof_deepdive_tool,
    generate_equation_glossary_tool,
    generate_synthesis_tool,
    check_synthesis_quality_tool,
    detect_structure_tool,
    extract_text_nougat,
    save_chunk_tool,
    save_final_notes_tool,
]

__all__ = [
    "fetch_arxiv_metadata",
    "download_pdf",
    "extract_text_pymupdf",
    "score_extraction_quality",
    "detect_structure",
    "check_budget",
    "record_token_usage",
    "lookup_concept",
    "save_concept",
    "slugify_concept",
    "list_concepts",
    "generate_overview",
    "generate_prerequisite_concept",
    "generate_prerequisites",
    "generate_section_walkthrough",
    "generate_proof_deepdive",
    "generate_equation_glossary",
    "generate_synthesis",
    "check_synthesis_quality",
    "save_chunk",
    "save_final_notes",
    "ALL_TOOLS",
]
