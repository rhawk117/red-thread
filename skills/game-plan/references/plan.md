# The plan

A plan is one Markdown file, `PLAN`, at `.red-thread/tickets/<plan-id>/plan.md`: the plan of one ticket. `PLANNER init` writes its frontmatter and its headings, and you write everything else by hand. The frontmatter holds what a script reads; the sections hold what a person reads. `PLANNER check --plan PLAN` reads the file and names every fault with its fix, and changes nothing. The consistency check below finds what the script cannot.

## Frontmatter

| Key | What it holds | Who writes it |
| --- | --- | --- |
| `id` | the plan's id, the name of its directory | init; never change it. Another plan starts with init, never as a copy of this one |
| `title` | what the ticket delivers, in one line; the title of its issue | init, from `--title`; you, when a redirect or a revision changes what the ticket delivers, in the `# ` heading below the frontmatter as well |
| `status` | `draft` until the owner accepts the plan at the gate, then `accepted`, and `draft` again while an accepted plan is being revised; `done` once the work has landed | you, at the gate, on a revision and at the close |
| `revision` | 1 at first; one more for each change after the owner accepted it | you, with a line under Changes |
| `created` | the day init ran | init; never change it |
| `head` | the commit the plan was written against. The issue names it, and shows beside a fact found at another commit which one that was | init; you, on a revision that checked the cases again |
| `cases` | each case the plan rests on, by alias: `C1: <case-id>` | init, from each `--case` in order. To rest on another case later, add it with the next alias |
| `lights` | `"on"` or `"off"` with the quotes, asked at the gate; `null` until then | you, at the gate |
| `branch` | the branch the ticket is built on; `null` means a branch named after `id`. The issue names it, and the pull request is found by it, so it stays the same once published | you, only when the owner wants another name |
| `epic` | the id of the epic this ticket belongs to, `null` for a ticket on its own | you, when the ticket comes from an epic; that ticket's `plan` in `epic.md` names this plan in return |
| `issue` | the address of the ticket's issue, `null` until it is published | you, from the address `gh issue create` prints |

Write `lights: "on"` with the quotes: YAML reads a bare `on` or `off` as true or false, and check refuses it. Leave a key you do not change as init wrote it, and add none: check refuses an unknown key.

## Sections

The headings come from init, in this order, and check refuses a plan that drops one, repeats one or adds one of its own. Intent, Approach, Acceptance and Tasks must have text before check passes; Interface, Invariants, Non-goals, Risks and Changes may stay empty. Only the title stands above the first `##` heading, and Risks holds nothing but risks, or None. Put an HTML tag or a type such as `List<Job>` in backticks that open and close on one line, with the whole web address when the tag is part of one, and put a sample in a fence instead of an indent: check refuses a tag outside code, because GitHub drops it or acts on it.

| Section | What it holds |
| --- | --- |
| Intent | what the ticket changes, in one paragraph |
| Approach | the strategy, and why it beats the alternative the owner considered |
| Interface | the public surface the ticket adds or changes, when the owner asked for a preview of it |
| Invariants | what must stay true after every task, one `- ` line each, with what shows it |
| Non-goals | what the ticket leaves out, one `- ` line each, with its reason |
| Acceptance | the criteria, one `- ` item each, ending with the finding ids of the findings that require it. A long one may wrap onto indented lines: a line that starts at the margin after a blank one is no longer part of it |
| Tasks | the work, numbered in the order it is done |
| Risks | what could go wrong, empty until the review and the risk dialog |
| Changes | one line per revision after the first, saying what changed and the decision behind it |

A finding id names a case finding through its case's alias: `C1.e4`, or `C2.T1.e2` for finding e2 of thread T1. Check reads every finding id in the body: it must be a finding of its case, and outside Changes one that no later finding retired. Write each id in full, as `(C1.e1, C1.e3)`: check refuses `(C1.e1, e3)` and `(C1.e1-e3)`, because it would read only the first. A criterion's finding ids must also be a `decision` or a `known`.

## Example

```markdown
---
id: 20261126-cap-retries
title: Cap the attempts of each job
status: accepted
revision: 2
created: 2026-11-26
head: 1a2b3c4
cases:
  C1: 20261126-retry-pool
  C2: 20261126-retry-limit
lights: "on"
branch: null
epic: null
issue: null
---

# Cap the attempts of each job

## Intent

Retries stop starving the job pool: a job gives up after a fixed number of attempts, so new jobs keep their share of the workers.

## Approach

Cap the attempts of each job where the retry decision is made, and keep retries in the shared pool (C1.e2). A separate retry pool was considered and set aside by the owner.

## Interface

## Invariants

- The test suite passes after each task, shown by the repository's own test command.

## Non-goals

- A separate pool for retries: the owner chose to keep one pool (C1.e2).
- Documenting the limit for operators: a ticket of its own, for a later plan.

## Acceptance

- A job that fails five times is not run a sixth time. (C1.e1, C2.e1)
- A job dropped after its last attempt is logged with its id. (C1.e3)

## Tasks

1. Count each attempt on the job record, where the retry decision is made.
2. Drop a job from the queue once its fifth attempt fails.
3. Log each dropped job with its id.

## Risks

- R1: A job dropped after its last attempt leaves the queue without a trace.
  - signal: a job leaves the queue with no error in the log
  - tasks: 2, 3
  - handling: mitigate, by the second criterion

## Changes

- r2: the cap moved from three attempts to five, as the owner decided after the review (C2.e1).
```

## Writing each section

From mightymodels `game-plan`, unless marked otherwise.

