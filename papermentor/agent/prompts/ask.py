def build_ask_prompt(question: str, context_blocks: list[tuple[str, str]]) -> str:
    context = "\n\n".join(
        f"[chunk: {name}]\n{text}" for name, text in context_blocks
    )
    return f"""Interactive Q&A over a processed paper.

You are answering a specific question from a student working through this
paper. Ground your answer ONLY in the context chunks below — these were
generated from (and quote) the paper itself.

Rules:
- Cite the chunk(s) you drew each part of the answer from, inline, like
  (source: theorem_1) or (source: section_3).
- If the context does not contain enough information to answer, say so
  explicitly and suggest which part of the paper to read — do not invent
  an answer.
- Keep the teaching style: intuition before formalism, define symbols on
  first use, valid LaTeX ($...$ / $$...$$) for all math.

CONTEXT CHUNKS:
{context}

QUESTION:
{question}
"""
