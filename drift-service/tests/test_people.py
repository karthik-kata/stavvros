"""Views per role, reporting wrong results, editing sources, feedback, ranking."""
import pytest
from fastapi.testclient import TestClient

from stavvros_drift.api import create_app
from stavvros_drift.container import Settings, build_container
from stavvros_drift.identity import IdentityError, IdentityProvider
from stavvros_drift.risk import RiskScorer
from stavvros_drift.models import Risk
from stavvros_drift.workflow import NotAllowed

R = "/api/repos/default"


@pytest.fixture()
def api(container):
    return TestClient(create_app(container))


def as_(who):
    return {"X-Stavvros-Person": who}


def drift(api, title, who="alex"):
    return next(i for i in api.get(f"{R}/drifts", headers=as_(who)).json() if i["title"].startswith(title))


def test_each_role_sees_and_may_do_different_things(api):
    people = api.get(f"{R}/people").json()
    assert {"maya", "alex", "david", "elena", "priya"} <= {p["person_id"] for p in people["people"]}
    window = lambda who: drift(api, "Refund window", who)["viewer"]
    assert window("david")["reason"] == "Your spec" and "edit_code" not in window("david")["allowed"]
    assert window("maya")["reason"] == "You call payments" and window("maya")["allowed"] == ["flag"]
    assert "resolve_dispute" not in window("elena")["allowed"] and window("elena")["allowed"] == ["flag"]
    assert "edit_code" in window("priya")["allowed"]
    mine = [i for i in api.get(f"{R}/drifts", headers=as_("david")).json() if i["viewer"]["relevant"]]
    assert mine and all(i["doc_title"] == "Self-service refunds" for i in mine)
    fid = drift(api, "Refund window")["id"]
    assert api.post(f"{R}/drifts/{fid}/decision", json={"action": "update_doc"}, headers=as_("elena")).status_code == 403
    assert api.get(f"{R}/drifts", headers=as_("nobody")).status_code == 401


def test_report_confirm_and_reject(api):
    fid = drift(api, "Refund window")["id"]
    url = f"{R}/drifts/{fid}"
    r = api.post(f"{url}/flag", json={"reason": "misread_doc", "comment": "different window"}, headers=as_("maya")).json()
    assert r["state"] == "disputed" and r["dispute"]["by"]["id"] == "maya"
    ctx = api.post(f"{R}/context", json={"question": "refund window days"}).json()
    assert any("reported" in w["guidance"] for w in ctx["drift_warnings"])
    assert api.post(f"{url}/dispute", json={"uphold": True}, headers=as_("maya")).status_code == 403
    assert api.post(f"{url}/dispute", json={"uphold": False}, headers=as_("priya")).json()["state"] == "open"
    api.post(f"{url}/flag", json={"reason": "no_conflict"}, headers=as_("david"))
    assert api.post(f"{url}/dispute", json={"uphold": True}, headers=as_("priya")).json()["state"] == "invalid"
    api.post(f"{R}/scan")
    assert api.get(url).json()["state"] == "invalid"
    ctx = api.post(f"{R}/context", json={"question": "refund window days"}).json()
    assert all(w["drift_id"] != fid for w in ctx["drift_warnings"])
    labels = api.get(f"{R}/labels").json()
    assert len(labels["flags"]) == 2 and labels["flags"][0]["snapshot"]["risk"]["score"] > 0


def test_owning_lead_flags_directly_and_changed_values_reopen(container):
    wf = container.workflow
    wf.scan()
    item = next(i for i in wf.list() if i.title.startswith("Refund window"))
    priya = next(p for p in wf.people if p.person_id == "priya")
    assert wf.flag(item.id, "misread_code", who=priya).state == "invalid"
    config = container.settings.codebase / "services/payments/app/config.py"
    config.write_text(config.read_text().replace("REFUND_WINDOW_DAYS = 14", "REFUND_WINDOW_DAYS = 7"))
    wf.scan()
    assert wf.get(item.id).state == "open"


def test_flag_a_match(api):
    claim = api.get(f"{R}/claims").json()["verified"][0]["claim"]["id"]
    assert api.post(f"{R}/claims/{claim}/flag", json={"reason": "other"}, headers=as_("maya")).status_code == 200
    assert api.get(f"{R}/claims").json()["flagged"] == [claim]


