"""Who is making a request.

Injected like the LLM backend. This version ships `ViewAsIdentity`, which believes whatever the UI's
"View as" switcher sends: it shapes the views and is NOT a security boundary. A real login is one more
`IdentityProvider` (verify a session or token, return a `Principal`), selected with
`STAVVROS_IDENTITY=package.module:Class`. Permissions (`permissions.py`) only ever see the `Principal`.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Literal, Mapping, Optional

from pydantic import BaseModel, Field

Role = Literal["admin", "developer", "lead", "pm", "exec"]
PERSON_HEADER = "x-stavvros-person"


class Principal(BaseModel):
    person_id: str
    name: str
    role: Role
    title: str = ""
    team: str = ""
    services: list[str] = Field(default_factory=list)
    generic: bool = False     # a stand-in for a role, not a named person


class IdentityError(Exception):
    """The request cannot be tied to a person who may use this repository."""


class IdentityProvider(ABC):
    switchable: bool = False   # may the UI offer "View as"?

    @abstractmethod
    def resolve(self, headers: Mapping[str, str], people: list[Principal], default: Principal) -> Principal:
        """The person behind a request. `headers` are lower-cased; `people` is the repository's directory."""

    def visible_people(self, people: list[Principal], me: Principal) -> list[Principal]:
        return people if self.switchable else [me]


class ViewAsIdentity(IdentityProvider):
    switchable = True

    def resolve(self, headers: Mapping[str, str], people: list[Principal], default: Principal) -> Principal:
        wanted: Optional[str] = headers.get(PERSON_HEADER)
        if not wanted or wanted == default.person_id:
            return default
        found = next((p for p in people if p.person_id == wanted), None)
        if not found:
            raise IdentityError(f"Unknown person “{wanted}” for this repository.")
        return found
