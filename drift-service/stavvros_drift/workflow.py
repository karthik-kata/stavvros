"""What people do about drift: decide, draft a change, send it, merge it, dismiss, or say it is wrong.

State lives in a store keyed by finding fingerprint, so decisions survive rescans.
Approving a change writes it into the scanned codebase and rescans, so a fixed drift
disappears because the docs and code really agree again.
Who may do what is decided by `permissions.py`; every action records the acting person.
"""
from __future__ import annotations

import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from . import sources
from .detect.engine import Detector, ScanResult
from .extract.docs import parse_doc
from .identity import Principal
from .models import (Assignment, Dispute, DriftListItem, DriftRecord, InboxItem, Issue, Message, Person, ProposedChange,
                     SourceView, TimelineEvent)
from .people import directory
from .permissions import allowed, assignable, can_see, viewer_info, visible_services
from .store import JsonStore, StateStore

ACTIVE = ("open", "change_drafted", "in_review", "issue_open", "disputed")
CONFIG_FILE = "stavvros.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class WorkflowError(ValueError):
    pass


class NotAllowed(WorkflowError):
    pass


class Workflow:
    def __init__(self, root: Path, cfg: dict[str, Any], detector: Detector, data_dir: Path, current_user: Person,
                 store: Optional[StateStore] = None, keep_pristine: bool = True) -> None:
        self.root, self.cfg, self.detector, self.data_dir, self.user = root, cfg, detector, data_dir, current_user
        self.store: StateStore = store or JsonStore(data_dir / "state.json")
        self.keep_pristine = keep_pristine
        self.pristine = data_dir / "pristine"
        self.lock = threading.RLock()
        self.records: dict[str, DriftRecord] = {}
        self.last: Optional[ScanResult] = None
        self.notices: list[str] = []            # warnings from outside the scan, e.g. a failed git pull
        data_dir.mkdir(parents=True, exist_ok=True)
        if keep_pristine and not self.pristine.exists():
            shutil.copytree(root, self.pristine, ignore=shutil.ignore_patterns("__pycache__", ".git"))
        self.records = self.store.load()

    # -- people ------------------------------------------------------------
    @property
    def people(self) -> list[Principal]:
        return directory(self.cfg)

    @property
    def default_principal(self) -> Principal:
        """Used when a request names nobody (scripts, tests): the configured user, unrestricted."""
        return Principal(person_id="default", name=self.user.name, role="admin", title=self.user.role, team=self.user.team)

    def calls(self) -> dict[str, set[str]]:
        out: dict[str, set[str]] = {}
        for c in self.ensure_scanned().code.of("http_call"):
            if c.data["target_service"] != c.service:
                out.setdefault(c.service, set()).add(c.data["target_service"])
        return out

    # ------------------------------------------------------------------ #
    def _save(self) -> None:
        self.store.save(self.records)

    def scan(self) -> ScanResult:
        with self.lock:
            res = self.detector.scan(self.root, self.cfg)
            res.report.warnings = self.notices + res.report.warnings
            seen = set()
            for f in res.findings:
                seen.add(f.id)
                rec = self.records.get(f.id)
                if rec is None or rec.state == "resolved":
                    # New, or came back after being fixed.
                    rec = DriftRecord(finding=f, first_seen=_now(), timeline=[TimelineEvent(at=_now(), label="Detected", detail=f.detection.rule)])
                    self.records[f.id] = rec
                    continue
                changed = (rec.finding.doc_value, rec.finding.code_value) != (f.doc_value, f.code_value)
                rec.finding = f
                if rec.state == "invalid" and changed:
                    rec.state, rec.dispute = "open", None
                    rec.timeline.append(TimelineEvent(at=_now(), label="Reopened", detail="The values changed since this was marked wrong"))
            incomplete = res.code.incomplete
            for fid, rec in self.records.items():
                if fid in seen or rec.state not in ACTIVE:
                    continue
                f = rec.finding
                if f.service in incomplete or (f.doc and f.doc.path in res.incomplete_docs):
                    continue        # missing because it was not checked, which is not the same as fixed
                rec.state, rec.dispute = "resolved", None
                rec.timeline = [e for e in rec.timeline if not e.pending]
                rec.timeline.append(TimelineEvent(at=_now(), label="No longer detected", detail="Docs and code agree after the latest scan"))
            self.last = res
            self.store.save_report(res.report)
            self._save()
            return res

    def ensure_scanned(self) -> ScanResult:
        return self.last or self.scan()

    # ------------------------------------------------------------------ #
    def view(self, rec: DriftRecord, who: Optional[Principal] = None) -> DriftRecord:
        """The record as one person sees it. Inbox messages stay out of it."""
        who = who or self.default_principal
        return rec.model_copy(update={"viewer": viewer_info(rec, who, self.calls(), self.people), "messages": []})

    def get_for(self, fid: str, who: Principal) -> DriftRecord:
        rec = self.get(fid)
        if not can_see(rec, who, self.calls()):
            raise NotAllowed(f"This drift is outside what {who.name} can see.")
        return rec

    def services_of(self, who: Principal) -> Optional[set[str]]:
        owned: dict[str, set[str]] = {}
        for d in self.ensure_scanned().docs:
            owned.setdefault(d.info.owner, set()).update(d.info.services)
        return visible_services(who, self.cfg["services"], owned)

    def list(self, who: Optional[Principal] = None) -> list[DriftListItem]:
        self.ensure_scanned()
        who, calls = who or self.default_principal, self.calls()
        order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        items = []
        for r in self.records.values():
            if not can_see(r, who, calls):
                continue
            f = r.finding
            owner = f.code.owner if f.code else (f.doc.owner if f.doc else None)
            items.append(DriftListItem(
                id=f.id, title=f.title, severity=f.severity, category=f.category, state=r.state,
                service=f.service, doc_title=f.doc.label if f.doc else None,
                doc_value=f.doc_value, code_value=f.code_value, engine=f.detection.engine, first_seen=r.first_seen,
                team=self.cfg["services"].get(f.service, {}).get("team", "") or (owner.team if owner else ""),
                risk=f.risk, viewer=viewer_info(r, who, calls),
                assigned_to=r.assignment.to.name if r.assignment else "",
            ))
        return sorted(items, key=lambda i: (order[i.severity], -(i.risk.score if i.risk else 0), i.title))

    def get(self, fid: str) -> DriftRecord:
        self.ensure_scanned()
        rec = self.records.get(fid)
        if not rec:
            raise KeyError(fid)
        return rec

    # ------------------------------------------------------------------ #
    def _require(self, rec: DriftRecord, who: Principal, action: str, doing: str) -> None:
        if action not in allowed(rec, who, self.calls()):
            raise NotAllowed(f"{who.name} cannot {doing} this drift.")
        for m in rec.messages:      # acting on a drift answers whatever you were sent about it
            if m.to == who.person_id:
                m.read = True

    @staticmethod
    def _person(who: Principal) -> Person:
        return Person(id=who.person_id, name=who.name, role=who.title, team=who.team)

    @staticmethod
    def _event(who: Principal, label: str, detail: str = "") -> TimelineEvent:
        return TimelineEvent(at=_now(), label=label, detail=detail, actor_id=who.person_id)

    def decide(self, fid: str, action: str, reason: Optional[str] = None, who: Optional[Principal] = None) -> DriftRecord:
        who = who or self.default_principal
        with self.lock:
            rec = self.get(fid)
            if rec.state not in ("open", "change_drafted"):
                raise WorkflowError(f"This drift is {rec.state.replace('_', ' ')}; reopen it first.")
            f = rec.finding
            if action not in {a.id for a in f.actions}:
                raise WorkflowError(f"{action} is not available for this drift")
            self._require(rec, who, action, "make that decision on")
            if action == "dismiss" and not (reason or "").strip():
                raise WorkflowError("Give a reason so the next person knows why")
            change = f.fixes.get(action)
            if action == "update_doc" and not change:
                raise WorkflowError("No doc fix could be drafted. Edit the doc under Evidence instead.")
            rec.decision, rec.decided_by, rec.reason = action, self._person(who), reason
            if action == "dismiss":
                rec.state = "dismissed"
                rec.timeline.append(self._event(who, f"Dismissed by {who.name}", reason or ""))
            elif change:
                rec.change = change.model_copy(deep=True)
                rec.state = "change_drafted"
                rec.timeline.append(self._event(who, f"Triaged by {who.name}",
                                                "The code is right; the doc needs updating" if action == "update_doc" else "The doc is right; the code needs fixing"))
            else:
                owner = f.code.owner if f.code else self.user
                rec.issue = Issue(
                    title=f"{f.title} ({f.service})", team=owner.team,
                    body=(f"The doc is correct and the code has drifted.\n\nDoc says: {f.doc_value}\nCode does: {f.code_value}\n\n{f.detection.reasoning}"
                          if f.doc else f"{f.impact}\n\n{f.detection.reasoning}\n\nWhere: {f.code.path}:{f.code.line}"),
                )
                rec.state = "issue_open"
                (self.data_dir / "issues").mkdir(exist_ok=True)
                (self.data_dir / "issues" / f"{fid}.md").write_text(f"# {rec.issue.title}\n\nTeam: {rec.issue.team}\n\n{rec.issue.body}\n")
                rec.timeline += [
                    self._event(who, f"Triaged by {who.name}", "The doc is right; the code needs fixing"),
                    TimelineEvent(at=_now(), label=f"Issue opened for {owner.team}"),
                    TimelineEvent(at=_now(), label="Code fixed", detail=f"Waiting on {owner.team}", pending=True),
                ]
            self._save()
            return rec

    # -- delegation and the inbox -------------------------------------------
    def assign(self, fid: str, person_id: str, note: str = "", who: Optional[Principal] = None) -> DriftRecord:
        who = who or self.default_principal
        with self.lock:
            rec = self.get(fid)
            self._require(rec, who, "assign", "delegate")
            target = next((p for p in assignable(rec, who, self.people) if p.person_id == person_id), None)
            if not target:
                raise NotAllowed(f"{who.name} can only delegate to developers on their own team.")
            rec.assignment = Assignment(to=self._person(target), by=self._person(who), note=note.strip(), at=_now())
            self._tell(rec, target.person_id, "assigned", who, note.strip())
            rec.timeline.append(self._event(who, f"{who.name} asked {target.name}", note.strip()))
            self._save()
            return rec

    def _tell(self, rec: DriftRecord, to: str, kind: str, who: Principal, note: str = "") -> None:
        if to and to != who.person_id:
            rec.messages.append(Message(id=uuid.uuid4().hex[:12], to=to, by=self._person(who), kind=kind, note=note, at=_now()))

    def _id_of(self, name: str) -> str:
        return next((p.person_id for p in self.people if p.name == name), "")

    def inbox(self, who: Principal) -> list[InboxItem]:
        self.ensure_scanned()
        items = [InboxItem(**m.model_dump(), drift_id=r.finding.id, title=r.finding.title, severity=r.finding.severity, state=r.state)
                 for r in self.records.values() for m in r.messages if m.to == who.person_id]
        return sorted(items, key=lambda i: i.at, reverse=True)

    def mark_read(self, who: Principal, drift_id: str) -> None:
        with self.lock:
            for m in self.get(drift_id).messages:
                if m.to == who.person_id:
                    m.read = True
            self._save()

    # -- editing the sources ------------------------------------------------
    def sources(self, fid: str, who: Optional[Principal] = None) -> list[SourceView]:
        rec = self.get(fid)
        return sources.views(self.root, rec, allowed(rec, who or self.default_principal, self.calls()))

    def edit(self, fid: str, path: str, start: int, end: int, lines: list[str], base_hash: str,
             who: Optional[Principal] = None) -> DriftRecord:
        """A hand-written change. It becomes a draft and goes through the same review as a suggested one."""
        who = who or self.default_principal
        with self.lock:
            rec = self.get(fid)
            if rec.state not in ("open", "change_drafted"):
                raise WorkflowError(f"This drift is {rec.state.replace('_', ' ')}; reopen it first.")
            kind, change = sources.propose(self.root, rec, path, start, end, lines, base_hash)
            self._require(rec, who, f"edit_{kind}", f"edit the {kind} behind")
            rec.change, rec.state = change, "change_drafted"
            rec.decision, rec.decided_by, rec.reason = f"update_{kind}", self._person(who), None
            rec.timeline.append(self._event(who, f"Edited by {who.name}", path))
            self._save()
            return rec

    # -- review --------------------------------------------------------------
    def send(self, fid: str, edited: Optional[dict[int, list[str]]] = None, who: Optional[Principal] = None) -> DriftRecord:
        who = who or self.default_principal
        with self.lock:
            rec = self.get(fid)
            if rec.state != "change_drafted" or not rec.change:
                raise WorkflowError("Choose how to fix this drift first")
            self._require(rec, who, "send", "send a fix for")
            if edited:
                for h in rec.change.hunks:
                    if h.line in edited:
                        h.add = edited[h.line]
            rec.state = "in_review"
            self._tell(rec, self._id_of(rec.change.reviewer.name), "review_requested", who)
            rec.timeline = [e for e in rec.timeline if not e.pending]
            rec.timeline += [
                self._event(who, f"Sent to {rec.change.reviewer.name} for review", rec.change.path),
                TimelineEvent(at=_now(), label="Merged", detail=f"Waiting on {rec.change.reviewer.name}", pending=True),
            ]
            (self.data_dir / "changes").mkdir(exist_ok=True)
            (self.data_dir / "changes" / f"{fid}.diff").write_text(_as_diff(rec.change))
            self._save()
            return rec

    def approve(self, fid: str, who: Optional[Principal] = None) -> DriftRecord:
        """Stand-in for the reviewer merging the change: write it to disk and rescan."""
        who = who or self.default_principal
        with self.lock:
            rec = self.get(fid)
            if rec.state != "in_review" or not rec.change:
                raise WorkflowError("Only a change that is in review can be approved")
            self._require(rec, who, "approve", "approve the fix for")
            self._apply(rec.change)
            asked = {e.actor_id for e in rec.timeline if e.label.startswith("Sent to ")}
            if rec.assignment:
                asked |= {rec.assignment.to.id}
            for person_id in asked:
                self._tell(rec, person_id, "approved", who)
            approver = rec.change.reviewer.name if who.role == "admin" else who.name
            rec.timeline = [e for e in rec.timeline if not e.pending]
            rec.timeline.append(self._event(who, f"Approved by {approver} and merged", rec.change.path))
            rec.state = "resolved"
            self._save()
            self.scan()
            rec = self.records[fid]
            if rec.state != "resolved":
                rec.timeline.append(TimelineEvent(at=_now(), label="Still detected", detail="The merged change did not settle this drift"))
                self._save()
            return rec

    def reopen(self, fid: str, who: Optional[Principal] = None) -> DriftRecord:
        who = who or self.default_principal
        with self.lock:
            rec = self.get(fid)
            if rec.state == "resolved":
                raise WorkflowError("This drift was fixed in the files. Use Reset demo to undo merged changes.")
            if rec.state in ("disputed", "invalid"):
                raise WorkflowError("This drift was reported as wrong. Confirm or reject the report instead.")
            self._require(rec, who, "reopen", "reopen")
            if rec.state == "in_review":
                for person_id in {e.actor_id for e in rec.timeline if e.label.startswith("Sent to ")}:
                    self._tell(rec, person_id, "returned", who)
            rec.state, rec.decision, rec.decided_by, rec.reason, rec.change, rec.issue = "open", None, None, None, None, None
            rec.timeline = [rec.timeline[0], self._event(who, f"Reopened by {who.name}")]
            self._save()
            return rec

    # -- "this is wrong" -----------------------------------------------------
    def flag(self, fid: str, reason: str, comment: str = "", source: str = "drift", who: Optional[Principal] = None) -> DriftRecord:
        who = who or self.default_principal
        with self.lock:
            rec = self.get(fid)
            self._require(rec, who, "flag", "report")
            upholds = "resolve_dispute" in allowed(rec.model_copy(update={"state": "disputed"}), who, self.calls())
            self._record_flag(who, source, fid, reason, comment, rec)
            detail = f"{reason.replace('_', ' ')}{': ' + comment if comment else ''}"
            if rec.state != "disputed":
                rec.dispute = Dispute(reason=reason, comment=comment, by=self._person(who), at=_now(), prior_state=rec.state)
            rec.state = "invalid" if upholds else "disputed"
            rec.timeline.append(self._event(who, f"{'Marked wrong' if upholds else 'Reported as wrong'} by {who.name}", detail))
            self._save()
            return rec

    def resolve_dispute(self, fid: str, uphold: bool, who: Optional[Principal] = None) -> DriftRecord:
        """uphold=True: Stavvros was wrong, close it. False: the finding stands, put it back."""
        who = who or self.default_principal
        with self.lock:
            rec = self.get(fid)
            if rec.state not in ("disputed", "invalid"):
                raise WorkflowError("Nobody has reported this drift as wrong")
            if rec.state == "invalid" and uphold:
                raise WorkflowError("This is already marked wrong")
            self._require(rec, who, "resolve_dispute", "settle the report on")
            if uphold:
                rec.state = "invalid"
                rec.timeline.append(self._event(who, f"Report confirmed by {who.name}", "Stavvros got this wrong"))
            else:
                rec.state = rec.dispute.prior_state if rec.dispute else "open"
                rec.dispute = None
                rec.timeline.append(self._event(who, f"Report rejected by {who.name}", "The drift stands"))
            self.store.add_entry({"type": "verdict", "at": _now(), "by": who.person_id, "target_id": fid, "upheld": uphold})
            self._save()
            return rec

    def flag_claim(self, claim_id: str, reason: str, comment: str = "", who: Optional[Principal] = None) -> None:
        who = who or self.default_principal
        match = next((v for v in self.ensure_scanned().verified if v.claim.id == claim_id), None)
        if not match:
            raise KeyError(claim_id)
        with self.lock:
            self._record_flag(who, "match", claim_id, reason, comment, None,
                              {"claim": match.claim.text, "doc": match.claim.doc_path, "line": match.claim.line, "evidence": match.evidence})

    def _record_flag(self, who: Principal, source: str, target: str, reason: str, comment: str,
                     rec: Optional[DriftRecord], snapshot: Optional[dict] = None) -> None:
        self.store.add_entry({"type": "flag", "id": uuid.uuid4().hex[:12], "at": _now(), "by": who.person_id, "role": who.role,
                              "source": source, "target_id": target, "reason": reason, "comment": comment,
                              "snapshot": snapshot if rec is None else _signals(rec)})

    def flagged_claims(self) -> list[str]:
        return sorted({e["target_id"] for e in self.store.entries() if e["type"] == "flag" and e["source"] == "match"})

    def labels(self) -> dict[str, Any]:
        """Everything people have said about findings: the seed of an accuracy set and of training labels."""
        entries = self.store.entries()
        return {
            "flags": [e for e in entries if e["type"] == "flag"],
            "verdicts": [e for e in entries if e["type"] == "verdict"],
            "decisions": [{"target_id": r.finding.id, "state": r.state, "decision": r.decision,
                           "by": r.decided_by.id if r.decided_by else None, "reason": r.reason, "snapshot": _signals(r)}
                          for r in self.records.values() if r.decision],
        }

    # ------------------------------------------------------------------ #
    def reset(self) -> ScanResult:
        """Restore the scanned codebase from the pristine copy and forget all decisions. Feedback is kept."""
        if not self.keep_pristine:
            raise WorkflowError("Only the demo repository can be reset; this one is your real code.")
        with self.lock:
            for sub in self.pristine.iterdir():
                if sub.name == CONFIG_FILE:
                    continue        # approvals never edit it, and an older snapshot may predate it
                dest = self.root / sub.name
                if dest.is_dir():
                    shutil.rmtree(dest)
                elif dest.exists():
                    dest.unlink()
                if sub.is_dir():
                    shutil.copytree(sub, dest)
                else:
                    shutil.copy2(sub, dest)
            for extra in ("issues", "changes"):
                shutil.rmtree(self.data_dir / extra, ignore_errors=True)
            self.records = {}
            self.last = None
            return self.scan()

    # ------------------------------------------------------------------ #
    def _apply(self, change: ProposedChange) -> None:
        path = sources.safe_path(self.root, change.path)
        if change.creates_file and path.exists():
            # Another change already created this doc: add just the new table row.
            doc = parse_doc(self.root, self.root / change.path)
            lines = doc.lines
            at = doc.endpoint_tables[-1][1] if doc.endpoint_tables else len(lines)
            lines.insert(at, change.hunks[0].add[-1])
            path.write_text("\n".join(lines))
            return
        if change.creates_file:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join(change.hunks[0].add) + "\n")
            return
        lines = path.read_text().split("\n")
        for h in sorted(change.hunks, key=lambda h: -h.line):
            current = lines[h.line - 1:h.line - 1 + len(h.remove)]
            if current != h.remove:
                raise WorkflowError(f"{change.path} changed since the fix was drafted (line {h.line}). Rescan and try again.")
            lines[h.line - 1:h.line - 1 + len(h.remove)] = h.add
        path.write_text("\n".join(lines))


def _signals(rec: DriftRecord) -> dict[str, Any]:
    f = rec.finding
    return {"kind": f.kind, "service": f.service, "severity": f.severity, "title": f.title, "doc_value": f.doc_value,
            "code_value": f.code_value, "rule": f.detection.rule, "engine": f.detection.engine,
            "confidence": f.detection.confidence, "risk": f.risk.model_dump() if f.risk else None}


def _as_diff(c: ProposedChange) -> str:
    out = [f"--- a/{c.path}", f"+++ b/{c.path}"]
    for h in c.hunks:
        out.append(f"@@ -{h.line},{len(h.remove)} +{h.line},{len(h.add)} @@")
        out += [f"-{x}" for x in h.remove] + [f"+{x}" for x in h.add]
    return "\n".join(out) + "\n"
