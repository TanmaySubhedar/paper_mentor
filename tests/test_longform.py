from unittest.mock import patch

from papermentor.qc.core import QCResult, merge_qc_results
from papermentor.tools.generators import _apply_provider_truncation, _split_into_chunks
from papermentor.tools.longform import deepdive_proof_chunked, walkthrough_section_chunked


def _passing_qc(node: str = "x") -> QCResult:
    return QCResult(node=node, passed=True, score=1.0)


def test_split_into_chunks_short_text_single_chunk():
    assert _split_into_chunks("short proof", 100) == ["short proof"]


def test_split_into_chunks_respects_max_and_keeps_tail():
    paragraphs = [f"Paragraph {i} " + "x" * 80 for i in range(20)]
    text = "\n\n".join(paragraphs)
    chunks = _split_into_chunks(text, 500)
    assert len(chunks) > 1
    assert all(len(c) <= 500 for c in chunks)
    assert "Paragraph 19" in chunks[-1]  # tail is never dropped


def test_merge_qc_results_ands_passed_and_averages_score():
    merged = merge_qc_results(
        "theorem_1",
        [
            QCResult(node="a", passed=True, score=1.0),
            QCResult(node="b", passed=False, score=0.5, issues=["bad latex"]),
        ],
    )
    assert merged.node == "theorem_1"
    assert merged.passed is False
    assert merged.score == 0.75
    assert merged.issues == ["bad latex"]


@patch("papermentor.tools.longform.get_provider_limits", return_value={"chunk_chars": 300})
@patch("papermentor.tools.longform.run_with_qc")
def test_proof_chunked_covers_whole_proof(mock_run, _limits):
    chunk_inputs = []

    def record(gen, *args, **kwargs):
        chunk_inputs.append(args[1])
        return ("EXPLAINED", _passing_qc(kwargs.get("node", "")))

    mock_run.side_effect = record
    proof = "\n\n".join(f"Step {i}: " + "y" * 100 for i in range(10))
    output, qc = deepdive_proof_chunked(
        "Theorem 1", proof, "", {}, "2301.01234", "theorem_1"
    )
    assert mock_run.call_count > 1  # each chunk went through run_with_qc individually
    # the final step of the proof reached a generator call — nothing truncated away
    assert any("Step 9" in chunk for chunk in chunk_inputs)
    assert output.count("EXPLAINED") == mock_run.call_count
    assert qc.passed is True
    assert qc.node == "theorem_1"


@patch("papermentor.tools.longform.get_provider_limits", return_value={"chunk_chars": 300})
@patch("papermentor.tools.longform.run_with_qc")
def test_section_chunked_passes_running_context(mock_run, _limits):
    calls = []

    def record(gen, *args, **kwargs):
        calls.append(args)
        return ("part output", _passing_qc(kwargs.get("node", "")))

    mock_run.side_effect = record
    section = "\n\n".join(f"Para {i}: " + "z" * 100 for i in range(8))
    output, qc = walkthrough_section_chunked("Methods", section, "2301.01234", "section_2")
    assert mock_run.call_count > 1
    # later chunks receive context from earlier parts
    assert "Context from earlier parts" in calls[1][1]
    assert qc.passed is True


@patch("papermentor.tools.longform.run_with_qc")
def test_short_input_goes_through_single_qc_call(mock_run):
    mock_run.return_value = ("out", _passing_qc("theorem_1"))
    output, qc = deepdive_proof_chunked(
        "Lemma 2", "tiny proof", "", {}, "2301.01234", "theorem_1"
    )
    assert mock_run.call_count == 1
    assert output == "out"


def test_provider_truncation_default_is_no_truncation():
    long_text = "word " * 5000
    with patch(
        "papermentor.tools.generators.get_provider_limits",
        return_value={"truncate_chars": None, "chunk_chars": 12000},
    ):
        assert _apply_provider_truncation(long_text) == long_text


def test_provider_truncation_applies_when_configured():
    long_text = "word " * 5000
    with patch(
        "papermentor.tools.generators.get_provider_limits",
        return_value={"truncate_chars": 200, "chunk_chars": 4000},
    ):
        truncated = _apply_provider_truncation(long_text)
        assert len(truncated) < 300
        assert truncated.endswith("[... truncated ...]")
