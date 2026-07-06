from typing import Any, List, Literal, Optional, TypedDict


class TheoremChunk(TypedDict):
    id: str
    label: str
    type: str
    raw_text: str
    dependencies: list[str]
    complexity: str
    status: Literal["pending", "in_progress", "done", "failed"]
    output: Optional[str]


class PaperSection(TypedDict):
    id: str
    title: str
    raw_text: str
    status: Literal["pending", "done"]
    output: Optional[str]


class AgentState(TypedDict):
    messages: list
    arxiv_id: str
    paper_title: str
    paper_abstract: str
    authors: list[str]
    pdf_path: Optional[str]
    raw_text: Optional[str]
    extraction_method: Optional[Literal["latex_source", "pymupdf", "nougat"]]
    extraction_quality_score: float
    paper_manifest: Optional[dict]
    sections: list[PaperSection]
    theorems: list[TheoremChunk]
    equations: list[dict]
    detected_prereq_concepts: list[str]
    unknown_prereq_concepts: list[str]
    running_proof_summary: str
    completed_outputs: dict[str, str]
    tokens_used_session: int
    budget_status: Literal["ok", "warning", "hard_stop"]
    current_phase: str
    needs_human_input: bool
    human_input_reason: Optional[str]
    human_input_response: Optional[str]
    final_notes_path: Optional[str]
    qc_results: dict  # keyed by node id; values are dataclasses.asdict(QCResult)
