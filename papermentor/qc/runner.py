import dataclasses
import logging
from typing import Any, Callable

from papermentor.qc.core import QCManager, QCResult
from papermentor.qc.feedback import build_retry_feedback
from papermentor.qc.profiles import QC_PROFILES
from papermentor.qc.repair import (
    _context_around,
    _replace_span,
    _still_broken_expressions,
    attempt_auto_repair,
    repair_latex_with_llm,
)
from papermentor.tools.budget_tracker import check_budget

logger = logging.getLogger(__name__)

MAX_RETRIES = 3

qc_manager = QCManager(profiles=QC_PROFILES)


def _inject_feedback_into_args(args: tuple, feedback: str) -> tuple:
    """Append QC feedback to the largest string arg (most likely to be content)."""
    new_args = list(args)
    best_idx: int | None = None
    best_len = -1
    for i, arg in enumerate(new_args):
        if isinstance(arg, str) and len(arg) > best_len:
            best_len = len(arg)
            best_idx = i
    if best_idx is not None:
        new_args[best_idx] = new_args[best_idx] + "\n\n" + feedback
    return tuple(new_args)


def run_with_qc(
    generator: Callable[..., str],
    *args: Any,
    profile: str = "default",
    node: str = "",
    arxiv_id: str = "",
    **kwargs: Any,
) -> tuple[str, QCResult]:
    """Run a generator through QC validation with budget-gated retries.

    On failure, escalates through: deterministic auto-fix -> targeted LLM
    repair of the still-broken expressions -> full node regeneration with QC
    feedback injected into the largest string arg. Stops early if the daily
    budget is exhausted. Returns (output, qc_result) — caller is responsible
    for persisting qc_result into state and setting needs_human_input if not
    passed.
    """
    output = generator(*args, **kwargs)
    qc_result = qc_manager.run(profile=profile, output=output, node=node)

    if qc_result.passed:
        return output, qc_result

    logger.warning(
        "QC failed for node %r (score=%.2f, issues=%d); will retry up to %d times",
        node,
        qc_result.score,
        len(qc_result.issues),
        MAX_RETRIES,
    )

    for attempt in range(MAX_RETRIES):
        budget = check_budget()
        if budget["status"] == "hard_stop":
            logger.warning(
                "Budget hard_stop reached during QC retry for node %r — aborting retries",
                node,
            )
            break

        # Step 1: deterministic repair (free, no LLM call).
        repaired_text, fully_passed = attempt_auto_repair(output)
        if fully_passed:
            output = repaired_text
            qc_result = qc_manager.run(profile=profile, output=output, node=node)
            logger.info(
                "QC auto-repaired node %r on attempt %d", node, attempt + 1
            )
            return output, qc_result

        # Step 2: targeted LLM repair of the still-broken expressions.
        # Applied back-to-front by offset so earlier spans don't shift.
        hard_stopped = False
        remaining = sorted(
            _still_broken_expressions(repaired_text), key=lambda e: e.start, reverse=True
        )
        for broken_expr in remaining:
            budget = check_budget()
            if budget["status"] == "hard_stop":
                hard_stopped = True
                break
            context = _context_around(repaired_text, broken_expr)
            fixed = repair_latex_with_llm(broken_expr, context, arxiv_id)
            if fixed:
                repaired_text = _replace_span(repaired_text, broken_expr, fixed)

        qc_result = qc_manager.run(profile=profile, output=repaired_text, node=node)
        if qc_result.passed:
            output = repaired_text
            logger.info(
                "QC LLM-repaired node %r on attempt %d", node, attempt + 1
            )
            return output, qc_result

        if hard_stopped:
            logger.warning(
                "Budget hard_stop reached during LLM repair for node %r — aborting retries",
                node,
            )
            output = repaired_text
            break

        # Step 3: fall back to full node regeneration with QC feedback.
        budget = check_budget()
        if budget["status"] == "hard_stop":
            logger.warning(
                "Budget hard_stop reached before regenerating node %r — aborting retries",
                node,
            )
            output = repaired_text
            break

        feedback = build_retry_feedback(qc_result)
        retry_args = _inject_feedback_into_args(args, feedback)
        logger.info("QC retry %d/%d for node %r", attempt + 1, MAX_RETRIES, node)
        output = generator(*retry_args, **kwargs)
        qc_result = qc_manager.run(profile=profile, output=output, node=node)

        if qc_result.passed:
            logger.info("QC passed on retry %d for node %r", attempt + 1, node)
            return output, qc_result

    logger.error(
        "QC exhausted retries for node %r — escalating to needs_human_input",
        node,
    )
    return output, qc_result


def handle_qc_outcome(state: dict, node: str, qc_result: QCResult) -> None:
    """Persist QC result into state and escalate if failed.

    Appends to human_input_reason rather than overwriting, so multiple
    failing nodes across one run all appear in the escalation message.
    """
    state["qc_results"][node] = dataclasses.asdict(qc_result)
    if not qc_result.passed:
        state["needs_human_input"] = True
        failed = [r.validator_name for r in qc_result.validator_results if not r.passed]
        checks = ", ".join(sorted(failed)) if failed else "qc"
        reason = f"QC [{checks}] failed for {node!r} after {MAX_RETRIES} retries"
        existing = state.get("human_input_reason") or ""
        state["human_input_reason"] = (existing + "; " + reason).strip("; ")
