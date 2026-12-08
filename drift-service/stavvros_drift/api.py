"""HTTP API for the drift UI.

Run with: uvicorn stavvros_drift.api:create_app --factory --port 8100 --reload
"""
from __future__ import annotations

import csv
import io
import os
from datetime import datetime, timezone
from typing import Literal, Optional, Union

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from . import views
from .container import Container, load_env_file
from .identity import IdentityError, Principal
from .models import DriftListItem, DriftRecord, FlagReason, InboxItem, RepoInfo, ScanReport, SourceView
from .registry import Registry, RepoError
from .sources import SourceError
from .workflow import NotAllowed, Workflow, WorkflowError


class DecisionBody(BaseModel):
    action: str
    reason: Optional[str] = None


class AssignBody(BaseModel):
    to: str
    note: str = Field("", max_length=500)


class SendBody(BaseModel):
    edited: Optional[dict[int, list[str]]] = None


class EditBody(BaseModel):
    path: str
    start: int
    end: int
    lines: list[str]
    hash: str


class FlagBody(BaseModel):
    reason: FlagReason
    comment: str = Field("", max_length=2000)
    source: Literal["drift", "assistant"] = "drift"


class VerdictBody(BaseModel):
    uphold: bool


class FeedbackBody(BaseModel):
    """What a person thinks of the screen they are looking at."""

    text_amount: Literal["too_little", "about_right", "too_much"]
    usefulness: int = Field(ge=1, le=5)
    comment: str = Field("", max_length=2000)
    screen: str = Field("", max_length=100)
    density: Literal["compact", "detailed"] = "compact"


class QuestionBody(BaseModel):
    question: str


class RepoBody(BaseModel):
    location: str          # folder path or git URL
    name: Optional[str] = None


FEEDBACK_COLUMNS = ("at", "by", "role", "screen", "density", "text_amount", "usefulness", "comment")


def _env_list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


def _cell(value: object) -> str:
    """Spreadsheets run cells that start like a formula; typed comments must not."""
    s = str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t") else s


