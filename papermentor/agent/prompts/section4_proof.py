def build_proof_prompt(
    theorem_text: str,
    theorem_label: str,
    running_summary: str,
    dependency_outputs: dict[str, str],
) -> str:
    dependency_block = ""
    if dependency_outputs:
        dependency_block = "DEPENDENCY OUTPUTS:\n"
        for dep, output in dependency_outputs.items():
            dependency_block += f"- {dep}: {output}\n"

    context_block = "CONTEXT:\n"
    if running_summary:
        context_block += f"Running summary:\n{running_summary}\n"
    if dependency_block:
        context_block += f"{dependency_block}\n"

    return f"""Section 4: Proof Deep Dive for {theorem_label}

{context_block}
What we're trying to show:
- State in plain English what the theorem/lemma/proposition claims.

Why the paper needs this:
- Explain the role of this result in the paper's overall argument.

ASSUMPTIONS:
- List each assumption, what it says in words, its formal statement, why it is needed, how restrictive it is, and an intuition or example.

PROOF WALKTHROUGH:
- Provide one paragraph sketch of the proof strategy.
- Then provide a step-by-step structure with:
  Step N title / Math / What we did / Why valid / Why done / Running status

INTUITION:
- Explain the main idea behind the proof in plain language.

CONCLUSION:
- Summarize the result in one sentence and explain what it unlocks for the paper.

RAW THEOREM TEXT:
{theorem_text}
"""
