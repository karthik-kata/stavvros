"""Router prefixes across modules, and scans that survive bad input."""
import json
import shutil
import subprocess
import textwrap

from stavvros_drift.container import Settings, build_container
from stavvros_drift.detect.engine import Detector
from stavvros_drift.discover import load_config
from stavvros_drift.extract.python_ast import build_code_index
from stavvros_drift.llm.mock import MockLLM
from stavvros_drift.llm.reasoner import Reasoner
from stavvros_drift.registry import Registry


def write(root, files):
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(text))
    return root


def routes(root):
    return sorted(r.name for r in build_code_index(root, load_config(root)["services"]).of("route"))


def test_include_router_prefixes_across_modules(tmp_path):
    root = write(tmp_path / "shop", {
        "app/__init__.py": "",
        "app/main.py": '''
            from fastapi import FastAPI
            from .api import api_router
            app = FastAPI()
            app.include_router(api_router, prefix="/api")
        ''',
        "app/api.py": '''
            from fastapi import APIRouter
            from app.routers import users
            from .routers.items import router as items_router
            V1 = "/v1"
            api_router = APIRouter()
            api_router.include_router(users.router, prefix=V1)
            api_router.include_router(items_router, prefix="/v1")
            api_router.include_router(items_router, prefix="/legacy")
        ''',
        "app/routers/__init__.py": "",
        "app/routers/users.py": '''
            from fastapi import APIRouter
            router = APIRouter(prefix="/users")
            @router.get("")
            def list_users():
                return []
        ''',
        "app/routers/items.py": '''
            from fastapi import APIRouter
            router = APIRouter()
            @router.get("/items")
            def list_items():
                return []
        ''',
    })
    assert routes(root) == ["GET /api/legacy/items", "GET /api/v1/items", "GET /api/v1/users"]


def test_prefixed_route_documented_correctly_is_not_drift(tmp_path):
    root = write(tmp_path / "shop", {
        "app/main.py": '''
            from fastapi import FastAPI
            from .users import router
            app = FastAPI()
            app.include_router(router, prefix="/api/v1")
        ''',
        "app/users.py": '''
            from fastapi import APIRouter
            router = APIRouter()
            @router.get("/users")
            def list_users():
                return []
        ''',
        "docs/api.md": "# API\n\n| Method | Path |\n| --- | --- |\n| GET | /api/v1/users |\n",
    })
    res = Detector(Reasoner(MockLLM())).scan(root, load_config(root))
    assert res.findings == [] and len(res.verified) == 1


def test_unreadable_code_warns_and_does_not_resolve_drifts(container):
    wf = container.workflow
    before = {i.id for i in wf.list() if i.service == "payments"}
    broken = container.settings.codebase / "services/payments/app/routers/refunds.py"
    broken.write_text("def broken(:\n")
    report = wf.scan().report
    assert any("refunds.py" in w for w in report.warnings)
    assert all(wf.get(i).state != "resolved" for i in before)


class Flaky(MockLLM):
    def generate(self, prompt):
        if prompt.task == "judge_claim":
            return "not json"
        return super().generate(prompt)


def test_bad_model_answer_skips_the_claim_not_the_scan(tmp_path, container):
    wf = container.workflow
    judged = {f.id for f in wf.scan().findings if f.kind == "rule_mismatch"}
    wf.detector.r = Reasoner(Flaky())
    res = wf.scan()
    assert res.report.warnings and any(f.kind == "broken_call" for f in res.findings)
    assert all(wf.get(i).state == "open" for i in judged)


def test_failed_pull_is_reported(tmp_path):
    origin = write(tmp_path / "origin", {"app/main.py": "from fastapi import FastAPI\napp = FastAPI()\n"})
    git = lambda *a: subprocess.run(["git", "-C", str(origin), "-c", "user.email=t@example.com", "-c", "user.name=t", *a], check=True, capture_output=True)
    git("init", "-q"); git("add", "-A"); git("commit", "-qm", "one")
    reg = Registry(Settings(codebase=tmp_path / "none", data_dir=tmp_path / "data", cache_llm=False))
    rid = reg.add(f"file://{origin}").id
    (origin / "app/extra.py").write_text("X = 1\n")
    git("add", "-A"); git("commit", "-qm", "two")
    reg.refresh_source(rid)
    assert reg.workflow(rid).notices == []                       # a new commit is pulled cleanly
    assert (reg.repo_dir(rid) / "src/app/extra.py").exists()
    shutil.rmtree(origin)
    reg.refresh_source(rid)
    assert "may be stale" in reg.workflow(rid).scan().report.warnings[0]


def test_a_repo_with_nothing_to_check_says_so(tmp_path):
    root = write(tmp_path / "android", {"app/Main.java": "class Main {}"})
    config = {"name": "android", "docs_dir": "docs", "services": {"app": {"path": "app"}}}
    result = Detector(Reasoner(MockLLM())).scan(root, config)
    warnings = " ".join(result.report.warnings)
    assert "No Python files" in warnings and "No markdown docs" in warnings
