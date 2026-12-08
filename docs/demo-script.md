# Demo script (about 5 minutes)

## Before you start

```bash
./start.sh --offline   # from the repository root
```

1. **Tab 1** is the one that opens. Choose **Elena · Leadership** under *View as*.
2. **Tab 2:** open http://localhost:5175/?as=maya in a new tab or window. Side by side works best.
3. Check the repository picker says **acme-shop**. Press **Reset demo** if you practised: 23 open drifts.

## One line to open with

"Docs say one thing, code does another, and nobody notices until something breaks. Stavvros finds those places and gets them to the person who can fix them."

## The flow

| # | Who | Do | Say |
| --- | --- | --- | --- |
| 1 | Elena | **Overview** | Four teams, where the risk is |
| 2 | Elena | **System map** | Leadership sees all eight services |
| 3 | Tab 1 → Alex | **System map** | A tech lead sees their two services and what those touch |
| 4 | Tab 2, Maya | **System map** | A developer sees only checkout. Faded boxes belong to others |
| 5 | Alex | **Drift** → *Broken call: POST /v1/refunds does not exist* → **Delegate** → note "Refunds are failing, can you fix this today?" → **Send request** | The lead hands it to the owner of the service |
| 6 | Maya | Within a few seconds: pop-up and **Inbox 1**. Open it | The developer gets the request with the note |
| 7 | Maya | **Point the caller at /v2/refunds** → **Send to Alex** | The fix goes back for review |
| 8 | Alex | **Inbox** → **Approve and write to file** | It is written to the code and re-scanned: **Resolved** |
| 9 | Maya | Pop-up: approved | Loop closed |

Optional, if there is time: as **David**, open *Refund window: 30 days → 14 days* → **Product is right: update the spec** → **Send to your review** → **Approve and write to file**.

Use *Broken call* for step 5. It has a ready-made code fix, so the review loop works; findings such as *Request missing currency* only open an issue.

## If asked

| Question | Honest answer |
| --- | --- |
| Is this AI? | Most checks are exact comparisons of parsed code. Prose is read by a model; this demo runs an offline pattern-matching stand-in. |
| Is the access control real? | The rules are enforced by the server, but "View as" lets anyone pick a person. Real sign-in is the next step. |
| Do requests go to email or Slack? | No. The inbox lives inside Stavvros. |
| Does it work on any repo? | Python (FastAPI) services with Markdown docs. |
| How accurate is it? | It finds all 23 drifts planted in the demo codebase. It has not been measured on real repositories. |
| Does it open PRs or tickets? | Not yet. Approved fixes are written to the local files. |

## If something goes wrong

- Odd state, or already resolved: **Reset demo** (clears requests too).
- The other tab has not updated: click into it, or reload.
- Page will not load: Ctrl+C in the terminal and run the start command again.
- "Nothing could be checked": the wrong repository is selected.
