# Design audit (internal)

A working list for iterating on the design, using Nielsen's ten usability heuristics. It is for the team only: nothing here appears in the product or in user sessions. This is an expert review, **not user evidence**.

Audited 2026-12-02: UI source, then a walkthrough in the browser on a throwaway copy of `acme-shop` (as David, Maya, Priya and Elena).

Severity: 3 blocks or destroys work · 2 causes errors or confusion · 1 cosmetic.

## Fixed this round

| Heuristic | Problem | Sev | Fix |
| --- | --- | --- | --- |
| 5 Error prevention | Reset wiped every decision with one click | 3 | Confirmation that says what is lost and kept |
| 5 Error prevention | "Approve (demo)" wrote into real files on non-demo repos | 3 | Renamed "Approve and write to file"; confirmation outside the demo; only the reviewer sees it |
| 8 Minimalist design | The assistant preview distracted from drift work | 2 | Removed |
| 9 Recover from errors | Error banner could not be retried or closed | 2 | "Try again" and close |
| 1 Visibility of status | No confirmation after an action | 2 | Short status message with the next step |
| 1 Visibility of status | Skipped files and failed pulls were invisible | 3 | Warnings beside the scan time |
| 2 Match the real world | AST, LLM, fingerprint, "(none)", "Matches" | 2 | "Exact check", "Interpreted, verify it", "ID", "Nothing", "Still true" |
| 2 Match the real world | A product manager read code wording and rule names | 2 | "Spec says / Product does"; evidence closed and rule details hidden |
| 7 Flexibility | No search; everyone saw everything | 2 | Search, Mine / All, team filter, role views |
| 6 Recognition over recall | Shortcuts and the divider were undiscoverable | 1 | Help panel; `/` focuses search |
| 10 Help | No explanation of severity, dismiss or certainty | 2 | Help panel |
| 3 User control | No way to say Stavvros was wrong | 3 | "This is wrong", separate from Dismiss, reversible by a lead |
| 1 Visibility of status | A lead's headline counted drifts they could only watch | 2 | Counts what waits on them; "N more affect you" (found in walkthrough) |
| 7 Flexibility | Reports awaiting a lead were buried in "In progress" | 2 | Anything waiting on the viewer is in "To decide" (found in walkthrough) |
| 4 Consistency | "Send to David" shown to David | 1 | "Send to your review" |
| 8 Minimalist design | List tabs clipped with a scrollbar at narrow widths | 1 | Scrollbar hidden; tabs scroll |

## Open

| Heuristic | Problem | Sev |
| --- | --- | --- |
| 8 Minimalist design | The top bar wraps to two rows at 1280px and three at 800px | 2 |
| 2 Match the real world | Overview "Oldest" is when Stavvros first saw it, not how long it has been wrong | 2 |
| 4 Consistency | "Still true" and the system map ignore the viewer's role | 1 |
| 1 Visibility of status | After a merge, Evidence still shows the text from before the fix | 2 |
| 3 User control | A merged fix cannot be undone from the UI | 2 |
| 4 Consistency | Switching list tabs keeps the previous drift in the detail pane | 1 |
| 1 Visibility of status | Long scans show only a spinner | 2 |
| 7 Flexibility | The system map is not usable by keyboard | 2 |

## Not yet checked in a browser

The two confirmation dialogs, the Help panel, the `/` shortcut, adding a repository, GitHub links, and any screen reader.

## Questions only users can answer

Is Compact enough to decide from, or do people open Evidence every time? Does "Interpreted, verify it" make them check? Do they understand Dismiss versus "This is wrong"? See `user-testing/`.
