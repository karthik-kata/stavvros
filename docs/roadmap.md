# Known gaps and next steps

## Limitations today

- **No real model verified.** The Gemini backend has not been run with a real key, and the other classes in `docs/llm.md` are sketches. The default stand-in's regexes are tuned to acme-shop's wording.
- **Service-to-service checks read simple code only.** Payloads built at runtime, Pydantic objects passed as `json=body.model_dump()`, nested fields and response lists are skipped.
- **Python/FastAPI only.** The extractor understands FastAPI routers, Pydantic models, `Enum`s, `httpx` clients, `publish(...)` and `@subscribe(...)`. Other frameworks and languages need new extractors producing the same `CodeFact` kinds.
- **Markdown docs only**, with endpoint tables in a fixed column format and enum lists in one line. No Google Docs, Notion or Confluence.
- **Retrieval is keyword overlap.** Fine for a small codebase; a large one needs embeddings or symbol-aware search.
- **One constant per claim.** Rules implemented across several values or functions are judged only through the best-matching fact.
- **Review is simulated.** "Send" writes a diff file; "Approve" writes to disk. No PRs, webhooks or notifications.
- **No sign-in.** "View as" shapes views and is not security. The API is limited to this machine's UI origin and host, but anything running locally can still use it.
- **Risk weights are hand-set** and unvalidated.
- **Full rescans.** Every scan recomputes everything; see "Not built yet: incremental scans" in `docs/repositories.md`.
- **Service discovery is a heuristic** for repos without `stavvros.json` (FastAPI only).
- **Path-parameter names** are ignored when matching routes (`{id}` = `{order_id}`), which avoids the false positives of the old engine but would miss a genuine parameter rename.

## Next steps, roughly in order

0. Incremental scans: hash files, re-extract and re-judge only what changed (`docs/repositories.md`).
1. Run the user test kit (`docs/user-testing/`) and iterate on `docs/usability-audit.md`.
2. Run Gemini with a real key, evaluate it against acme-shop, tune the prompts, and write a looser test suite for it.
3. Build an accuracy set from real repos, seeded by the "this is wrong" reports.
4. Git integration: scan on push, open the drafted change as a PR, resolve on merge.
5. Expose `/api/context` as an MCP tool so coding assistants get drift warnings while they work.
6. Real sign-in (a new `IdentityProvider`), deployment, CI.
7. Rank code *changes* by danger (needs git diffs and incremental scans), then a fast model behind `RiskScorer`, escalating high-risk or uncertain items to a stronger model.
8. Doc sources beyond markdown; a second language extractor; class-based config values.

## Prior work (in `archive/`)

- `backend/`, `frontend/`: the first prototype: knowledge graph of teams/services/APIs/docs, four regex/AST drift rules, one-click reconcile. Its drift engine had known bugs (0-based doc line numbers, node drift status never reaching the API, reconcile not persisting).
- `frontend-demo/`: static mock of the wireflow UI shown to the mentor on Oct 30.
- `mentor-demo/`: storyboards, wireflow and "how drift detection works today" page.
- `problem.md`, `USER_STORIES_AND_WIREFRAMES.md`, `CURRENT_PROCESS.md`: problem statement, interview notes, personas and user stories, and the old process description.
