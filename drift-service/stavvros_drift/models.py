"""Data shapes shared by the extractors, the detector, the workflow and the API."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------- #
# Extracted facts
# --------------------------------------------------------------------------- #

FactKind = Literal[
    "route", "model", "enum", "constant", "publish", "subscribe", "http_call", "guard"
]


class CodeFact(BaseModel):
    """One thing the AST says is true about the code."""

    id: str
    kind: FactKind
    service: str
    file: str            # path relative to the codebase root
    line: int            # 1-based
    end_line: int
    name: str            # symbol name, route "POST /v2/refunds", topic, ...
    data: dict[str, Any] = Field(default_factory=dict)
    tokens: list[str] = Field(default_factory=list)  # lower-case words used for retrieval


ClaimKind = Literal["endpoint", "enum", "event_produced", "event_consumed", "rule"]


class DocClaim(BaseModel):
    """One checkable statement in a document."""

    id: str
    kind: ClaimKind
    doc_path: str
    line: int
    section: str
    text: str
    data: dict[str, Any] = Field(default_factory=dict)
    source: Literal["parser", "llm"] = "parser"


class DocInfo(BaseModel):
    path: str
    title: str
    kind: str
    owner: str
    owner_role: str = ""
    team: str
    services: list[str]


# --------------------------------------------------------------------------- #
# Findings
# --------------------------------------------------------------------------- #

Severity = Literal["critical", "high", "medium", "low"]
Category = Literal["contract", "behavior", "events", "coverage", "integration"]
FindingKind = Literal[
    "endpoint_changed",
    "endpoint_missing",
    "status_changed",
    "fields_changed",
    "enum_changed",
    "event_not_produced",
    "event_not_consumed",
    "rule_mismatch",
    "undocumented_route",
    "broken_call",
    "request_mismatch",
    "response_mismatch",
    "deprecated_call",
    "event_payload_mismatch",
    "event_no_publisher",
]


class Excerpt(BaseModel):
    path: str
    start_line: int
    highlight: list[int]
    lines: list[str]


class Person(BaseModel):
    id: str = ""        # stable id of the person who acted; empty for owners read from config
    name: str
    role: str = ""
    team: str = ""


class SideRef(BaseModel):
    """The doc side or the code side of a finding."""

    path: str
    line: int
    label: str          # doc title or "service · symbol"
    owner: Person
    excerpt: Excerpt


class Hunk(BaseModel):
    line: int
    remove: list[str]
    add: list[str]


class ProposedChange(BaseModel):
    target: Literal["doc", "code"]
    path: str
    hunks: list[Hunk]
    reviewer: Person
    notes: list[str] = Field(default_factory=list)
    creates_file: bool = False


class Detection(BaseModel):
    """How the finding was produced: shown under 'Details' in the UI."""

    engine: Literal["ast", "ast+llm"]
    rule: str
    confidence: float
    reasoning: str = ""
    fact_ids: list[str] = Field(default_factory=list)
    claim_id: Optional[str] = None
    llm_tasks: list[str] = Field(default_factory=list)


class Action(BaseModel):
    id: Literal["update_doc", "update_code", "dismiss"]
    label: str
    primary: bool = False


class RiskSignal(BaseModel):
    level: Literal["value", "function", "contract", "service", "dependents"]
    points: int
    reason: str


class Risk(BaseModel):
    """How dangerous a drift looks. Used to rank; never to hide."""

    score: int                      # 0-100
    tier: Literal["high", "elevated", "low"]
    reasons: list[str] = Field(default_factory=list)    # strongest first
    signals: list[RiskSignal] = Field(default_factory=list)
    scorer: str = "rules"
    escalate_to: Optional[Severity] = None


class Finding(BaseModel):
    id: str                      # stable fingerprint, survives rescans
    kind: FindingKind
    category: Category
    severity: Severity
    title: str                   # level 0: one line
    doc_value: str               # level 1: the two values side by side
    code_value: str
    impact: str                  # level 1: one sentence
    service: str
    doc: Optional[SideRef] = None
    code: Optional[SideRef] = None
    related: Optional[SideRef] = None   # e.g. the route a broken call should have used
    callers: list[str] = Field(default_factory=list)
    detection: Detection
    actions: list[Action]
    fixes: dict[str, Optional[ProposedChange]] = Field(default_factory=dict)  # by action id
    risk: Optional[Risk] = None


class VerifiedClaim(BaseModel):
    claim: DocClaim
    doc_title: str
    evidence: str
    engine: Literal["ast", "ast+llm"]


# --------------------------------------------------------------------------- #
# Workflow
# --------------------------------------------------------------------------- #

DriftState = Literal["open", "change_drafted", "in_review", "issue_open", "disputed", "resolved", "dismissed", "invalid"]
FlagReason = Literal["misread_doc", "misread_code", "no_conflict", "wrong_severity", "other"]


class TimelineEvent(BaseModel):
    at: str
    label: str
    detail: str = ""
    pending: bool = False
    actor_id: str = ""


class Dispute(BaseModel):
    """Someone says Stavvros got this one wrong."""

    reason: FlagReason
    comment: str = ""
    by: Person
    at: str
    prior_state: DriftState = "open"


class Assignment(BaseModel):
    """A lead asked someone to deal with this drift."""

    to: Person
    by: Person
    note: str = ""
    at: str


class Message(BaseModel):
    """Something in one person's inbox. Lives on the record, so a demo reset clears it."""

    id: str
    to: str                      # person_id
    by: Person
    kind: Literal["assigned", "review_requested", "approved", "returned"]
    note: str = ""
    at: str
    read: bool = False


