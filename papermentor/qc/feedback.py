from papermentor.qc.core import QCResult

_FALLBACK = (
    "Your previous output did not pass quality checks. "
    "Please review and correct the content, keeping all other material the same."
)


def build_retry_feedback(qc_result: QCResult) -> str:
    """Convert QC issues into a short instruction block for the retry prompt.

    Validator-neutral: works for LaTeX structural checks (Feature 1) as well
    as semantic validators added in later features (proof coverage, symbol
    consistency, etc.) — the issue strings from each validator carry the
    specific detail; this function just formats them uniformly.
    """
    if not qc_result.issues:
        return _FALLBACK

    validators = {r.validator_name for r in qc_result.validator_results if not r.passed}
    validator_label = ", ".join(sorted(validators)) if validators else "quality check"

    issue_lines = "\n".join(f"- {issue}" for issue in qc_result.issues)
    return (
        f"Your previous output failed the following check(s): {validator_label}\n"
        f"{issue_lines}\n"
        "Please regenerate this section addressing the issues above, "
        "keeping all other content the same."
    )
