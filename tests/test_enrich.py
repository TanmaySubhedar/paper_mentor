from papermentor.tools.enrich import (
    add_wikilinks,
    blockquote_theorem_statement,
    build_reading_order,
    enrich_final_chunks,
)


def test_blockquote_statement_stops_at_proof():
    raw = "For all $t$, $f(t) \\le C/t$.\n\nProof.\nBy induction."
    block = blockquote_theorem_statement("Theorem 1", raw)
    assert block.startswith("> **Theorem 1 (verbatim from the paper).**")
    assert "$f(t) \\le C/t$" in block
    assert "By induction" not in block
    assert all(line.startswith(">") for line in block.splitlines())


def test_blockquote_statement_empty_input():
    assert blockquote_theorem_statement("Theorem 1", "") == ""


def test_add_wikilinks_first_mention_only():
    text = "We use gradient descent here. Later, gradient descent again."
    linked = add_wikilinks(text, ["gradient descent"])
    assert linked.count("[[gradient_descent|gradient descent]]") == 1
    assert linked.index("[[") < linked.index("Later")


def test_add_wikilinks_never_touches_math():
    text = "The rate $\\eta$ of gradient descent inside $x_{gradient descent}$ stays."
    linked = add_wikilinks(text, ["gradient descent"])
    # the math span is untouched; the prose mention is linked
    assert "$x_{gradient descent}$" in linked
    assert "[[gradient_descent|gradient descent]]" in linked


def test_add_wikilinks_prefers_longest_name():
    text = "We analyze stochastic gradient descent convergence."
    linked = add_wikilinks(text, ["gradient descent", "stochastic gradient descent"])
    assert "[[stochastic_gradient_descent|stochastic gradient descent]]" in linked


def test_build_reading_order_maps_concepts_to_sections():
    sections = [
        {"id": "1", "title": "Setup", "raw_text": "We assume convexity throughout."},
        {"id": "2", "title": "Rates", "raw_text": "Nothing relevant."},
    ]
    order = build_reading_order(sections, ["convexity"])
    assert "Suggested reading order" in order
    assert "**Setup**" in order
    assert "[[convexity|convexity]]" in order
    assert "Rates" not in order


def test_enrich_final_chunks_links_sections_and_appends_reading_order():
    chunks = {
        "overview": "overview text",
        "prerequisites": "prereq text",
        "section_1": "This uses convexity a lot.",
        "synthesis": "convexity everywhere",  # non-section chunks untouched
    }
    sections = [{"id": "1", "title": "Setup", "raw_text": "convexity"}]
    enriched = enrich_final_chunks(chunks, sections, ["convexity"])
    assert "[[convexity|convexity]]" in enriched["section_1"]
    assert "[[" not in enriched["synthesis"]
    assert "Suggested reading order" in enriched["prerequisites"]
    # original dict is not mutated
    assert "[[" not in chunks["section_1"]


def test_enrich_final_chunks_noop_without_concepts():
    chunks = {"section_1": "text"}
    assert enrich_final_chunks(chunks, [], []) == chunks
