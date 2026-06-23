def build_synthesis_prompt(all_chunks_summary: str) -> str:
    return f"""Sections 6 and 7: Synthesis and Reflection

Using the following summary of all completed chunks, write a coherent final synthesis for the paper.
Include:
- A concise recap of the key contributions
- How the technical pieces fit together
- The main proof or algorithmic insight
- Connections between theorems, sections, and prerequisites
- A short reflection on what a reader should take away

CHUNK SUMMARY:
{all_chunks_summary}
"""
