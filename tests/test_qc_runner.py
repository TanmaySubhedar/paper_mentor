import dataclasses
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from papermentor.qc.core import QCResult, ValidationResult
from papermentor.qc.runner import MAX_RETRIES, handle_qc_outcome, run_with_qc


@contextmanager
def _no_repair():
    """Disable the Sprint 2 repair layer so tests can isolate the plain
    validate -> regenerate retry path from Sprint 1 in call-count terms."""
    with (
        patch(
            "papermentor.qc.runner.attempt_auto_repair",
            side_effect=lambda text: (text, False),
        ),
        patch("papermentor.qc.runner._still_broken_expressions", return_value=[]),
    ):
        yield


def _passing_result(node: str = "test") -> QCResult:
    return QCResult(
        node=node,
        passed=True,
        score=1.0,
        validator_results=[],
        issues=[],
    )


def _failing_result(node: str = "test") -> QCResult:
    return QCResult(
        node=node,
        passed=False,
        score=0.0,
        validator_results=[],
        issues=['Unbalanced braces in "$\\frac{x}$"'],
    )


# ---------------------------------------------------------------------------
# run_with_qc — call-count assertions
# ---------------------------------------------------------------------------

class TestRunWithQC:
    def test_passes_on_first_call_calls_generator_once(self):
        generator = MagicMock(return_value="valid output $x^2$")
        mock_manager = MagicMock()
        mock_manager.run.return_value = _passing_result()

        with patch("papermentor.qc.runner.qc_manager", mock_manager):
            output, result = run_with_qc(generator, "arg1", profile="default", node="test")

        assert generator.call_count == 1
        assert output == "valid output $x^2$"
        assert result.passed is True

    def test_fails_twice_passes_third_calls_generator_three_times(self):
        outputs = ["bad1", "bad2", "good $x^2$"]
        generator = MagicMock(side_effect=outputs)

        def _content_based_qc(profile, output, node=""):
            return _passing_result(node) if output.startswith("good") else _failing_result(node)

        mock_manager = MagicMock()
        mock_manager.run.side_effect = _content_based_qc

        with (
            patch("papermentor.qc.runner.qc_manager", mock_manager),
            patch("papermentor.qc.runner.check_budget", return_value={"status": "ok"}),
            _no_repair(),
        ):
            output, result = run_with_qc(generator, "arg1", profile="default", node="test")

        assert generator.call_count == 3
        assert output == "good $x^2$"
        assert result.passed is True

    def test_always_fails_returns_last_output(self):
        generator = MagicMock(return_value="always bad")
        mock_manager = MagicMock()
        mock_manager.run.return_value = _failing_result()

        with (
            patch("papermentor.qc.runner.qc_manager", mock_manager),
            patch("papermentor.qc.runner.check_budget", return_value={"status": "ok"}),
            _no_repair(),
        ):
            output, result = run_with_qc(generator, "arg1", profile="default", node="test")

        # 1 initial call + MAX_RETRIES retry calls
        assert generator.call_count == 1 + MAX_RETRIES
        assert result.passed is False

    def test_budget_hard_stop_before_first_retry_stops_immediately(self):
        # Generator fails on first call, budget is hard_stop → no retries fire
        generator = MagicMock(return_value="bad output")
        mock_manager = MagicMock()
        mock_manager.run.return_value = _failing_result()

        with (
            patch("papermentor.qc.runner.qc_manager", mock_manager),
            patch(
                "papermentor.qc.runner.check_budget",
                return_value={"status": "hard_stop"},
            ),
            _no_repair(),
        ):
            output, result = run_with_qc(generator, "arg1", profile="default", node="test")

        # Only the initial call fires; retry loop checks budget first and breaks
        assert generator.call_count == 1
        assert result.passed is False

    def test_budget_hard_stop_on_second_retry_stops_third(self):
        """Budget becomes hard_stop after 1st retry's regeneration — 2nd retry must not fire."""
        outputs = ["bad0", "bad1", "should_never_reach"]
        generator = MagicMock(side_effect=outputs)

        mock_manager = MagicMock()
        mock_manager.run.return_value = _failing_result()

        # Checked before Step 1 of attempt 0, then again before Step 3's
        # regeneration within attempt 0, then hard_stop at the top of attempt 1.
        budget_responses = [
            {"status": "ok"},
            {"status": "ok"},
            {"status": "hard_stop"},
        ]

        with (
            patch("papermentor.qc.runner.qc_manager", mock_manager),
            patch(
                "papermentor.qc.runner.check_budget",
                side_effect=budget_responses,
            ),
            _no_repair(),
        ):
            output, result = run_with_qc(generator, "arg1", profile="default", node="test")

        # initial + 1 retry = 2 calls; 2nd retry never fires
        assert generator.call_count == 2
        assert result.passed is False


# ---------------------------------------------------------------------------
# handle_qc_outcome
# ---------------------------------------------------------------------------

class TestHandleQcOutcome:
    def _make_state(self) -> dict:
        return {
            "qc_results": {},
            "needs_human_input": False,
            "human_input_reason": None,
        }

    def test_passing_result_does_not_set_human_input(self):
        state = self._make_state()
        handle_qc_outcome(state, "overview", _passing_result("overview"))
        assert state["needs_human_input"] is False
        assert state["human_input_reason"] is None
        assert "overview" in state["qc_results"]
        assert state["qc_results"]["overview"]["passed"] is True

    def test_failing_result_sets_human_input(self):
        state = self._make_state()
        handle_qc_outcome(state, "eq_glossary", _failing_result("eq_glossary"))
        assert state["needs_human_input"] is True
        assert "eq_glossary" in state["human_input_reason"]

    def test_multiple_failing_nodes_append_not_overwrite(self):
        state = self._make_state()
        handle_qc_outcome(state, "overview", _failing_result("overview"))
        handle_qc_outcome(state, "synthesis", _failing_result("synthesis"))
        reason = state["human_input_reason"]
        assert "overview" in reason
        assert "synthesis" in reason

    def test_qc_result_stored_as_plain_dict(self):
        state = self._make_state()
        handle_qc_outcome(state, "theorem_1", _failing_result("theorem_1"))
        stored = state["qc_results"]["theorem_1"]
        assert isinstance(stored, dict)
        assert "passed" in stored
        assert "score" in stored
        assert "issues" in stored
