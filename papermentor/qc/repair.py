import logging
from typing import Optional

import litellm

from papermentor.agent.prompts.qc_repair import build_latex_repair_prompt
from papermentor.config import get_model_config
from papermentor.qc.latex_utils import LatexExpr, extract_latex
from papermentor.qc.validators.latex import LatexValidator, check_expression
from papermentor.tools.budget_tracker import check_budget, record_token_usage
from papermentor.tools.llm_utils import call_llm_with_backoff

logger = logging.getLogger(__name__)

CONTEXT_RADIUS = 100


def auto_fix_latex(expr: LatexExpr) -> Optional[str]:
    """Attempt a deterministic, unambiguous fix for a broken LaTeX expression.

    Returns the fixed raw string, or None if no safe deterministic fix applies
    (including when the expression is already valid).
    """
    delimiter = "$$" if expr.is_display else "$"

    if not expr.raw.startswith(delimiter):
        return None

    closes_correctly = (
        expr.raw.endswith("$$")
        if expr.is_display
        else expr.raw.endswith("$") and not expr.raw.endswith("$$")
    )
    if not closes_correctly:
        return expr.raw + delimiter

    open_count = expr.content.count("{")
    close_count = expr.content.count("}")
    if open_count - close_count == 1:
        return f"{delimiter}{expr.content}}}{delimiter}"
    if open_count != close_count:
        # More than one unmatched brace, or an extra '}' — ambiguous, don't guess.
        return None

    stripped = expr.content.strip()
    if stripped and stripped != expr.content:
        return f"{delimiter}{stripped}{delimiter}"

    return None


def attempt_auto_repair(text: str) -> tuple[str, bool]:
    """Validate, apply deterministic fixes where possible, and revalidate.

    Replacements are applied back-to-front by offset so earlier spans don't
    shift as later-in-document fixes change the text length.
    """
    replacements: list[tuple[int, int, str]] = []
    for expr in extract_latex(text):
        if not check_expression(expr):
            continue
        fixed = auto_fix_latex(expr)
        if fixed is not None:
            replacements.append((expr.start, expr.end, fixed))

    patched = text
    for start, end, fixed in sorted(replacements, key=lambda r: r[0], reverse=True):
        patched = patched[:start] + fixed + patched[end:]

    fully_passed = LatexValidator().validate(patched).passed
    return patched, fully_passed


def _still_broken_expressions(text: str) -> list[LatexExpr]:
    return [expr for expr in extract_latex(text) if check_expression(expr)]


def _context_around(text: str, expr: LatexExpr, radius: int = CONTEXT_RADIUS) -> str:
    start = max(0, expr.start - radius)
    end = min(len(text), expr.end + radius)
    return text[start:end]


def _replace_span(text: str, expr: LatexExpr, replacement: str) -> str:
    return text[: expr.start] + replacement + text[expr.end :]


def _looks_like_latex(candidate: str) -> bool:
    if candidate.startswith("$$") and candidate.endswith("$$") and len(candidate) >= 4:
        return True
    if (
        candidate.startswith("$")
        and candidate.endswith("$")
        and not candidate.endswith("$$")
        and len(candidate) >= 2
    ):
        return True
    return False


def repair_latex_with_llm(
    broken_expr: LatexExpr, context: str, arxiv_id: str
) -> Optional[str]:
    """Ask the LLM to fix a single malformed LaTeX expression, in isolation."""
    budget = check_budget()
    if budget["status"] == "hard_stop":
        logger.warning(
            "Budget hard_stop — skipping LLM latex repair for %r", broken_expr.raw
        )
        return None

    cfg = get_model_config("latex_repair")
    model_id = cfg["litellm_id"]
    prompt = build_latex_repair_prompt(broken_expr.raw, context)

    try:
        response = call_llm_with_backoff(
            litellm.completion,
            model=model_id,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=cfg["max_tokens"],
            temperature=cfg.get("temperature", 0),
        )
    except Exception:
        logger.exception("LLM latex repair call failed for %r", broken_expr.raw)
        return None

    usage = getattr(response, "usage", None) or {}
    input_tokens = usage.get("prompt_tokens", 0)
    output_tokens = usage.get("completion_tokens", 0)
    record_token_usage("latex_repair", model_id, input_tokens, output_tokens, arxiv_id)

    content = (
        response.choices[0].message["content"]
        if hasattr(response, "choices")
        else str(response)
    )
    cleaned = content.strip().strip("`").strip()

    if not _looks_like_latex(cleaned):
        logger.warning(
            "LLM latex repair returned unusable output for %r: %r",
            broken_expr.raw,
            cleaned,
        )
        return None
    return cleaned
