from unittest.mock import MagicMock, patch

from papermentor.agent.graph import run_prerequisites_pipeline
from papermentor.qc.core import QCResult


def _make_state() -> dict:
    return {"qc_results": {}, "needs_human_input": False, "human_input_reason": None}


def _passing(node: str) -> QCResult:
    return QCResult(node=node, passed=True, score=1.0, validator_results=[], issues=[])


def _failing(node: str) -> QCResult:
    return QCResult(
        node=node, passed=False, score=0.0, validator_results=[], issues=["bad latex"]
    )


class TestRunPrerequisitesPipeline:
    def test_passing_concept_is_cached_via_save_concept(self):
        state = _make_state()
        with (
            patch("papermentor.agent.graph.lookup_concept", return_value=None),
            patch(
                "papermentor.agent.graph.run_with_qc",
                return_value=("concept markdown", _passing("prerequisite_gradient_descent")),
            ),
            patch("papermentor.agent.graph.save_concept") as mock_save,
        ):
            result = run_prerequisites_pipeline(state, ["gradient descent"], "context", "2301.01234")

        mock_save.assert_called_once_with("gradient descent", "concept markdown", "2301.01234")
        assert result == "concept markdown"
        assert state["qc_results"]["prerequisite_gradient_descent"]["passed"] is True

    def test_failing_concept_is_not_cached(self):
        state = _make_state()
        with (
            patch("papermentor.agent.graph.lookup_concept", return_value=None),
            patch(
                "papermentor.agent.graph.run_with_qc",
                return_value=("broken markdown", _failing("prerequisite_gradient_descent")),
            ),
            patch("papermentor.agent.graph.save_concept") as mock_save,
        ):
            result = run_prerequisites_pipeline(state, ["gradient descent"], "context", "2301.01234")

        mock_save.assert_not_called()
        assert result == "broken markdown"
        assert state["needs_human_input"] is True

    def test_cached_concept_skips_generation_and_qc(self):
        state = _make_state()
        with (
            patch("papermentor.agent.graph.lookup_concept", return_value="cached markdown"),
            patch("papermentor.agent.graph.run_with_qc") as mock_run_with_qc,
            patch("papermentor.agent.graph.save_concept") as mock_save,
        ):
            result = run_prerequisites_pipeline(state, ["gradient descent"], "context", "2301.01234")

        mock_run_with_qc.assert_not_called()
        mock_save.assert_not_called()
        assert result == "cached markdown"
        assert state["qc_results"] == {}

    def test_multiple_concepts_are_joined_in_order(self):
        state = _make_state()
        with (
            patch("papermentor.agent.graph.lookup_concept", return_value=None),
            patch(
                "papermentor.agent.graph.run_with_qc",
                side_effect=[
                    ("first concept", _passing("prerequisite_a")),
                    ("second concept", _passing("prerequisite_b")),
                ],
            ),
            patch("papermentor.agent.graph.save_concept"),
        ):
            result = run_prerequisites_pipeline(state, ["a", "b"], "context", "2301.01234")

        assert result == "first concept\n\nsecond concept"
