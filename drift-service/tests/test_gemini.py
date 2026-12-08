"""The Gemini backend against a stand-in for Google's endpoint. No network and no real key."""
import io
import json
import ssl
import urllib.error

import pytest

from stavvros_drift.container import GEMINI, Settings, build_container, load_env_file
from stavvros_drift.llm.base import LLMUnavailable
from stavvros_drift.llm.gemini import GeminiLLM
from stavvros_drift.llm.mock import MockLLM
from stavvros_drift.llm.prompts import triage_undocumented

KEY = "test-key-not-real"
PROMPT = triage_undocumented({"path": "/x"}, [])


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def answer(text):
    return Reply(json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts": [
        {"text": "thinking", "thought": True}, {"text": text}]}}]}).encode())


def error(code, message="no", details=()):
    body = json.dumps({"error": {"code": code, "message": message, "details": list(details)}}).encode()
    return urllib.error.HTTPError("u", code, message, {}, io.BytesIO(body))


def backend(*replies):
    queue, seen, waits = list(replies), [], []

    def opener(request, timeout):
        seen.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return GeminiLLM(api_key=KEY, opener=opener, sleep=waits.append), seen, waits


def test_sends_the_key_in_a_header_and_reads_the_answer():
    llm, seen, _ = backend(answer('{"severity": "low", "reason": "r"}'))
    assert json.loads(llm.generate(PROMPT))["severity"] == "low"
    (request,) = seen
    assert KEY not in request.full_url and request.get_header("X-goog-api-key") == KEY
    body = json.loads(request.data)
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert "JSON Schema" in body["systemInstruction"]["parts"][0]["text"]


def test_waits_as_asked_when_rate_limited():
    llm, seen, waits = backend(error(429, details=[{"retryDelay": "7s"}]), error(503), answer("{}"))
    assert llm.generate(PROMPT) == "{}"
    assert len(seen) == 3 and waits == [8.0, 10.0]


@pytest.mark.parametrize("failure", [
    error(429, details=[{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]),
    error(400, f"API key not valid: {KEY}"),
    error(402, "Your prepayment credits are depleted."),
    urllib.error.URLError(ssl.SSLCertVerificationError("unable to get local issuer certificate")),
])
def test_gives_up_at_once_and_never_repeats_the_key(failure):
    llm, seen, waits = backend(failure)
    with pytest.raises(LLMUnavailable) as caught:
        llm.generate(PROMPT)
    assert KEY not in str(caught.value) and not waits
    with pytest.raises(LLMUnavailable):
        llm.generate(PROMPT)
    assert len(seen) == 1       # the second check did not reach Google


class GeminiLikeMock(GeminiLLM):
    """The real backend, answered by the stand-in model instead of Google."""

    def __init__(self, fail=None):
        super().__init__(api_key=KEY)
        self.fail, self.tasks = fail, []

    def generate(self, prompt):
        self.tasks.append(prompt.task)
        if self.fail:
            raise LLMUnavailable(self.fail)
        return MockLLM().generate(prompt)


def test_titles_are_written_locally_to_save_quota(container):
    llm = GeminiLikeMock()
    res = build_container(container.settings, llm=llm).workflow.scan()
    assert len(res.findings) == 23 and "summarize_finding" not in llm.tasks
    assert all(f.title and "summarize_finding" not in f.detection.llm_tasks for f in res.findings)


def test_scan_still_runs_the_exact_checks_when_the_model_is_unavailable(container):
    llm = GeminiLikeMock(fail="Gemini's free daily quota is used up.")
    res = build_container(container.settings, llm=llm).workflow.scan()
    assert {"broken_call", "request_mismatch", "endpoint_changed"} <= {f.kind for f in res.findings}
    assert not [f for f in res.findings if f.kind == "rule_mismatch"]
    (warning,) = res.report.warnings
    assert warning.startswith("AI model unavailable") and "quota" in warning


def test_env_file_selects_gemini_but_never_overrides_the_environment(tmp_path, monkeypatch):
    for name in ("GEMINI_API_KEY", "GEMINI_MODEL", "STAVVROS_LLM"):
        monkeypatch.setenv(name, "")       # so monkeypatch restores whatever load_env_file sets
        monkeypatch.delenv(name)
    env = tmp_path / ".env"
    env.write_text("# comment\nGEMINI_API_KEY=\n")
    load_env_file(env)
    assert Settings().llm.endswith("MockLLM")
    monkeypatch.setenv("GEMINI_MODEL", "from-shell")
    env.write_text('export GEMINI_API_KEY="abc"\nGEMINI_MODEL=from-file\n')
    load_env_file(env)
    import os
    assert Settings().llm == GEMINI and os.environ["GEMINI_API_KEY"] == "abc" and os.environ["GEMINI_MODEL"] == "from-shell"


def test_an_empty_key_is_refused(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        GeminiLLM()
