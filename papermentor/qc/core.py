from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ValidationResult:
    passed: bool
    validator_name: str
    score: float  # 0.0–1.0
    issues: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class QCResult:
    node: str  # e.g. "overview", "theorem_1"
    passed: bool
    score: float  # 0.0–1.0
    validator_results: list[ValidationResult] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)  # flattened for convenience


class QCValidator(Protocol):
    name: str

    def validate(self, text: str) -> ValidationResult: ...


def merge_qc_results(node: str, results: list[QCResult]) -> QCResult:
    """Aggregate per-chunk QCResults into one node-level result.

    Used by chunk-and-stitch generation (tools.longform): passed is the AND
    of all chunks, score the average, issues/validator_results concatenated.
    """
    if not results:
        return QCResult(node=node, passed=True, score=1.0)
    return QCResult(
        node=node,
        passed=all(r.passed for r in results),
        score=sum(r.score for r in results) / len(results),
        validator_results=[vr for r in results for vr in r.validator_results],
        issues=[issue for r in results for issue in r.issues],
    )


class QCManager:
    def __init__(self, profiles: dict[str, list]):
        self._profiles = profiles

    def run(self, profile: str, output: str, node: str = "") -> QCResult:
        if profile not in self._profiles:
            raise KeyError(
                f"Unknown QC profile: {profile!r}. Available: {sorted(self._profiles)}"
            )
        validators = self._profiles[profile]
        results = [v.validate(output) for v in validators]
        issues = [issue for r in results for issue in r.issues]
        passed = all(r.passed for r in results)
        score = sum(r.score for r in results) / len(results) if results else 1.0
        return QCResult(
            node=node,
            passed=passed,
            score=score,
            validator_results=results,
            issues=issues,
        )