- **Altitude is not vagueness.** The plan says what and where, and what outcome shows it done. A task says what changes and where, never the code; detail waits until the task starts, against the code as it is then.
- **A criterion is an observable outcome sentence**: what a person or a test can see happen, with no ids and no commands, then its finding ids in parentheses. "Asking for a job that does not exist returns a not-found message instead of a stack trace" is one. "Error handling works correctly", "handles errors appropriately" and "is consistent with the rest of the code" are not: rewrite them or drop them. One to four criteria; a ticket that needs more is two tickets (break-it-down).
- **A task** is one change a reviewer could check alone, in the order it is done, and leaves the repository passing. Cut them by the `red-thread:break-it-down` skill.
- **An interface** is what callers will see: signatures, types, error cases and the names of the tests, as the `red-thread:blueprint` agent returned it. It says nothing about the internals. It stays empty unless the owner asked for the preview. Keep it under 40 lines, because the issue shows it whole. Close every code block, and outside one start no line with `## `, which check reads as a section heading.
- **An invariant** says what shows it holds: a test, a CI job or a read, in words. An invariant without that is a wish.
- **A non-goal** carries its reason, so a later session does not reopen it.
- **A risk** is one `- R<n>:` line with its subject named in full, then three nested lines: `signal`, the `tasks` it touches (only their numbers, `2, 3`, or `all`), and the `handling` the owner chose (`accept`, `mitigate, by` the criterion or task that does it, or `you intervene`). A risk no reviewer named ends its `- R<n>:` line with `(not reviewed)`, the one place for that mark, because check refuses a fourth nested line. The `red-thread:risk-register` skill says how each is found and chosen.
- **No `path:line` in plan text.** A line number goes stale with the first task that lands and is trusted anyway. The citations live in the findings, and the plan reaches them through finding ids.

## From the interview

From mightymodels `game-plan`. Lift what the cross-examine interview settled into the plan before you write anything of your own:

- A decision becomes the approach, an invariant, a non-goal or a criterion. A decision that fits none of these is a task, or a sign that the work is more than one ticket.
- A verified fact becomes ground a criterion rests on, through its finding id.
- An open question or an assumption goes on a list for the risk dialog, which adds it after the reviewer's risks, as risk-register describes. It stays out of the plan until then.

## Consistency check

From mightymodels `game-plan`. Run it before the owner sees the plan, together with `PLANNER check --plan PLAN`. Each item is a yes or no question.

- The plan has one to four criteria, and each is an observable outcome sentence.
- Each criterion follows from the findings it names: read each one on the board. A finding that says less than the criterion promises means a narrower criterion or a question for the owner.
- Every decision on the boards that bears on the intent shows in the plan as the approach, an invariant, a non-goal or a criterion, and nothing in the plan contradicts one.
- Every task can be done in the order written, and each criterion is met once the last task lands.
- Once risk-register has run, every open question and assumption from the cross-examine interview is a risk.
- No task does what a non-goal excludes.
- Every invariant says what shows it, and every non-goal its reason.
- Before the review, Risks is empty and `lights` is `null`. After risk-register, every risk has a signal someone can see while the work runs, the tasks it touches, and the handling the owner chose.
- No plan text carries a `path:line`.
- When Interface has text, every criterion can be met through the surface it shows, and no task contradicts it.

## Showing the plan

Write the owner a message before you open the gate's dialog. It gives the path of PLAN and the plan, section by section as the file holds it, with each finding id followed by its finding's kind: `(C1.e1 known, C2.e1 decision)`. When the plan revises an accepted one, open with what changed since that revision.

## Revising

A plan is edited in place. Until the owner accepts it, edit it freely. Git does not track `.red-thread/`, so an accepted plan is copied aside first, and it is a draft while you edit it: publish refuses a draft, so nobody is sent a text the owner has not accepted.

- **Before the first edit**, copy PLAN with `cp 'PLAN' 'PLAN.accepted'`, then set `status: draft` in PLAN. When PLAN is a draft and `PLAN.accepted` is there already, a revision was left unfinished, and that file is the only copy of what the owner accepted: do not copy over it. List in your message what differs in the title and in each section, old beside new, and what the issue says now when `issue` is set. Then ask whether to carry on with that edit or to put the accepted text back first. Beside an accepted PLAN, the file belongs to a revision that was finished: copy over it.
- **Once the change stands**, and not before, set `status: accepted`, add one to `revision` and write one line under Changes.
- **To undo the edit**, put the copy back with `mv 'PLAN.accepted' 'PLAN'` and run `PLANNER check --plan PLAN`. When check then names a finding that was retired for the change, look at what retired it:
  - A `decision`: record the owner's choice to keep the plan as a `decision` that supersedes the new one, and name that id in the old one's place. That is a revision with its own line under Changes, and it needs no gate, because the owner has just chosen this text: keep `lights` as it was and set `status: accepted`.
  - A `known`: the plan rested on something that proved false, so the accepted text cannot stand as it was. Leave the `known` live, because it is true whatever the owner decides about the plan. Tell the owner which criterion rests on the false fact, and ask what it should rest on or whether to drop it. The answer is a `decision` that supersedes nothing, and a revision that goes through the gate.

The line under Changes is `- r<n>: what changed, and the decision behind it (C1.e9)`. When the cases were checked again for the change, set `head` to the commit they were checked at (`git rev-parse --short HEAD`). The Changes lines are the plan's only history: write each so a reader who never saw the earlier text knows what it said. A line keeps the finding id it was written with, also when a later decision replaces that finding. After the change, and after an edit was undone, a plan with an `issue` goes through the `red-thread:publish-issues` skill again, so that the issue says what the plan says and a comment that put it on hold gets its answer.
