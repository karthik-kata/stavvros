# HTTP API

FastAPI app built by `create_app(registry)` in `drift-service/stavvros_drift/api.py`. Run with `uvicorn stavvros_drift.api:create_app --factory --port 8100`. Every per-repo path lives under `/api/repos/{rid}/` (shown abbreviated below the first four rows). The first `GET` of a repo's drifts, scan, claims or graph scans it. A git repo is pulled before each `POST …/scan`. The UI reaches it through the Vite proxy at `/api`.

**Access.** Writes with an `Origin` outside `STAVVROS_ORIGINS` (default the UI on :5175) get 403; hosts outside `STAVVROS_HOSTS` (default localhost) get 400. The acting person comes from the `IdentityProvider`; the default reads `X-Stavvros-Person` (absent = the configured user, unrestricted). That is **not authentication**.

| Method | Path | Body | Returns |
| --- | --- | --- | --- |
| GET | `/api/health` | | `{ok, llm, repos}` |
| GET | `/api/repos` | | `RepoInfo[]` (id, name, source `path`\|`git`, location, demo, last_scanned, open_drifts) |
| POST | `/api/repos` | `{location, name?}` | `RepoInfo`. `location` is a folder on the server's machine or a git URL (cloned shallow). 422 with a readable reason if it can't be added |
| DELETE | `/api/repos/{rid}` | | Stops watching: deletes stored results and any clone. A folder's files are never touched |
| GET | `/api/repos/{rid}/scan` | | Last `ScanReport` (scans if none yet) |
| POST | `/api/repos/{rid}/scan` | | Runs a scan → `ScanReport` |
| GET | `/api/repos/{rid}/drifts` | | `DriftListItem[]`, sorted by severity, then risk score, then title; all states; each with `viewer` and `risk` |
| GET | `/api/repos/{rid}/drifts/{id}` | | `DriftRecord` |
| POST | `/api/repos/{rid}/drifts/{id}/decision` | `{action: "update_doc" \| "update_code" \| "dismiss", reason?}` | `DriftRecord` |
| POST | `/api/repos/{rid}/drifts/{id}/send` | `{edited?: {line: string[]}}` | `DriftRecord` (`in_review`) |
| POST | `/api/repos/{rid}/drifts/{id}/approve` | | `DriftRecord` (`resolved`); files written, rescanned |
| POST | `/api/repos/{rid}/drifts/{id}/reopen` | | `DriftRecord` (`open`) |
| POST | `/api/repos/{rid}/drifts/{id}/flag` | `{reason: misread_doc\|misread_code\|no_conflict\|wrong_severity\|other, comment?, source?}` | `DriftRecord` (`disputed`, or `invalid` if the person may settle it) |
| POST | `/api/repos/{rid}/drifts/{id}/dispute` | `{uphold}` | `DriftRecord`: `true` → `invalid`, `false` → back to its earlier state |
| POST | `/api/repos/{rid}/drifts/{id}/assign` | `{to: person_id, note?}` | `DriftRecord` with `assignment`; the developer gets an inbox message. Leads only, own team only |
| GET | `/api/repos/{rid}/inbox` | | `InboxItem[]` addressed to the person asking, newest first |
| POST | `/api/repos/{rid}/inbox/{id}/read` | | `{ok}`: marks their messages about that drift read |
| GET | `/api/repos/{rid}/drifts/{id}/sources` | | `SourceView[]`: line window, hash, editor and GitHub links, `editable` |
| POST | `/api/repos/{rid}/drifts/{id}/edit` | `{path, start, end, lines, hash}` | `DriftRecord` (`change_drafted`). 409 if the file changed or isn't one of the drift's |
| GET | `/api/repos/{rid}/people` | | `{switchable, me, people}` |
| GET | `/api/repos/{rid}/overview` | | Totals and health per team (only the teams the person works in) |
| GET | `/api/repos/{rid}/claims` | | `{verified, unverified, flagged: claim_id[]}` |
| POST | `/api/repos/{rid}/claims/{claim_id}/flag` | as for a drift | `{ok}` |
| POST | `/api/repos/{rid}/feedback` | `{text_amount, usefulness 1-5, comment?, screen, density}` | `{ok}` |
| GET | `/api/repos/{rid}/feedback.csv` | | All UI feedback |
| GET | `/api/repos/{rid}/labels` | | `{flags, verdicts, decisions}` with the finding's signals |
| GET | `/api/repos/{rid}/graph` | | `{nodes: [{id, type: service\|route\|doc, label, detail, service?, services?, drift_ids, outside?}], edges: [{id, source, target, kind: exposes\|documents\|calls\|event\|drift, drift_id?, severity?, label?}]}` |
| POST | `/api/repos/{rid}/context` | `{question}` | `{question, services, answer[], drift_warnings: [{drift_id, title, severity, doc_says, code_does, doc, guidance}]}` (top 5 by severity) |
| POST | `/api/repos/{rid}/reset` | | Demo repo only (409 otherwise): restores the codebase and clears decisions → `ScanReport` |

Errors: 401 unknown person, 403 not allowed for this person (or foreign origin), 404 unknown repository or drift, 409 invalid transition (`detail` is a readable sentence), 422 the repository can't be read or scanned.

`/api/context` is the prototype of the planned MCP tool: what an AI coding assistant would receive before writing code. `guidance` depends on state (e.g. "Follow the code. A fix to the doc is waiting on David."; for broken calls, "Do not copy this call. Use POST /v2/refunds instead.").

`drifts`, `claims`, `graph` and `overview` return only what the person asking may see; a drift outside that is 403. See `workflow.md`.
