from unittest.mock import MagicMock, patch

from papermentor.qc.core import QCResult
from papermentor.qc.latex_utils import extract_latex
from papermentor.qc.repair import (
    attempt_auto_repair,
    auto_fix_latex,
    repair_latex_with_llm,
)
from papermentor.qc.runner import run_with_qc


def _expr(text: str):
    exprs = extract_latex(text)
    assert len(exprs) == 1
    return exprs[0]


# ---------------------------------------------------------------------------
# auto_fix_latex — deterministic fixes
# ---------------------------------------------------------------------------


class TestAutoFixLatex:
    def test_missing_closing_delimiter_is_fixed(self):
        assert auto_fix_latex(_expr("$O(1/t)")) == "$O(1/t)$"

    def test_one_extra_open_brace_is_fixed(self):
        expr = _expr("$\\frac{x}{y$")
        assert auto_fix_latex(expr) == "$\\frac{x}{y}$"

    def test_ambiguous_incomplete_macro_returns_none(self):
        # Braces are balanced (1 open, 1 close) — \frac is missing its second
        # argument group, which is a semantic issue, not a fixable brace count.
        assert auto_fix_latex(_expr("$\\frac{x}$")) is None

    def test_extra_closing_brace_returns_none(self):
        expr = _expr("$x}$")
        assert auto_fix_latex(expr) is None

    def test_already_valid_returns_none(self):
        assert auto_fix_latex(_expr("$x^2$")) is None


# ---------------------------------------------------------------------------
# attempt_auto_repair — validate -> fix -> revalidate
# ---------------------------------------------------------------------------


class TestAttemptAutoRepair:
    def test_fixable_issue_is_patched_and_fully_passes(self):
        text = "Valid $x^2$ but broken $O(1/t)"
        patched, fully_passed = attempt_auto_repair(text)
        assert fully_passed is True
        assert patched == "Valid $x^2$ but broken $O(1/t)$"

    def test_unfixable_issue_leaves_text_unchanged_and_fails(self):
        # Two unmatched '{' — more than the single-brace case auto_fix_latex
        # will unambiguously repair — so no fix is attempted.
        text = "Ambiguous $x{{y$ here"
        patched, fully_passed = attempt_auto_repair(text)
        assert fully_passed is False
        assert patched == text

    def test_multiple_fixes_apply_without_corrupting_offsets(self):
        text = "First $x^2$ then $\\frac{a}{b$ and $y^2$ end"
        patched, fully_passed = attempt_auto_repair(text)
        assert fully_passed is True
        assert "$x^2$" in patched
        assert "$\\frac{a}{b}$" in patched
        assert "$y^2$" in patched


# ---------------------------------------------------------------------------
# repair_latex_with_llm
# ---------------------------------------------------------------------------


class _FakeResponse:
    def __init__(self, content: str):
        self.choices = [MagicMock(message={"content": content})]
        self.usage = {"prompt_tokens": 12, "completion_tokens": 4}


class TestRepairLatexWithLlm:
    def test_hard_stop_skips_llm_call_entirely(self):
        broken = _expr("$\\frac{x}$")
        with (
            patch("papermentor.qc.repair.check_budget", return_value={"status": "hard_stop"}),
            patch("papermentor.qc.repair.call_llm_with_backoff") as mock_call,
            patch("papermentor.qc.repair.record_token_usage") as mock_record,
        ):
            result = repair_latex_with_llm(broken, "context", "2301.01234")

        assert result is None
        mock_call.assert_not_called()
        mock_record.assert_not_called()

    def test_clean_response_is_returned_and_usage_recorded_once(self):
        broken = _expr("$\\frac{x}$")
        with (
            patch("papermentor.qc.repair.check_budget", return_value={"status": "ok"}),
            patch(
                "papermentor.qc.repair.call_llm_with_backoff",
                return_value=_FakeResponse("$\\frac{x}{y}$"),
            ),
            patch("papermentor.qc.repair.record_token_usage") as mock_record,
        ):
            result = repair_latex_with_llm(broken, "context", "2301.01234")

        assert result == "$\\frac{x}{y}$"
        mock_record.assert_called_once()
        assert mock_record.call_args.args[0] == "latex_repair"

    def test_unusable_response_returns_none(self):
        broken = _expr("$\\frac{x}$")
        with (
            patch("papermentor.qc.repair.check_budget", return_value={"status": "ok"}),
            patch(
                "papermentor.qc.repair.call_llm_with_backoff",
                return_value=_FakeResponse("Sure, here you go: x over y"),
            ),
            patch("papermentor.qc.repair.record_token_usage"),
        ):
            result = repair_latex_with_llm(broken, "context", "2301.01234")

        assert result is None


# ---------------------------------------------------------------------------
# run_with_qc — full escalation chain (validate -> auto-fix -> LLM-fix -> regen)
# ---------------------------------------------------------------------------


class TestRunWithQcEscalation:
    def test_auto_fixable_case_resolves_at_step_one_no_llm_calls(self):
        generator = MagicMock(return_value="broken $O(1/t)")

        with (
            patch("papermentor.qc.runner.check_budget", return_value={"status": "ok"}),
            patch("papermentor.qc.repair.call_llm_with_backoff") as mock_llm,
        ):
            output, result = run_with_qc(
                generator, "arg1", profile="default", node="test", arxiv_id="2301.01234"
            )

        assert output == "broken $O(1/t)$"
        assert result.passed is True
        assert generator.call_count == 1
        mock_llm.assert_not_called()

    def test_llm_repair_required_case_never_regenerates(self):
        generator = MagicMock(return_value="ambiguous $x{{y$ text")

        with (
            patch("papermentor.qc.runner.check_budget", return_value={"status": "ok"}),
            patch("papermentor.qc.repair.check_budget", return_value={"status": "ok"}),
            patch(
                "papermentor.qc.repair.call_llm_with_backoff",
                return_value=_FakeResponse("$x^2y$"),
            ),
            patch("papermentor.qc.repair.record_token_usage"),
        ):
            output, result = run_with_qc(
                generator, "arg1", profile="default", node="test", arxiv_id="2301.01234"
            )

        assert result.passed is True
        assert "$x^2y$" in output
        # Only the initial generation — regeneration (Step 3) never fires.
        assert generator.call_count == 1

    def test_fully_unfixable_case_exhausts_retries_and_escalates(self):
        generator = MagicMock(return_value="ambiguous $x{{y$ text")

        with (
            patch("papermentor.qc.runner.check_budget", return_value={"status": "ok"}),
            patch("papermentor.qc.repair.check_budget", return_value={"status": "ok"}),
            patch(
                "papermentor.qc.repair.call_llm_with_backoff",
                return_value=_FakeResponse("still not latex"),
            ),
            patch("papermentor.qc.repair.record_token_usage"),
        ):
            output, result = run_with_qc(
                generator, "arg1", profile="default", node="test", arxiv_id="2301.01234"
            )

        assert result.passed is False
        # 1 initial call + MAX_RETRIES regeneration attempts (Step 3 each time)
        from papermentor.qc.runner import MAX_RETRIES

        assert generator.call_count == 1 + MAX_RETRIES
