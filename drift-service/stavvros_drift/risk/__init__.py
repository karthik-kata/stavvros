"""Danger ranking. A scorer may only reorder or escalate findings: it never hides one or lowers severity."""
from .base import RiskScorer, apply_risk
from .rules import RuleRiskScorer

__all__ = ["RiskScorer", "RuleRiskScorer", "apply_risk"]
