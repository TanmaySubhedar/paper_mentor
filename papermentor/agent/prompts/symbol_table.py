def build_symbol_table_prompt(symbols_json: str, paper_context: str) -> str:
    return f"""Notation Table

Below is a deterministically-harvested list of notation symbols from this
paper's equations, with how many equations each appears in, the first
equation it appears in, and (when known) the section where it is used.

Produce a markdown table with EXACTLY these columns:

| Symbol | Meaning | Where introduced |

Rules:
- Include EVERY symbol from the harvested list — do not drop rows.
- Symbol column: the symbol wrapped in inline math, e.g. $\\mathcal{{F}}_t$.
- Meaning column: one concise sentence saying what the symbol denotes in THIS
  paper, inferred from the context below. If the context is insufficient,
  write your best inference and mark it "(inferred)".
- Where introduced column: the section name if given, otherwise "Eq. (N)"
  using the first equation id.
- Output ONLY the table (with a "## Notation" heading above it), no other prose.

HARVESTED SYMBOLS (JSON):
{symbols_json}

PAPER CONTEXT:
{paper_context}
"""
