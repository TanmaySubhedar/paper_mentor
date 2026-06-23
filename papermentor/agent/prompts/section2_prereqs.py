def build_prereq_prompt(concept_name: str, paper_context: str) -> str:
    return f"""Section 2: Prerequisite concept explanation

For the unknown concept '{concept_name}', explain it clearly for an intern who knows basic ML but may not know this concept. Use the paper context to connect the concept to why it matters in this work.

Format:
- Definition in plain language
- Formal definition or statement
- Why this matters for the paper
- A simple example or intuition
- How the concept connects to the rest of the paper

PAPER CONTEXT:
{paper_context}
"""
