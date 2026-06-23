import json
import logging
import re
from typing import Any

import litellm
from langchain_core.tools import tool

from papermentor.agent.prompts.structure_detection import build_structure_prompt
from papermentor.agent.prompts.system import PAPERMENTOR_SYSTEM_PROMPT
from papermentor.config import get_model_config
from papermentor.tools.budget_tracker import record_token_usage
from papermentor.tools.llm_utils import call_llm_with_backoff


def _run_model(task_name: str, prompt: str, arxiv_id: str) -> str:
    logger = logging.getLogger(__name__)
    cfg = get_model_config(task_name)
    model_id = cfg["litellm_id"]
    try:
        response = call_llm_with_backoff(
            litellm.completion,
            model=model_id,
            messages=[
                {"role": "system", "content": PAPERMENTOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            max_tokens=cfg["max_tokens"],
            temperature=cfg["temperature"],
        )
        usage = getattr(response, "usage", None) or {}
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)
        record_token_usage(task_name, model_id, input_tokens, output_tokens, arxiv_id)
        if hasattr(response, "choices"):
            return response.choices[0].message["content"]
        return str(response)
    except Exception as exc:
        logger.exception("Structure detection model call failed: %s", exc)
        raise


def _heuristic_structure_detection(raw_text: str) -> dict[str, Any]:
    introduction = raw_text.strip().split("\n\n", 1)[0][:3000]
    section_matches = list(
        re.finditer(r"(?m)^(?:Section\s+\d+[:\.]?|\d+\.\s+|#+\s*)([^\n]+)\n", raw_text)
    )
    sections = []
    if section_matches:
        for idx, match in enumerate(section_matches, start=1):
            title = match.group(1).strip()
            start = match.end()
            end = (
                section_matches[idx].start()
                if idx < len(section_matches)
                else len(raw_text)
            )
            raw_section = raw_text[start:end].strip()
            sections.append({"id": str(idx), "title": title, "raw_text": raw_section})
    else:
        raw_text = raw_text.strip()
        sections = [
            {
                "id": "1",
                "title": "Introduction and main ideas",
                "raw_text": raw_text[:8000],
            }
        ]
    theorem_matches = list(
        re.finditer(
            r"(?s)(Theorem\s+\d+(?:\.\d+)?[:]?.*?)(?=\n(?:Theorem|Lemma|Proposition|$))",
            raw_text,
        )
    )
    theorems = []
    for idx, match in enumerate(theorem_matches, start=1):
        raw_theorem = match.group(1).strip()
        label_match = re.match(r"(Theorem\s+\d+(?:\.\d+)?)", raw_theorem)
        label = label_match.group(1) if label_match else f"Theorem {idx}"
        theorems.append(
            {
                "id": str(idx),
                "label": label,
                "raw_text": raw_theorem,
                "dependencies": [],
            }
        )
    equation_matches = re.findall(
        r"\$\$(.+?)\$\$|\$(.+?)\$|\\\[(.+?)\\\]", raw_text, flags=re.S
    )
    equations = []
    seen = set()
    for idx, match in enumerate(equation_matches, start=1):
        latex = next((part for part in match if part), "").strip()
        if not latex or latex in seen:
            continue
        seen.add(latex)
        equations.append({"id": str(idx), "latex": latex, "description": ""})
    return {
        "introduction_text": introduction,
        "sections": sections,
        "theorems": theorems,
        "equations": equations,
    }


def detect_structure(raw_text: str, arxiv_id: str) -> dict[str, Any]:
    """Detect paper structure, sections, theorems, and equations from raw text."""
    truncated_text = raw_text[:10000]
    prompt = build_structure_prompt(truncated_text)
    try:
        response_text = _run_model("structure_detection", prompt, arxiv_id)
        parsed = json.loads(response_text)
        if not isinstance(parsed, dict):
            raise ValueError("Structure detection did not return JSON object")
        return parsed
    except Exception:
        return _heuristic_structure_detection(raw_text)


detect_structure_tool = tool()(detect_structure)