def create_app(source: Union[Registry, Container, None] = None) -> FastAPI:
    """`source` is a Registry (the service), a Container (tests: one repo called "default"), or None (build from env)."""
    if source is None:
        load_env_file()     # the Gemini key lives in drift-service/.env
    reg = source if isinstance(source, Registry) else Registry.single(source) if isinstance(source, Container) else Registry()
    app = FastAPI(title="Stavvros drift service")

    # The API reads and writes local files, so only this machine's UI may talk to it.
    origins = _env_list("STAVVROS_ORIGINS", "http://localhost:5175,http://127.0.0.1:5175")

    @app.middleware("http")
    async def own_origin_only(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD", "OPTIONS") and origin and origin not in origins:
            return JSONResponse({"detail": f"Requests from {origin} are not allowed. Set STAVVROS_ORIGINS to permit it."}, 403)
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_env_list("STAVVROS_HOSTS", "localhost,127.0.0.1,testserver"))

    def guard(fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except RepoError as e:
            raise HTTPException(422, str(e))
        except SourceError as e:
            raise HTTPException(409, str(e))
        except KeyError:
            raise HTTPException(404, "Not found. A drift may have been fixed by the last scan, or the repository was removed.")
        except NotAllowed as e:
            raise HTTPException(403, str(e))
        except WorkflowError as e:
            raise HTTPException(409, str(e))

    def wf(rid: str) -> Workflow:
        return guard(reg.workflow, rid)

    def scanned(rid: str):
        """A scan that reports problems with the repository (not a crash) as 422."""
        try:
            return guard(lambda: wf(rid).scan())
        except HTTPException:
            raise
        except Exception as e:  # unparseable or unusual repos should say so, not 500
            raise HTTPException(422, f"Could not scan this repository: {e}")

    def ready(rid: str) -> Workflow:
        w = wf(rid)
        if w.last is None:
            scanned(rid)
        return w

    def person(w: Workflow, request: Request) -> Principal:
        try:
            return reg.identity.resolve(request.headers, w.people, w.default_principal)
        except IdentityError as e:
            raise HTTPException(401, str(e))

    def act(rid: str, request: Request, method: str, *args) -> DriftRecord:
        w = ready(rid)
        who = person(w, request)
        rec = guard(getattr(w, method), *args, who=who)
        return w.view(rec, who)

    @app.get("/api/health")
    def health():
        return {"ok": True, "llm": reg.llm.name, "repos": len(reg.list())}

    # ---- repositories -------------------------------------------------
    @app.get("/api/repos", response_model=list[RepoInfo])
    def repos():
        return reg.list()

    @app.post("/api/repos", response_model=RepoInfo)
    def add_repo(body: RepoBody):
        return guard(reg.add, body.location, body.name)

    @app.delete("/api/repos/{rid}")
    def remove_repo(rid: str):
        guard(reg.remove, rid)
        return {"ok": True}

    # ---- one repository ------------------------------------------------
    @app.get("/api/repos/{rid}/people")
    def people(rid: str, request: Request):
        w = wf(rid)
        me = person(w, request)
        return {"switchable": reg.identity.switchable, "me": me, "people": reg.identity.visible_people(w.people, me)}

    @app.get("/api/repos/{rid}/scan", response_model=ScanReport)
    def last_scan(rid: str):
        return ready(rid).last.report

    @app.post("/api/repos/{rid}/scan", response_model=ScanReport)
    def scan(rid: str):
        guard(reg.refresh_source, rid)
        return scanned(rid).report

    @app.get("/api/repos/{rid}/drifts", response_model=list[DriftListItem])
    def drifts(rid: str, request: Request):
        w = ready(rid)
        return w.list(person(w, request))

    @app.get("/api/repos/{rid}/drifts/{fid}", response_model=DriftRecord)
    def drift(rid: str, fid: str, request: Request):
        w = ready(rid)
        who = person(w, request)
        return w.view(guard(w.get_for, fid, who), who)

    @app.post("/api/repos/{rid}/drifts/{fid}/assign", response_model=DriftRecord)
    def assign(rid: str, fid: str, body: AssignBody, request: Request):
        return act(rid, request, "assign", fid, body.to, body.note)

    @app.get("/api/repos/{rid}/inbox", response_model=list[InboxItem])
    def inbox(rid: str, request: Request):
        w = ready(rid)
        return w.inbox(person(w, request))

    @app.post("/api/repos/{rid}/inbox/{fid}/read")
    def read(rid: str, fid: str, request: Request):
        w = ready(rid)
        guard(w.mark_read, person(w, request), fid)
        return {"ok": True}

    @app.post("/api/repos/{rid}/drifts/{fid}/decision", response_model=DriftRecord)
    def decide(rid: str, fid: str, body: DecisionBody, request: Request):
        return act(rid, request, "decide", fid, body.action, body.reason)

    @app.post("/api/repos/{rid}/drifts/{fid}/send", response_model=DriftRecord)
    def send(rid: str, fid: str, body: SendBody, request: Request):
        return act(rid, request, "send", fid, body.edited)

    @app.post("/api/repos/{rid}/drifts/{fid}/approve", response_model=DriftRecord)
    def approve(rid: str, fid: str, request: Request):
        return act(rid, request, "approve", fid)

    @app.post("/api/repos/{rid}/drifts/{fid}/reopen", response_model=DriftRecord)
    def reopen(rid: str, fid: str, request: Request):
        return act(rid, request, "reopen", fid)

    @app.post("/api/repos/{rid}/drifts/{fid}/flag", response_model=DriftRecord)
    def flag(rid: str, fid: str, body: FlagBody, request: Request):
        return act(rid, request, "flag", fid, body.reason, body.comment, body.source)

    @app.post("/api/repos/{rid}/drifts/{fid}/dispute", response_model=DriftRecord)
    def dispute(rid: str, fid: str, body: VerdictBody, request: Request):
        return act(rid, request, "resolve_dispute", fid, body.uphold)

    @app.get("/api/repos/{rid}/drifts/{fid}/sources", response_model=list[SourceView])
    def drift_sources(rid: str, fid: str, request: Request):
        w = ready(rid)
        who = person(w, request)
        guard(w.get_for, fid, who)
        return guard(w.sources, fid, who)

    @app.post("/api/repos/{rid}/drifts/{fid}/edit", response_model=DriftRecord)
    def edit(rid: str, fid: str, body: EditBody, request: Request):
        return act(rid, request, "edit", fid, body.path, body.start, body.end, body.lines, body.hash)

    @app.get("/api/repos/{rid}/claims")
    def claims(rid: str, request: Request):
        w = ready(rid)
        mine = w.services_of(person(w, request))
        docs = {d.info.path for d in w.last.docs if mine is None or set(d.info.services) & mine}
        return {
            "verified": [v.model_dump() for v in w.last.verified if v.claim.doc_path in docs],
            "unverified": [u.model_dump() for u in w.last.unverified if u.doc_path in docs],
            "flagged": w.flagged_claims(),
        }

    @app.post("/api/repos/{rid}/claims/{claim_id}/flag")
    def flag_claim(rid: str, claim_id: str, body: FlagBody, request: Request):
        w = ready(rid)
        guard(w.flag_claim, claim_id, body.reason, body.comment, who=person(w, request))
        return {"ok": True}

    @app.get("/api/repos/{rid}/overview")
    def overview(rid: str, request: Request):
        w = ready(rid)
        return views.overview(w, person(w, request))

    @app.get("/api/repos/{rid}/graph")
    def graph(rid: str, request: Request):
        w = ready(rid)
        return views.graph(w, person(w, request))

    @app.post("/api/repos/{rid}/context")
    def context(rid: str, body: QuestionBody):
        return views.assistant_context(ready(rid), body.question)

    # ---- what people think ----------------------------------------------
    @app.post("/api/repos/{rid}/feedback")
    def feedback(rid: str, body: FeedbackBody, request: Request):
        w = wf(rid)
        who = person(w, request)
        w.store.add_entry({"type": "ux", "at": datetime.now(timezone.utc).isoformat(), "by": who.person_id,
                           "role": who.role, **body.model_dump()})
        return {"ok": True}

    @app.get("/api/repos/{rid}/feedback.csv", response_class=PlainTextResponse)
    def feedback_csv(rid: str):
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(FEEDBACK_COLUMNS)
        for e in wf(rid).store.entries():
            if e["type"] == "ux":
                writer.writerow([_cell(e.get(c, "")) for c in FEEDBACK_COLUMNS])
        return PlainTextResponse(out.getvalue(), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="feedback-{rid}.csv"'})

    @app.get("/api/repos/{rid}/labels")
    def labels(rid: str):
        return ready(rid).labels()

    @app.post("/api/repos/{rid}/reset", response_model=ScanReport)
    def reset(rid: str):
        return guard(wf(rid).reset).report

    return app
