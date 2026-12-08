# Decision workflow

`drift-service/stavvros_drift/workflow.py`.

## States

```
open ──decide(update_doc | update_code, fix drafted)──► change_drafted ──send()──► in_review ──approve()──► resolved
open ──decide(update_code, no code patch possible)────► issue_open
open ──decide(dismiss, reason)────────────────────────► dismissed

reopen(): change_drafted | in_review | issue_open | dismissed ──► open
any active state ──(next scan no longer finds the drift)──► resolved
resolved ──(a later scan finds it again)──► new record in open
```

Active states: `open`, `change_drafted`, `in_review`, `issue_open`.

| Call | Allowed from | Effect |
| --- | --- | --- |
| `decide(id, action, reason)` | `open`, `change_drafted` | `dismiss` needs a reason → `dismissed`. Otherwise copies `finding.fixes[action]` into `record.change` → `change_drafted`; if that fix is null, writes `issues/<id>.md` → `issue_open` |
| `send(id, edited)` | `change_drafted` | Applies optional line edits to `change.hunks[*].add`, writes `changes/<id>.diff` → `in_review` |
| `approve(id)` | `in_review` | Writes the change into the scanned codebase (`_apply`), marks `resolved`, rescans. Stand-in for a reviewer merging a PR |
| `reopen(id)` | anything except `resolved` | Clears decision, change and issue → `open` |
| `reset()` | — | Restores every top-level entry of the codebase from `pristine/`, deletes issues and changes, clears records, rescans |

The current user (`Settings.user_name`, default Alex) is recorded on decisions.

## Persistence and rescans

`Workflow.scan()` merges each scan with the stored records (`store.py`) by fingerprint:

- new fingerprint (or one previously `resolved`) → new record, `open`, timeline "Detected";
- known fingerprint → keep state and history, refresh `finding`;
- known, active, and missing from this scan → `resolved` ("No longer detected").

So a dismissal persists across scans and restarts, and an issue closes itself once the code changes.

## Reporting a wrong result

"Dismiss" means the drift is real and accepted. "This is wrong" means Stavvros made a mistake.

```
open | change_drafted | in_review | issue_open | dismissed ──flag()──► disputed ──resolve_dispute(true)──► invalid
                                                                          └──resolve_dispute(false)──► earlier state
flag() by someone who may settle it ──► invalid directly
invalid ──(doc or code value changes)──► open
```

`disputed` is active; `invalid` is closed and assistants are no longer warned. `reopen()` does not apply to either. Matches can be flagged too (stored, no state).

## Who may do what

Only `permissions.py` decides, from a `Principal` (`identity.py`). "Involved" means the drift is in their service, their doc, their route or their calls.

| Role | When involved | Otherwise |
| --- | --- | --- |
| developer | decide, dismiss, edit doc and code, send, reopen | flag |
| lead | the same, plus settle reports | flag |
| pm (own specs) | update doc or ask for a code fix, edit doc, send, reopen | flag |
| exec | flag | flag |
| admin (no person named) | everything | |

The named reviewer of a change may approve it or send it back.

People come from `people` in `stavvros.json` plus every service owner (as lead); a repo naming nobody gets four generic viewers.

**Adding a login:** subclass `IdentityProvider`, return a `Principal` from a verified session or token, set `STAVVROS_IDENTITY=module:Class`, and have `drift-ui/src/api.ts` send the credential. `switchable = False` hides "View as". `scan`, `context`, `feedback.csv`, `labels`, and repository add/remove do not check identity yet; a real login must cover them.

## Hand edits

`edit()` accepts a replacement for a line range of one of the finding's files, checks the file hash, trims it to the changed lines and stores it as the drafted change. It then follows send → approve like any other.

## Incomplete scans

If a code file or doc could not be read, or the model failed on it, drifts that depend on it are **not** auto-resolved, and the report lists warnings.

## Applying changes (`_apply`)

- Hunks are applied bottom-up. Each hunk's `remove` lines must still match the file, otherwise `WorkflowError` ("changed since the fix was drafted"); rescan and redraft.
- `creates_file`: write the new doc; if another approved change already created it, only the new table row is appended after the doc's last endpoint table.

Fixing one drift can surface another. Example: approving the `/cancel → /void` doc fix makes the route match, which then reveals that the doc lists 2 of the 7 response fields (a new low-severity `fields_changed`). This is expected and makes a good demo moment.

## Errors

`WorkflowError` → HTTP 409 with a readable message; unknown id → 404. The UI shows the message above the action area.

## Not built yet

- Real review: sending creates a diff file, not a PR. Approval is a demo button. A Git integration would open a PR to the doc or code repo and resolve on merge via webhook.
- Notifications to owners.
- Real sign-in (see "Who may do what").

## Who sees what

Decided in `permissions.py` (`can_see`, `visible_services`). Leadership sees everything. A tech lead sees drifts on the services they lead; a developer, on their own service; both also see drifts in services they call, and anything assigned or sent to them for review. A product manager sees drifts against their own specs. The system map shows your services in full and direct neighbours as single faded boxes. With `ViewAsIdentity` this shapes the views; it is not security.

## Delegation and the inbox

A lead may delegate an `open`, `change_drafted` or `issue_open` drift on a service they lead to a developer on their team. The assignee can then see and act on it. Messages are stored on the drift record (`assigned`, `review_requested`, `approved`, `returned`), so Reset clears them. Acting on a drift marks your messages about it read. The UI polls the inbox every 3 seconds.
