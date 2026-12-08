"""The files behind a finding: showing them, linking to them, and turning an edit into a proposed change."""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from .models import DriftRecord, Hunk, ProposedChange, SideRef, SourceView

CONTEXT = 6   # lines shown around the excerpt


class SourceError(ValueError):
    pass


def safe_path(root: Path, rel: str) -> Path:
    """`rel` inside `root`, refusing anything that escapes it (including through symlinks)."""
    base, path = root.resolve(), (root / rel).resolve()
    if not path.is_relative_to(base):
        raise SourceError(f"{rel} is outside the repository")
    return path


def digest(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:16]


def _sides(rec: DriftRecord) -> list[tuple[str, SideRef, str]]:
    f = rec.finding
    pairs = [("doc", f.doc, "doc"), ("code", f.code, "code"), ("related", f.related, "code")]
    return [(name, side, kind) for name, side, kind in pairs if side]


def _git(root: Path, *args: str) -> str:
    try:
        p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return p.stdout.strip() if p.returncode == 0 else ""


def github_base(root: Path) -> Optional[str]:
    """'https://github.com/owner/repo/blob/<commit>' for a checkout of a GitHub repository."""
    if not (root / ".git").exists():
        return None
    m = re.search(r"github\.com[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", _git(root, "remote", "get-url", "origin"))
    head = _git(root, "rev-parse", "HEAD")
    return f"https://github.com/{m.group(1)}/{m.group(2)}/blob/{head}" if m and head else None


def views(root: Path, rec: DriftRecord, can: set[str]) -> list[SourceView]:
    web = github_base(root)
    out = []
    for name, side, kind in _sides(rec):
        try:
            path = safe_path(root, side.path)
            text = path.read_text()
        except (SourceError, OSError, UnicodeDecodeError):
            continue
        lines = text.split("\n")
        start = max(1, side.excerpt.start_line - CONTEXT)
        end = min(len(lines), side.excerpt.start_line + len(side.excerpt.lines) - 1 + CONTEXT)
        out.append(SourceView(
            side=name, kind=kind, path=side.path, label=side.label, line=side.line, start=start, end=end,
            lines=lines[start - 1:end], hash=digest(text), editable=f"edit_{kind}" in can,
            editor_url=f"vscode://file{quote(str(path))}:{side.line}",
            web_url=f"{web}/{quote(side.path)}#L{side.line}" if web else None,
        ))
    return out


def propose(root: Path, rec: DriftRecord, path: str, start: int, end: int, new: list[str], base_hash: str) -> tuple[str, ProposedChange]:
    """(kind, change) for replacing lines start..end of one of the finding's files. Writes nothing."""
    match = next(((side, kind) for _, side, kind in _sides(rec) if side.path == path), None)
    if not match:
        raise SourceError("Only the files behind this drift can be edited here")
    side, kind = match
    text = safe_path(root, path).read_text()
    if digest(text) != base_hash:
        raise SourceError(f"{path} changed since you opened it. Reload the source and try again.")
    lines = text.split("\n")
    if not 1 <= start <= end <= len(lines):
        raise SourceError("That line range is not in the file")
    old = lines[start - 1:end]
    head = 0
    while head < min(len(old), len(new)) and old[head] == new[head]:
        head += 1
    tail = 0
    while tail < min(len(old), len(new)) - head and old[-1 - tail] == new[-1 - tail]:
        tail += 1
    if head == len(old) == len(new):
        raise SourceError("Nothing changed")
    remove, add = old[head:len(old) - tail], new[head:len(new) - tail]
    line = start + head
    if not remove:      # a pure insertion keeps one existing line, so a moved file is still noticed
        if head:
            line, remove, add = line - 1, [old[head - 1]], [old[head - 1], *add]
        else:
            remove, add = [old[0]], [*add, old[0]]
    return kind, ProposedChange(target=kind, path=path, hunks=[Hunk(line=line, remove=remove, add=add)], reviewer=side.owner,
                                notes=["Edited by hand."])