class InboxItem(Message):
    drift_id: str
    title: str
    severity: Severity
    state: DriftState


class ViewerInfo(BaseModel):
    """A drift as it concerns the person asking. Computed per request, never stored."""

    relevant: bool
    involved: bool
    reason: str
    next_step: str
    allowed: list[str]
    assignees: list[Person] = Field(default_factory=list)   # who this person may delegate it to
    assigned_to_me: bool = False


class Issue(BaseModel):
    title: str
    team: str
    body: str


class DriftRecord(BaseModel):
    """A finding plus what people have done about it. What the API returns."""

    finding: Finding
    state: DriftState = "open"
    first_seen: str
    decision: Optional[str] = None
    decided_by: Optional[Person] = None
    reason: Optional[str] = None
    change: Optional[ProposedChange] = None
    issue: Optional[Issue] = None
    timeline: list[TimelineEvent] = Field(default_factory=list)
    dispute: Optional[Dispute] = None
    assignment: Optional[Assignment] = None
    messages: list[Message] = Field(default_factory=list)
    viewer: Optional[ViewerInfo] = None


class SourceView(BaseModel):
    side: Literal["doc", "code", "related"]
    kind: Literal["doc", "code"]
    path: str
    label: str
    line: int
    start: int
    end: int
    lines: list[str]
    hash: str
    editable: bool
    editor_url: str
    web_url: Optional[str] = None


class DriftListItem(BaseModel):
    """Level 0: what the inbox shows."""

    id: str
    title: str
    severity: Severity
    category: Category
    state: DriftState
    service: str
    doc_title: Optional[str]
    doc_value: str
    code_value: str
    engine: Literal["ast", "ast+llm"]
    first_seen: str
    team: str = ""
    risk: Optional[Risk] = None
    assigned_to: str = ""       # name of the person it was delegated to
    viewer: Optional[ViewerInfo] = None


class ScanReport(BaseModel):
    scanned_at: str
    duration_ms: int
    codebase: str
    llm_backend: str
    files_parsed: int
    docs_parsed: int
    facts: dict[str, int]
    claims: dict[str, int]
    llm_calls: dict[str, int]
    findings: dict[str, int]
    verified_claims: int
    warnings: list[str] = Field(default_factory=list)   # anything skipped or possibly stale


class RepoInfo(BaseModel):
    """A repository Stavvros watches. `source` is a folder on this machine ('path') or a git clone ('git')."""
    id: str
    name: str
    source: str
    location: str
    demo: bool = False
    added_at: str
    last_scanned: Optional[str] = None
    open_drifts: Optional[int] = None
    error: Optional[str] = None
