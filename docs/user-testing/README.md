# User test kit

Goal: learn what people think of the **amount of text**, and whether each role gets information they can act on.

Sessions are in person or by screen share: the app runs on your machine.

## Who

At least 2 per role if you can: developer, tech lead, product manager, engineering leader. Pick the closest "View as" person: Maya, Alex (or Priya for payments), David, Elena.

## Setup (before each session)

1. Start the backend and UI (see the repository `CLAUDE.md`). Use a copy of the demo so approvals don't change the repo's files:
   `STAVVROS_CODEBASE=<copy of acme-shop> STAVVROS_DATA=<empty folder> uvicorn stavvros_drift.api:create_app --factory --port 8100`
2. Between sessions press **Reset**. It clears decisions and keeps feedback.
3. Set "View as" to the participant's role.
4. Set the density for the first half: odd-numbered participants start **Compact**, even-numbered start **Detailed**.

## Script (30 minutes)

**Intro (3 min).** "We're testing the tool, not you. Think out loud. Nothing you click can break anything." Ask permission before recording. Don't collect more personal detail than their role.

**First look (2 min).** Show the home screen. "What is this telling you? What would you do first?"

**Tasks (15 min).** Do task 1 and 2 in the first density, switch, then do task 3 and repeat task 1 on a different drift. Don't help unless they are stuck for 60 seconds.

| Role | Task 1: understand | Task 2: act | Task 3: disagree or fix |
| --- | --- | --- | --- |
| Developer | "Is anything going to break your service?" | "Get the broken call fixed." | "You think the partial refunds drift is a mistake. Say so." |
| Tech lead | "What needs you today?" | "Settle the refund window." | "A teammate reported a result as wrong. Deal with it." (file one as Maya first; view as Priya) |
| Product manager | "Where does the product differ from your spec?" | "The product is right about refunds. Update the spec." | "Reword the sentence yourself instead of using the suggestion." |
| Engineering leader | "Which team would you talk to first, and why?" | "How much of the documentation can you trust?" | "Find the most dangerous problem and who owns it." |

**Density (5 min).** Show the same screen in both. "Which would you keep? What would you remove? What is missing?"

**Wrap up (5 min).** Ask them to fill in the **Feedback** button on the screen they used most, once per density.

## What to record

Per task: done without help (yes / partly / no), seconds, wrong turns, words they didn't understand, and one quote.

## Collecting results

- Feedback button → **Export feedback** (CSV: time, person, role, screen, density, text amount, usefulness, comment).
- **Export reports** (JSON): "this is wrong" reports, verdicts and decisions with the signals behind each finding.

Copy `results-template.md` for each round.

## Reading the results

With this few people, look for repeated problems, not averages. A screen that two or more people of a role call "too much" or "too little" is worth changing; then test again.
