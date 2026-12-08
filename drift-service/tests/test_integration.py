"""Drift between services, and the cases where Stavvros must stay quiet."""
import json
import textwrap

from stavvros_drift.container import Settings, build_container

PROVIDER = '''
    from typing import Optional
    from fastapi import APIRouter, Header, Query
    from pydantic import BaseModel, Field

    router = APIRouter(prefix="/items")

    class NewItem(BaseModel):
        name: str = Field(...)
        qty: int = Field(gt=0)
        note: Optional[str] = None
        tag: str = Field("none")
        tags: list[str] = Field(default_factory=list)

    class Item(BaseModel):
        item_id: str
        name: str

    @router.post("", response_model=Item)
    def create(body: NewItem, x_tenant: str = Header(...)):
        ...

    @router.get("", response_model=Item)
    def search(owner: str, limit: int = Query(10)):
        ...
'''


def scan(tmp_path, consumer, extra=None):
    root = tmp_path / "repo"
    files = {"services/stock/main.py": "from fastapi import FastAPI\nfrom .routes import router\napp = FastAPI()\napp.include_router(router)\n",
             "services/stock/routes.py": PROVIDER, "services/web/client.py": consumer, **(extra or {})}
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(text))
    (root / "docs").mkdir()
    (root / "stavvros.json").write_text(json.dumps({"name": "repo", "docs_dir": "docs",
                                                    "services": {n: {"path": f"services/{n}"} for n in ("stock", "web")}}))
    return build_container(Settings(codebase=root, data_dir=tmp_path / "data", cache_llm=False)).workflow.scan()


def of(res, kind):
    return [f for f in res.findings if f.kind == kind]


def test_missing_fields_header_and_query_from_an_env_url(tmp_path):
    res = scan(tmp_path, '''
        import os
        import httpx
        STOCK_SERVICE_URL = os.environ["STOCK_SERVICE_URL"]

        async def add(http):
            payload = {"name": "a", "colour": "red"}
            await http.post(f"{STOCK_SERVICE_URL}/items", json=payload)

        async def find(http):
            await http.get(f"{STOCK_SERVICE_URL}/items?limit=5")
    ''')
    search, create = sorted(of(res, "request_mismatch"), key=lambda f: f.detection.reasoning)
    assert create.code_value == "requires qty, x-tenant header" and create.doc_value == "sends colour"
    assert search.code_value == "requires owner" and search.severity == "critical"
    assert not of(res, "broken_call")


def test_quiet_when_the_payload_cannot_be_read(tmp_path):
    res = scan(tmp_path, '''
        import httpx
        STOCK_URL = "http://stock:8000"

        async def add(http, payload, headers):
            await http.post(f"{STOCK_URL}/items", json=payload, headers=headers)

        async def grown(http, extra):
            body = {"name": "a"}
            body["qty"] = extra
            await http.post(f"{STOCK_URL}/items", json=body, headers={"X-Tenant": "t", **extra})

        async def find(http, query):
            await http.get(f"{STOCK_URL}/items", params=query)
    ''')
    assert not of(res, "request_mismatch")


def test_response_reads_are_checked_in_the_function_and_through_a_client(tmp_path):
    res = scan(tmp_path, '''
        import httpx

        class Stock:
            def __init__(self):
                self.http = httpx.AsyncClient(base_url=STOCK_URL)

            async def find(self):
                resp = await self.http.get("/items", params={"owner": "me"})
                data = resp.json()
                return data

        STOCK_URL = "http://stock:8000"
        stock = Stock()

        async def show():
            item = await stock.find()
            return item["name"], item["price"]
    ''')
    (f,) = of(res, "response_mismatch")
    assert f.doc_value == "price" and f.code_value == "not in Item" and f.severity == "high"
    assert f.callers[0].startswith("web.show")


def test_events_with_runtime_values_are_left_alone(tmp_path):
    listener = '''
        @subscribe("stock.item.added")
        def on_added(event):
            return event["price"]

        @subscribe("billing.invoice.paid")
        def elsewhere(event):
            ...
    '''
    quiet = scan(tmp_path / "a", listener, {"services/stock/events.py": 'def go(data):\n    publish("stock.item.added", data)\n'})
    assert not of(quiet, "event_payload_mismatch") and not of(quiet, "event_no_publisher")
    dynamic = scan(tmp_path / "b", listener, {"services/stock/events.py": 'def go(topic):\n    publish(topic, {})\n'})
    assert not of(dynamic, "event_no_publisher")
    silent = scan(tmp_path / "c", listener)
    assert [f.doc_value for f in of(silent, "event_no_publisher")] == ["stock.item.added"]   # billing is not scanned
