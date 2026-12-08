"""Who sees what, handing work to a developer, and the inbox."""
import pytest
from fastapi.testclient import TestClient

from stavvros_drift.api import create_app

R = "/api/repos/default"


@pytest.fixture()
def api(container):
    return TestClient(create_app(container))


def as_(who):
    return {"X-Stavvros-Person": who}


def listed(api, who):
    return api.get(f"{R}/drifts", headers=as_(who)).json()


def drift(api, title, who="alex"):
    return next(i for i in listed(api, who) if i["title"].startswith(title))


def services_on_map(api, who, outside=False):
    nodes = api.get(f"{R}/graph", headers=as_(who)).json()["nodes"]
    return {n["label"] for n in nodes if n["type"] == "service" and bool(n.get("outside")) == outside}


def test_higher_up_sees_more(api):
    assert len(listed(api, "noah")) < len(listed(api, "alex")) < len(listed(api, "elena")) == 23
    assert services_on_map(api, "noah") == {"cart"} and services_on_map(api, "noah", outside=True) == {"checkout", "shipping"}
    assert services_on_map(api, "alex") == {"checkout", "cart"}
    assert len(services_on_map(api, "elena")) == 8
    assert [t["team"] for t in api.get(f"{R}/overview", headers=as_("alex")).json()["teams"]] == ["Storefront"]
    hidden = drift(api, "Login rate limit", "elena")["id"]
    assert api.get(f"{R}/drifts/{hidden}", headers=as_("noah")).status_code == 403
    assert api.get(f"{R}/drifts/{hidden}/sources", headers=as_("noah")).status_code == 403
    assert api.post(f"{R}/drifts/{hidden}/flag", json={"reason": "other"}, headers=as_("noah")).status_code == 403


def test_delegate_fix_review_round_trip(api):
    fid = drift(api, "Broken call: POST /v1/refunds")["id"]
    url = f"{R}/drifts/{fid}"
    offered = api.get(url, headers=as_("alex")).json()["viewer"]["assignees"]
    assert [p["id"] for p in offered] == ["maya", "noah"]
    assert api.post(f"{url}/assign", json={"to": "ravi"}, headers=as_("alex")).status_code == 403
    assert api.post(f"{url}/assign", json={"to": "noah"}, headers=as_("maya")).status_code == 403
    assert api.post(f"{url}/assign", json={"to": "maya", "note": "Before Friday"}, headers=as_("alex")).status_code == 200

    inbox = lambda who: api.get(f"{R}/inbox", headers=as_(who)).json()
    [msg] = inbox("maya")
    assert (msg["kind"], msg["note"], msg["read"], msg["by"]["name"]) == ("assigned", "Before Friday", False, "Alex")
    assert inbox("noah") == []
    api.post(f"{R}/inbox/{fid}/read", headers=as_("maya"))
    assert inbox("maya")[0]["read"]
    assert drift(api, "Broken call: POST /v1/refunds", "alex")["assigned_to"] == "Maya"

    api.post(f"{url}/decision", json={"action": "update_code"}, headers=as_("maya"))
    api.post(f"{url}/send", json={}, headers=as_("maya"))
    assert inbox("alex")[0]["kind"] == "review_requested"
    api.post(f"{url}/approve", headers=as_("alex"))
    assert inbox("alex")[0]["read"]
    assert inbox("maya")[0]["kind"] == "approved"
    api.post(f"{R}/reset")
    assert inbox("maya") == [] and inbox("alex") == []


def test_a_delegated_developer_can_see_and_act(api):
    fid = drift(api, "Broken call: POST /v1/refunds")["id"]
    url = f"{R}/drifts/{fid}"
    assert api.get(url, headers=as_("noah")).status_code == 403
    api.post(f"{url}/assign", json={"to": "noah"}, headers=as_("alex"))
    viewer = api.get(url, headers=as_("noah")).json()["viewer"]
    assert viewer["assigned_to_me"] and "update_code" in viewer["allowed"]
