"""What a person may see and do with a drift. The only place that decides this."""
from __future__ import annotations

import re
from typing import Optional

from .identity import Principal
from .models import DriftRecord, Person, ViewerInfo

FLAGGABLE = ("open", "change_drafted", "in_review", "issue_open", "dismissed", "disputed")

# What each role may do on a drift they are involved in. Anyone may flag; reviewers may always approve.
ROLE_ACTIONS: dict[str, set[str]] = {
    "developer": {"update_doc", "update_code", "dismiss", "send", "reopen", "edit_doc", "edit_code"},
    "lead": {"update_doc", "update_code", "dismiss", "send", "reopen", "edit_doc", "edit_code", "resolve_dispute", "assign"},
    "pm": {"update_doc", "update_code", "send", "reopen", "edit_doc"},
    "exec": set(),
}


def involvement(rec: DriftRecord, who: Principal, calls: dict[str, set[str]]) -> tuple[bool, bool, str]:
    """(relevant to them, may act on it, why). `calls` maps a service to the services it calls."""
    f = rec.finding
    if who.role == "admin":
        return True, True, ""
    if who.role == "exec":
        return True, False, f"{f.service} · {f.doc.owner.team if f.doc else (f.code.owner.team if f.code else '')}".rstrip(" ·")
    if rec.assignment and rec.assignment.to.id == who.person_id:
        return True, True, f"{rec.assignment.by.name} asked you"
    mine = set(who.services)
    if who.role == "pm":
        if f.doc and (who.generic and f.doc.path or f.doc.owner.name == who.name):
            return True, True, "Your spec"
        return False, False, ""
    if f.service in mine:
        return True, True, f"In your service, {f.service}"
    if f.doc and f.doc.owner.name == who.name:
        return True, True, "You own this doc"
    if f.related and f.related.label.split(" · ")[0] in mine:
        return True, True, "Your service owns the route"
    if any(re.match(rf"^(published by |enforced in )?{re.escape(s)}\b", c) for s in mine for c in f.callers):
        return True, True, "Your code uses this"
    if rec.change and rec.state == "in_review" and rec.change.reviewer.name == who.name:
        return True, False, "Waiting for your review"
    if any(f.service in calls.get(s, set()) for s in mine):
        return True, False, f"You call {f.service}"
    return False, False, ""


def can_see(rec: DriftRecord, who: Principal, calls: dict[str, set[str]]) -> bool:
    """The access rule: leadership sees everything, everyone else only what touches their own part."""
    return involvement(rec, who, calls)[0]


def visible_services(who: Principal, services: dict[str, dict], doc_services: dict[str, set[str]]) -> Optional[set[str]]:
    """The services this person works in; None means all of them. `doc_services` maps a doc owner to what their docs cover."""
    if who.role in ("admin", "exec"):
        return None
    if who.role == "pm":
        return set(services) if who.generic else doc_services.get(who.name, set())
    return set(who.services)


def allowed(rec: DriftRecord, who: Principal, calls: dict[str, set[str]]) -> set[str]:
    """Actions open to this person on this drift in its current state."""
    f, state = rec.finding, rec.state
    _, involved, _ = involvement(rec, who, calls)
    admin = who.role == "admin"
    if not can_see(rec, who, calls):
        return set()
    base = set().union(*ROLE_ACTIONS.values()) if admin else (ROLE_ACTIONS[who.role] if involved else set())
    # A lead delegates work on the services they lead, not on everything they happen to touch.
    if who.role == "lead" and rec.finding.service not in who.services:
        base = base - {"assign"}
    offered = {a.id for a in f.actions}
    out: set[str] = set()
    if state in ("open", "change_drafted", "issue_open"):
        out |= base & {"assign"}
    if state in ("open", "change_drafted"):
        out |= base & offered
        out |= base & {"edit_doc", "edit_code"}
    if state == "change_drafted":
        out |= base & {"send", "reopen"}
    if state in ("in_review", "issue_open", "dismissed"):
        out |= base & {"reopen"}
    if state == "in_review" and rec.change and (admin or rec.change.reviewer.name == who.name or who.generic and who.role == "lead"):
        out |= {"approve", "reopen"}
    if state in ("disputed", "invalid"):
        out |= base & {"resolve_dispute"}
    if state in FLAGGABLE:
        out.add("flag")
    return out


def next_step(rec: DriftRecord, can: set[str]) -> str:
    f, state = rec.finding, rec.state
    owner = (f.code or f.doc).owner if (f.code or f.doc) else None
    ask = owner.name if owner else "the owner"
    if state == "open":
        return "Decide which side is right" if can & {"update_doc", "update_code"} else f"Ask {ask} to decide"
    if state == "change_drafted":
        return "Send the fix for review" if "send" in can else "A fix is being prepared"
    if state == "in_review" and rec.change:
        return "Review the fix" if "approve" in can else f"Waiting on {rec.change.reviewer.name}"
    if state == "issue_open":
        return f"{rec.issue.team if rec.issue else 'The owning team'} is fixing the code"
    if state == "disputed":
        return "Confirm or reject the report" if "resolve_dispute" in can else "Waiting for a tech lead to check"
    return ""


def assignable(rec: DriftRecord, who: Principal, people: list[Principal]) -> list[Principal]:
    """Developers this lead may hand the drift to: their own team, the owner of the affected service first."""
    mine = set(who.services)
    team = [p for p in people if p.role == "developer" and (who.role == "admin" or mine & set(p.services))]
    return sorted(team, key=lambda p: (rec.finding.service not in p.services, p.name))


def viewer_info(rec: DriftRecord, who: Principal, calls: dict[str, set[str]], people: Optional[list[Principal]] = None) -> ViewerInfo:
    relevant, involved, reason = involvement(rec, who, calls)
    can = allowed(rec, who, calls)
    to_me = bool(rec.assignment and rec.assignment.to.id == who.person_id)
    step = next_step(rec, can)
    if rec.assignment and not to_me and rec.state in ("open", "change_drafted"):
        reason, step = f"With {rec.assignment.to.name}", f"{rec.assignment.to.name} is on it"
    return ViewerInfo(
        relevant=relevant, involved=involved, reason=reason, next_step=step, allowed=sorted(can), assigned_to_me=to_me,
        assignees=[Person(id=p.person_id, name=p.name, role=p.title, team=", ".join(p.services))
                   for p in assignable(rec, who, people or [])] if "assign" in can else [],
    )
