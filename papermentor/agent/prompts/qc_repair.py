def build_latex_repair_prompt(broken_expr: str, surrounding_context: str) -> str:
    """Prompt for targeted, single-expression LaTeX repair (no full-document context)."""
    return f"""The following LaTeX expression is malformed: {broken_expr}
Context it appeared in: ...{surrounding_context}...
Return ONLY the corrected LaTeX expression (including delimiters),
with no explanation, no markdown fencing, no surrounding text."""
