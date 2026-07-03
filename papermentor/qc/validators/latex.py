import logging

from papermentor.qc.core import ValidationResult
from papermentor.qc.latex_utils import LatexExpr, extract_latex

logger = logging.getLogger(__name__)

try:
    from pylatexenc.latexwalker import LatexWalker, LatexWalkerParseError

    _PYLATEXENC_AVAILABLE = True
except ImportError:
    _PYLATEXENC_AVAILABLE = False
    logger.warning(
        "pylatexenc not installed — LaTeX parse check disabled. "
        "Install with: pip install pylatexenc"
    )


def check_expression(expr: LatexExpr) -> list[str]:
    """Return a list of issue strings for this expression. Empty means valid."""
    issues: list[str] = []

    # 1. Delimiter matching — unclosed expressions have raw that doesn't end with
    #    the matching closing delimiter.
    if expr.is_display:
        if not expr.raw.endswith("$$"):
            issues.append(f"Unclosed display math expression: {expr.raw!r}")
            return issues  # further checks on malformed delimiter are meaningless
    else:
        # Inline: raw starts with $ (not $$) and must end with $ (but not $$)
        if not (expr.raw.endswith("$") and not expr.raw.endswith("$$")):
            issues.append(f"Unclosed inline math expression: {expr.raw!r}")
            return issues

    # 2. Brace balance
    open_count = expr.content.count("{")
    close_count = expr.content.count("}")
    if open_count != close_count:
        issues.append(
            f"Unbalanced braces in {expr.raw!r}: "
            f"{open_count} opening vs {close_count} closing"
        )

    # 3. pylatexenc structural parse (only when braces balance — avoids
    #    duplicate errors for the same root cause)
    if not issues and _PYLATEXENC_AVAILABLE:
        try:
            walker = LatexWalker(expr.content)
            walker.get_latex_nodes()
        except LatexWalkerParseError as exc:
            issues.append(f"LaTeX parse error in {expr.raw!r}: {exc}")
        except Exception as exc:  # noqa: BLE001
            logger.debug("Unexpected error parsing %r: %s", expr.raw, exc)

    return issues


class LatexValidator:
    name = "latex_validity"

    def validate(self, text: str) -> ValidationResult:
        expressions = extract_latex(text)

        if not expressions:
            return ValidationResult(
                passed=True,
                validator_name=self.name,
                score=1.0,
                issues=[],
            )

        all_issues: list[str] = []
        passed_count = 0

        for expr in expressions:
            expr_issues = check_expression(expr)
            if expr_issues:
                all_issues.extend(expr_issues)
            else:
                passed_count += 1

        total = len(expressions)
        score = passed_count / total
        return ValidationResult(
            passed=score == 1.0,
            validator_name=self.name,
            score=score,
            issues=all_issues,
        )
