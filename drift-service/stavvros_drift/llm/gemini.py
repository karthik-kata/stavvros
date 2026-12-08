"""Google Gemini through its REST API, using only the standard library.

Set the key in drift-service/.env (see .env.example):

    GEMINI_API_KEY=...
    GEMINI_MODEL=gemini-3.5-flash-lite     # optional
    GEMINI_SUMMARIES=1                     # optional: let Gemini write titles too

What is sent to Google: sentences from the docs, and the code facts that might settle
them (names, values, comments, route signatures, docstrings). Not whole files. On the
free tier Google may use this to improve its products and people may review it.
"""
from __future__ import annotations

import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from functools import partial
from typing import Any, Callable

import certifi

from .base import LLMBackend, LLMError, LLMUnavailable, Prompt

API = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "gemini-3.5-flash-lite"     # chosen over Flash for its larger free quota
ATTEMPTS = 5
COOLDOWN_SECONDS = 60


class GeminiLLM(LLMBackend):
    def __init__(self, api_key: str | None = None, model: str | None = None,
                 opener: Callable[..., Any] | None = None, sleep: Callable[[float], None] = time.sleep) -> None:
        self.api_key = (api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is empty. Add it to drift-service/.env and restart the service.")
        self.model = model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL
        self.name = f"gemini ({self.model})"
        # Titles are templated from facts already established, so they need not spend free quota.
        self.local_tasks = frozenset() if os.environ.get("GEMINI_SUMMARIES") == "1" else frozenset({"summarize_finding"})
        self._open, self._sleep = opener or partial(urllib.request.urlopen, context=tls_context()), sleep
        self._down: tuple[float, str] = (0.0, "")

    def _request(self, prompt: Prompt) -> urllib.request.Request:
        system = f"{prompt.system}\n\nAnswer with one JSON object matching this JSON Schema:\n{json.dumps(prompt.schema)}"
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt.user}]}],
            # Room well beyond the answer: on some models, thinking counts against this limit.
            "generationConfig": {"temperature": prompt.temperature, "maxOutputTokens": max(8192, prompt.max_tokens),
                                 "responseMimeType": "application/json"},
        }
        return urllib.request.Request(
            f"{API}/models/{self.model}:generateContent", data=json.dumps(body).encode(), method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},   # a header, so it stays out of URLs
        )

    def generate(self, prompt: Prompt) -> str:
        until, why = self._down
        if time.monotonic() < until:
            raise LLMUnavailable(why)
        last = ""
        for attempt in range(ATTEMPTS):
            wait = min(60.0, 5.0 * 2 ** attempt)
            try:
                with self._open(self._request(prompt), timeout=90) as response:
                    return self._answer(json.loads(response.read().decode()))
            except urllib.error.HTTPError as e:
                message, retry_after, daily = _error_details(e)
                last = f"Gemini returned {e.code}: {message}".replace(self.api_key, "<key>")
                if e.code == 429 and daily:
                    self._give_up("Gemini's free daily quota is used up. It resets at midnight Pacific time.")
                if e.code == 402:
                    self._give_up("The key belongs to a Google billing account on prepay with no credit left. For the free tier, "
                                  "use a key from a project with no billing account (aistudio.google.com/projects shows each tier).")
                if e.code not in (429, 500, 502, 503, 504):     # a bad key or model name will not fix itself
                    self._give_up(f"{last} Check GEMINI_API_KEY and GEMINI_MODEL.")
                wait = retry_after or wait
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last = f"Could not reach Gemini: {getattr(e, 'reason', e)}"
                if isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
                    self._give_up(f"{last} This computer, or a proxy on the way, presents a certificate Python does not trust.")
            if attempt < ATTEMPTS - 1:
                self._sleep(min(wait, 65.0))
        self._give_up(f"{last} Gave up after {ATTEMPTS} tries.")

    def _give_up(self, why: str):
        """Fail the remaining checks of this scan at once instead of waiting on each."""
        self._down = (time.monotonic() + COOLDOWN_SECONDS, why)
        raise LLMUnavailable(why)

    @staticmethod
    def _answer(payload: dict[str, Any]) -> str:
        candidates = payload.get("candidates") or []
        if not candidates:
            raise LLMError(f"Gemini returned no answer ({(payload.get('promptFeedback') or {}).get('blockReason', 'no reason given')})")
        first = candidates[0]
        if first.get("finishReason") == "MAX_TOKENS":
            raise LLMError("Gemini ran out of room before finishing its answer")
        parts = (first.get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def tls_context() -> ssl.SSLContext:
    """The system's trusted certificates plus certifi's. Some Python installs on macOS come with none."""
    context = ssl.create_default_context()
    context.load_verify_locations(certifi.where())
    return context


def _error_details(e: urllib.error.HTTPError) -> tuple[str, float | None, bool]:
    """(message, seconds Google asks us to wait, whether a per-day quota is what ran out)."""
    try:
        error = json.loads(e.read().decode())["error"]
    except Exception:
        return str(e.reason), None, False
    retry, daily = None, False
    for detail in error.get("details", []):
        if m := re.fullmatch(r"([\d.]+)s", str(detail.get("retryDelay", ""))):
            retry = float(m.group(1)) + 1
        daily = daily or any("PerDay" in str(v.get("quotaId", "")) for v in detail.get("violations", []))
    return str(error.get("message", e.reason)).split("\n")[0][:300], retry, daily
