def build_structure_prompt(raw_text: str) -> str:
    return f"""Paper structure detection

Analyze the following paper text and return only a JSON object with the keys:
- introduction_text: a short introduction summary extracted from the beginning of the document
- sections: a list of section objects, each with id, title, and raw_text
- theorems: a list of theorem objects, each with id, label, raw_text, and dependencies
- equations: a list of equation objects, each with id, latex, and description

The JSON must be machine-readable and contain only the object.

RAW_TEXT:
{raw_text}
"""
