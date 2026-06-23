def build_overview_prompt(abstract: str, introduction_text: str) -> str:
    return f"""Section 1: Overview

Read the paper abstract and the provided introduction text. Summarize the paper for an intern with a strong basic ML foundation but not yet fluent in advanced theory.

Include:
- What problem the paper studies.
- Why the problem matters.
- Key technical contributions.
- A roadmap of the main sections and why each is needed.

ABSTRACT:
{abstract}

INTRODUCTION:
{introduction_text}
"""
