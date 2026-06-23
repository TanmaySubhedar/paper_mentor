def build_glossary_prompt(equations_json: str) -> str:
    return f"""Section 5: Equation Glossary

The input is a JSON string containing equation metadata. For each equation, produce a glossary entry that includes:
- The equation statement in readable math-like text
- A plain-language explanation of each symbol
- What the equation means in the context of the paper
- Why it matters for the paper's technical argument

EQUATIONS JSON:
{equations_json}
"""
