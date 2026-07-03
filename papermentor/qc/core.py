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
