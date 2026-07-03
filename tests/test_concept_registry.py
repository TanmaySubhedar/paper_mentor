from papermentor.tools.concept_registry import slugify_concept


def test_slugify_concept_normalizes_spaces_case_and_hyphens():
    assert slugify_concept("Gradient Descent") == "gradient_descent"
    assert slugify_concept("PAC-learning") == "pac_learning"
    assert slugify_concept("  Union Bound  ") == "union_bound"
