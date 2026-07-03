import json
import logging
from typing import Any

import litellm
from langchain_core.tools import tool

from papermentor.agent.prompts.section1_overview import build_overview_prompt
from papermentor.agent.prompts.section2_prereqs import build_prereq_prompt
from papermentor.agent.prompts.section3_walkthrough import build_walkthrough_prompt
from papermentor.agent.prompts.section4_proof import build_proof_prompt
from papermentor.agent.prompts.section5_glossary import build_glossary_prompt
from papermentor.agent.prompts.section6_7_synthesis import build_synthesis_prompt
from papermentor.agent.prompts.system import PAPERMENTOR_SYSTEM_PROMPT
from papermentor.config import get_model_config
from papermentor.tools.budget_tracker import record_token_usage
from papermentor.tools.llm_utils import call_llm_with_backoff


def _truncate_text(text: str, max_chars: int = 3000) -> str:
    """Truncate text to avoid token limit issues. Rough estimate: ~1 char ≈ 0.25 tokens."""
    if len(text) <= max_chars:
        return text
    truncated = text[:max_chars].rsplit(" ", 1)[0]
    return truncated + " [... truncated ...]"


def _run_model(task_name: str, user_prompt: str, arxiv_id: str) -> str:
    logger = logging.getLogger(__name__)
    cfg = get_model_config(task_name)
    model_id = cfg["litellm_id"]
    try:
        response = call_llm_with_backoff(
            litellm.completion,
            model=model_id,
            messages=[
                {"role": "system", "content": PAPERMENTOR_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=cfg["max_tokens"],
            temperature=cfg["temperature"],
        )
        usage = getattr(response, "usage", None) or {}
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)
        record_token_usage(task_name, model_id, input_tokens, output_tokens, arxiv_id)
        return (
            response.choices[0].message["content"]
            if hasattr(response, "choices")
            else str(response)
        )
    except Exception as exc:
        logger.exception("Model call failed for task %s: %s", task_name, exc)
        raise


def generate_overview(abstract: str, introduction_text: str, arxiv_id: str) -> str:
    """Generate the overview section from abstract and introduction text."""
    prompt = build_overview_prompt(abstract, introduction_text)
    return _run_model("overview", prompt, arxiv_id)


generate_overview_tool = tool()(generate_overview)


def generate_prerequisites(
    unknown_concepts: list[str], paper_context: str, arxiv_id: str
) -> str:
    """Generate prerequisite concept descriptions for unknown concepts."""
    paper_context = _truncate_text(paper_context, max_chars=2000)
    blocks = []
    for concept in unknown_concepts:
        blocks.append(build_prereq_prompt(concept, paper_context))
    prompt = "\n\n".join(blocks)
    return _run_model("prerequisites", prompt, arxiv_id)


generate_prerequisites_tool = tool()(generate_prerequisites)


def generate_prerequisite_concept(
    concept_name: str, paper_context: str, arxiv_id: str
) -> str:
    """Generate a single prerequisite concept explanation.

    Kept separate from generate_prerequisites (bundled) so each concept can be
    QC'd and cached into the concept registry individually.
    """
    paper_context = _truncate_text(paper_context, max_chars=2000)
    prompt = build_prereq_prompt(concept_name, paper_context)
    return _run_model("prerequisites", prompt, arxiv_id)


generate_prerequisite_concept_tool = tool()(generate_prerequisite_concept)


def generate_section_walkthrough(
    section_title: str, section_text: str, arxiv_id: str
) -> str:
    """Generate a walkthrough explanation for a paper section."""
    section_text = _truncate_text(section_text, max_chars=3000)
    prompt = build_walkthrough_prompt(section_title, section_text)
    return _run_model("section_walkthrough", prompt, arxiv_id)


generate_section_walkthrough_tool = tool()(generate_section_walkthrough)


def generate_proof_deepdive(
    theorem_label: str,
    theorem_text: str,
    running_summary: str,
    dependency_outputs: dict[str, str],
    arxiv_id: str,
) -> str:
    """Generate a proof deep dive for the given theorem and dependencies."""
    theorem_text = _truncate_text(theorem_text, max_chars=2000)
    prompt = build_proof_prompt(
        theorem_text, theorem_label, running_summary, dependency_outputs
    )
    return _run_model("proof_deep_dive", prompt, arxiv_id)


generate_proof_deepdive_tool = tool()(generate_proof_deepdive)


def generate_equation_glossary(equations_json: str, arxiv_id: str) -> str:
    """Generate an equation glossary from the extracted equations JSON."""
    prompt = build_glossary_prompt(equations_json)
    return _run_model("equation_glossary", prompt, arxiv_id)


generate_equation_glossary_tool = tool()(generate_equation_glossary)


def generate_synthesis(all_chunks_summary: str, arxiv_id: str) -> str:
    """Generate the final synthesis from all completed chunks."""
    prompt = build_synthesis_prompt(all_chunks_summary)
    return _run_model("synthesis", prompt, arxiv_id)


generate_synthesis_tool = tool()(generate_synthesis)


def check_synthesis_quality(synthesis_text: str, arxiv_id: str) -> dict[str, Any]:
    """Check the quality of the generated synthesis output."""
    prompt = (
        "Assess the following synthesis for quality. Return a JSON object with keys: verdict, issues, retry_instruction. "
        "If the synthesis is acceptable, use verdict 'pass'. If it needs rework, use 'retry'. If it needs human review, use 'human_review'.\n\n"
        f"SYNTHESIS:\n{synthesis_text}"
    )
    response_text = _run_model("quality_check", prompt, arxiv_id)
    try:
        return json.loads(response_text)
    except Exception:
        return {
            "verdict": "human_review",
            "issues": ["Failed to parse quality check output."],
            "retry_instruction": response_text,
        }


check_synthesis_quality_tool = tool()(check_synthesis_quality)
