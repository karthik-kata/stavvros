"""Who can look at a repository.

An optional `people` list in `stavvros.json` names them; every service owner is added as that service's lead.
A repository that names nobody gets four generic viewers so each role can still be tried.
"""
from __future__ import annotations

from typing import Any

from .identity import Principal

GENERIC = (("developer", "Developer", "developer"), ("lead", "Tech lead", "lead"),
           ("pm", "Product manager", "pm"), ("exec", "Engineering VP", "exec"))


def directory(cfg: dict[str, Any]) -> list[Principal]:
    services: dict[str, dict] = cfg.get("services", {})
    people = [Principal.model_validate(p) for p in cfg.get("people", [])]
    named = {p.name for p in people}
    for name, s in services.items():
        owner = s.get("owner", "")
        if not owner or owner == "Unassigned" or owner in named:
            continue
        mine = [n for n, x in services.items() if x.get("owner") == owner]
        named.add(owner)
        people.append(Principal(person_id=owner.lower().replace(" ", "-"), name=owner, role="lead",
                                title=s.get("owner_role", "") or "Tech lead", team=s.get("team", ""), services=mine))
    if not people:
        people = [Principal(person_id=f"generic-{i}", name=n, role=r, title=n, services=list(services), generic=True)
                  for i, n, r in GENERIC]
    return people
