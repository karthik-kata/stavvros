"""The seam for danger scorers.

Tier 0 is `RuleRiskScorer`. A fast model (tier 1) can be added as another `RiskScorer`, injected through
`build_container(risk=...)` or `STAVVROS_RISK=module:Class`, once there are labelled decisions to test it on.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..extract.docs import Doc
from ..extract.python_ast import CodeIndex
from ..models import Finding, Risk

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


class RiskScorer(ABC):
    name: str = "scorer"

    @abstractmethod
    def score(self, finding: Finding, code: CodeIndex, docs: list[Doc]) -> Risk: ...


def apply_risk(scorer: RiskScorer, finding: Finding, code: CodeIndex, docs: list[Doc]) -> None:
    """Attach the score. `escalate_to` is honoured only when it raises severity."""
    risk = scorer.score(finding, code, docs)
    if risk.escalate_to and SEVERITY_ORDER[risk.escalate_to] < SEVERITY_ORDER[finding.severity]:
        finding.severity = risk.escalate_to
    else:
        risk.escalate_to = None
    finding.risk = risk