def test_edit_source_goes_through_review(api, container):
    fid = drift(api, "Refund window")["id"]
    url = f"{R}/drifts/{fid}"
    doc = next(s for s in api.get(f"{url}/sources", headers=as_("david")).json() if s["side"] == "doc")
    code = next(s for s in api.get(f"{url}/sources", headers=as_("david")).json() if s["side"] == "code")
    assert doc["editable"] and not code["editable"] and doc["editor_url"].startswith("vscode://file/")
    lines = [l.replace("30 days", "14 days") for l in doc["lines"]]
    body = {"path": doc["path"], "start": doc["start"], "end": doc["end"], "lines": lines, "hash": doc["hash"]}
    assert api.post(f"{url}/edit", json={**body, "hash": "stale"}, headers=as_("david")).status_code == 409
    assert api.post(f"{url}/edit", json={**body, "path": "../../etc/hosts"}, headers=as_("david")).status_code == 409
    assert api.post(f"{url}/edit", json={**body, "path": code["path"], "hash": code["hash"], "lines": ["x"], "start": 1, "end": 1}, headers=as_("david")).status_code == 403
    path = container.settings.codebase / doc["path"]
    before = path.read_text()
    r = api.post(f"{url}/edit", json=body, headers=as_("david")).json()
    assert r["state"] == "change_drafted" and path.read_text() == before     # nothing written yet
    api.post(f"{url}/send", json={}, headers=as_("david"))
    assert api.post(f"{url}/approve", headers=as_("maya")).status_code == 403
    assert api.post(f"{url}/approve", headers=as_("david")).json()["state"] == "resolved"
    assert "14 days" in path.read_text()


def test_pure_insertion_edit(container):
    wf = container.workflow
    wf.scan()
    item = next(i for i in wf.list() if i.title.startswith("Refund window"))
    s = next(x for x in wf.sources(item.id) if x.side == "doc")
    path = container.settings.codebase / s.path
    before = path.read_text().split("\n")
    wf.edit(item.id, s.path, s.start, s.end, [*s.lines, "Added line."], s.hash)
    wf.send(item.id)
    wf.approve(item.id)
    assert path.read_text().split("\n") == before[:s.end] + ["Added line."] + before[s.end:]


def test_feedback_export_is_spreadsheet_safe(api):
    body = {"text_amount": "too_much", "usefulness": 2, "comment": "=HYPERLINK(1)", "screen": "drift", "density": "detailed"}
    assert api.post(f"{R}/feedback", json=body, headers=as_("david")).status_code == 200
    api.post(f"{R}/reset")                       # resetting the demo between sessions keeps feedback
    out = api.get(f"{R}/feedback.csv").text
    assert "david,pm,drift,detailed,too_much,2,'=HYPERLINK(1)" in out


def test_only_the_ui_origin_may_write(api):
    assert api.post(f"{R}/scan", headers={"Origin": "https://evil.example"}).status_code == 403
    assert api.post(f"{R}/scan", headers={"Origin": "http://localhost:5175"}).status_code == 200
    assert api.get("/api/health", headers={"Host": "evil.example"}).status_code == 400


class TokenIdentity(IdentityProvider):
    """Stands in for a future login: only a known token gets in."""

    def resolve(self, headers, people, default):
        if headers.get("authorization") != "Bearer t0ken":
            raise IdentityError("Sign in first")
        return next(p for p in people if p.person_id == "elena")


def test_login_can_replace_view_as(container):
    c = build_container(Settings(codebase=container.settings.codebase, data_dir=container.settings.data_dir, cache_llm=False), identity=TokenIdentity())
    api = TestClient(create_app(c))
    assert api.get(f"{R}/drifts", headers=as_("alex")).status_code == 401
    ok = {"Authorization": "Bearer t0ken"}
    people = api.get(f"{R}/people", headers=ok).json()
    assert not people["switchable"] and [p["person_id"] for p in people["people"]] == ["elena"]


class Meddler(RiskScorer):
    def score(self, finding, code, docs):
        return Risk(score=1, tier="low", escalate_to="low")


def test_a_scorer_cannot_lower_or_hide(tmp_path, container):
    plain = {f.id: f.severity for f in container.workflow.scan().findings}
    c = build_container(Settings(codebase=container.settings.codebase, data_dir=tmp_path / "d2", cache_llm=False), risk=Meddler())
    assert {f.id: f.severity for f in c.workflow.scan().findings} == plain


def test_ranking_and_overview(api):
    items = api.get(f"{R}/drifts").json()
    order = ["critical", "high", "medium", "low"]
    assert [(order.index(i["severity"]), -i["risk"]["score"]) for i in items] == sorted((order.index(i["severity"]), -i["risk"]["score"]) for i in items)
    assert all(i["risk"]["reasons"] for i in items)
    o = api.get(f"{R}/overview").json()
    assert o["totals"]["open"] == 23 and sum(sum(t["open"].values()) for t in o["teams"]) == 23
