"""Deterministic notation harvesting from extracted equations.

Heavy-math papers live and die by notation. Candidate symbols are harvested
from equation LaTeX with regexes — no LLM — so only the "meaning" column of
the symbol table needs a model.
"""

import re
from typing import Any

# Structural/formatting commands that are not "notation" a reader looks up.
_STRUCTURAL_COMMANDS = {
    "frac", "sqrt", "left", "right", "cdot", "cdots", "ldots", "dots",
    "times", "quad", "qquad", "text", "textrm", "mathrm", "operatorname",
    "begin", "end", "label", "nonumber", "notag", "tag", "limits",
    "log", "exp", "sin", "cos", "tan", "min", "max", "arg", "sup", "inf",
    "sum", "prod", "int", "lim", "to", "infty", ",", ";", "!", " ",
    "leq", "geq", "le", "ge", "neq", "ne", "approx", "sim", "equiv",
    "in", "notin", "subset", "subseteq", "cup", "cap", "setminus",
    "rightarrow", "leftarrow", "Rightarrow", "Leftarrow", "mapsto",
    "langle", "rangle", "lVert", "rVert", "vert", "Vert", "mid",
    "top", "bot", "prime", "dagger", "ast", "star", "circ",
    "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr",
    "displaystyle", "scriptstyle", "textstyle", "over", "atop",
    "hspace", "vspace", "phantom", "allowbreak", "newline", "\\",
}

# Wrapped symbols first (\mathcal{F}, \hat{x}, ...), then bare macros (\theta),
# then subscripted letters (x_t, F_{t}).
_WRAPPED_RE = re.compile(
    r"\\(?:mathcal|mathbb|mathbf|mathfrak|mathscr|boldsymbol|hat|tilde|bar|vec|widehat|widetilde)\{[^{}]{1,20}\}"
)
_MACRO_RE = re.compile(r"\\[a-zA-Z]+")
_SUBSCRIPTED_RE = re.compile(r"\b([A-Za-z])_(\{[^{}]{1,12}\}|[A-Za-z0-9])")


def _candidates_in(latex: str) -> set[str]:
    found: set[str] = set()
    masked = latex
    for match in _WRAPPED_RE.finditer(latex):
        found.add(match.group(0))
    masked = _WRAPPED_RE.sub(" ", masked)
    for match in _MACRO_RE.finditer(masked):
        name = match.group(0)[1:]
        if name not in _STRUCTURAL_COMMANDS:
            found.add(match.group(0))
    for match in _SUBSCRIPTED_RE.finditer(masked):
        found.add(match.group(0))
    return found


def harvest_symbols(
    equations: list[dict[str, Any]],
    sections: list[dict[str, Any]] | None = None,
    min_equations: int = 2,
    max_symbols: int = 40,
) -> list[dict[str, Any]]:
    """Harvest notation candidates from equations, most-used first.

    Each entry: {"symbol", "equation_count", "first_equation_id", "section"}.
    A symbol is kept when it appears in at least `min_equations` distinct
    equations (so one-off letters don't flood the table).
    """
    counts: dict[str, int] = {}
    first_eq: dict[str, str] = {}
    for equation in equations:
        latex = str(equation.get("latex") or "")
        eq_id = str(equation.get("id") or "?")
        for symbol in _candidates_in(latex):
            counts[symbol] = counts.get(symbol, 0) + 1
            first_eq.setdefault(symbol, eq_id)

    kept = [s for s, c in counts.items() if c >= min_equations]
    kept.sort(key=lambda s: (-counts[s], first_eq[s]))
    kept = kept[:max_symbols]

    results: list[dict[str, Any]] = []
    for symbol in kept:
        section_title = ""
        for section in sections or []:
            if symbol in (section.get("raw_text") or ""):
                section_title = section.get("title") or ""
                break
        results.append(
            {
                "symbol": symbol,
                "equation_count": counts[symbol],
                "first_equation_id": first_eq[symbol],
                "section": section_title,
            }
        )
    return results
