from papermentor.main import _select_ask_context


def _state():
    return {
        "completed_outputs": {
            "overview": "This paper proves convergence.",
            "theorem_1": "Deep dive on Lemma 3.2 bound.",
            "section_2": "Walkthrough of the analysis.",
            "synthesis": "Overall synthesis.",
            "symbol_table": "| Symbol | Meaning |",
        },
        "theorems": [
            {"id": "1", "label": "Lemma 3.2", "raw_text": "For all $t$: bound holds."},
        ],
        "sections": [
            {"id": "2", "title": "Convergence Analysis", "raw_text": "rates and bounds"},
        ],
        "unknown_prereq_concepts": [],
    }


def test_ask_context_always_includes_overview():
    blocks = dict(_select_ask_context(_state(), "什么"))  # no keyword overlap at all
    assert "overview" in blocks


def test_ask_context_matches_theorem_label():
    blocks = dict(_select_ask_context(_state(), "Why does Lemma 3.2 give the bound?"))
    assert "theorem_1" in blocks
    # theorem block carries the verbatim statement plus the explanation
    assert "For all $t$" in blocks["theorem_1"]
    assert "Deep dive" in blocks["theorem_1"]


def test_ask_context_matches_section_title():
    blocks = dict(_select_ask_context(_state(), "explain the convergence analysis"))
    assert "section_2" in blocks


def test_ask_context_falls_back_to_synthesis():
    blocks = dict(_select_ask_context(_state(), "zzz qqq www"))
    assert "synthesis" in blocks


def test_ask_context_respects_total_cap():
    state = _state()
    state["completed_outputs"]["section_2"] = "analysis " * 10000
    blocks = _select_ask_context(state, "explain the convergence analysis")
    assert sum(len(text) for _, text in blocks) <= 24000
