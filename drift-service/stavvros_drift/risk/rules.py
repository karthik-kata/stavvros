"""Tier 0: explainable rules, scored from the smallest unit outwards:
line/value, then function, then route or contract, then service, then the services that depend on it."""
from __future__ import annotations

import re

from ..extract.docs import Doc
from ..extract.python_ast import CodeIndex, tokenize
from ..models import Finding, Risk, RiskSignal
from .base import RiskScorer

SENSITIVE = (
    ("access control", {"auth", "login", "password", "token", "admin", "impersonate", "role", "session", "permission"}, 20),
    ("money", {"payment", "payments", "refund", "refunds", "charge", "charges", "price", "amount", "cents", "billing"}, 15),
    ("personal data", {"email", "address", "phone", "customer", "profile"}, 8),
)
KIND_WEIGHT = {
    "broken_call": 35, "endpoint_changed": 22, "endpoint_missing": 20, "rule_mismatch": 20, "fields_changed": 14,
    "status_changed": 14, "event_not_consumed": 16, "event_not_produced": 16, "enum_changed": 12, "undocumented_route": 8,
    "request_mismatch": 30, "response_mismatch": 24, "event_payload_mismatch": 24, "event_no_publisher": 14, "deprecated_call": 10,
}


class RuleRiskScorer(RiskScorer):
    name = "rules"

    def score(self, finding: Finding, code: CodeIndex, docs: list[Doc]) -> Risk:
        signals: list[RiskSignal] = []

        def add(level: str, points: int, reason: str) -> None:
            signals.append(RiskSignal(level=level, points=points, reason=reason))

        # line / value
        a, b = (re.search(r"\d+(?:\.\d+)?", v.replace(",", "")) for v in (finding.doc_value, finding.code_value))
        if finding.kind == "rule_mismatch" and a and b:
            lo, hi = sorted((float(a.group()), float(b.group())))
            if lo and hi / lo >= 1.5:
                add("value", 8, f"The values differ widely: {finding.doc_value} against {finding.code_value}")
        if finding.kind == "rule_mismatch" and finding.doc_value.lower() != finding.code_value.lower() and not (a and b):
            add("value", 6, "The behaviour is the opposite of, or missing from, what is written")

        # function
        if any(c.startswith("enforced in ") for c in finding.callers):
            add("function", 8, "The code enforces this value on live requests")

        # route or contract
        add("contract", KIND_WEIGHT.get(finding.kind, 10), {
            "broken_call": "A live call goes to a route that does not exist",
            "undocumented_route": "A route is exposed without documentation",
            "request_mismatch": "A call does not send what the other service expects",
            "response_mismatch": "A caller reads something the response does not have",
            "deprecated_call": "A call depends on a route marked for removal",
            "event_payload_mismatch": "A listener reads something the event does not carry",
            "event_no_publisher": "A listener waits for an event nothing sends",
        }.get(finding.kind, "A documented contract or rule no longer holds"))
        callers = [c for c in finding.callers if not c.startswith(("enforced in ", "published by "))]
        if callers and finding.category != "integration" and finding.kind not in ("event_payload_mismatch", "event_no_publisher"):
            add("contract", min(18, 9 * len(callers)), f"{len(callers)} caller{'s' if len(callers) > 1 else ''} depend on it")
        doc = next((d for d in docs if finding.doc and d.info.path == finding.doc.path), None)
        if doc and doc.info.kind in ("policy", "prd") and finding.kind != "undocumented_route":
            add("contract", 12, f"Contradicts a {'policy' if doc.info.kind == 'policy' else 'product requirement'}")

        # service
        text = [finding.service, finding.doc_value, finding.code_value, finding.code.label if finding.code else ""]
        words = set(tokenize(*text))
        for label, vocabulary, points in SENSITIVE:
            if words & vocabulary:
                add("service", points, f"Touches {label}")
                break

        # dependents
        users = {c.service for c in code.of("http_call") if c.data["target_service"] == finding.service and c.service != finding.service}
        published = {p.data["topic"] for p in code.of("publish", finding.service)}
        users |= {s.service for s in code.of("subscribe") if s.data["topic"] in published and s.service != finding.service}
        if users:
            add("dependents", min(15, 6 * len(users)), f"{', '.join(sorted(users))} depend{'s' if len(users) == 1 else ''} on {finding.service}")

        score = min(100, sum(s.points for s in signals))
        tier = "high" if score >= 55 else "elevated" if score >= 35 else "low"
        ranked = sorted(signals, key=lambda s: -s.points)
        return Risk(score=score, tier=tier, reasons=[s.reason for s in ranked], signals=ranked, scorer=self.name)
