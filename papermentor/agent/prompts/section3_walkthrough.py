def build_walkthrough_prompt(section_title: str, section_text: str) -> str:
    return f"""Section 3: Walkthrough for {section_title}

Read the following section text and produce a lecture-style walkthrough that explains:
- The main idea of the section
- The key technical steps in order
- Why each step is taken
- How the section connects to the larger paper goals

SECTION TEXT:
{section_text}
"""
