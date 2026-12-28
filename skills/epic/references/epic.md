# The epic

An epic is one Markdown file, `EPIC`, at `.red-thread/epics/<epic-id>/epic.md`. `EPICS init` writes its frontmatter and its headings, and you write everything else by hand. `EPICS check --epic EPIC` reads the file with its cases and its tickets' plans, an accepted plan as strictly as its own check does, names every fault with its fix, and changes nothing. The consistency check below finds what the script cannot.

## Frontmatter

| Key | What it holds | Who writes it |
| --- | --- | --- |
| `id` | the epic's id, the name of its directory | init; never change it. Another epic starts with init, never as a copy of this one |
| `title` | the goal of the work, in one line; the title of its issue | init, from `--title`; you, when a redirect or a revision changes the goal, in the `# ` heading below the frontmatter as well |
| `status` | `draft` until the owner accepts the cut, then `accepted`, and `draft` again while an accepted cut is being revised; `done` once every ticket has landed | you, at the gate, on a revision and at the close |
| `revision` | 1 at first; one more for each change after the owner accepted it | you, with a line under Changes |
| `created` | the day init ran | init; never change it |
| `head` | the commit the epic was written against | init; you, on a revision that checked the cases again |
| `base` | the branch the work lands on | init, from `--base` |
| `cases` | each case the epic rests on, by alias: `C1: <case-id>` | init, from each `--case` in order |
| `issue` | the address of the epic's issue, `null` until it is published | you, from the address `gh issue create` prints |

Add no key: check refuses one it does not know.

## Sections

| Section | What it holds |
| --- | --- |
| Intent | what is different once every ticket has landed, in one paragraph. It opens the issue, so write it for a reader who never saw the case |
| Non-goals | what the whole of the work leaves out, one `- ` line each, with its reason |
| Tickets | one block per ticket |
| Changes | one line per revision after the first, with the decision behind it |

Intent and Tickets must have text, and only the title stands above the first `##` heading. A finding id has to be a finding of its case, and outside Changes a live one. Write each id in full, in a ticket's block as well: `(C1.e1, C1.e3)` and not `(C1.e1, e3)`, which check refuses. Put an HTML tag or a type such as `List<Job>` in backticks that open and close on one line, with the whole web address when the tag is part of one, and put a sample in a fence instead of an indent: check refuses a tag outside code, because GitHub drops it or acts on it. A line under Changes keeps the id it was written with, also when a later decision replaces that finding.

## A ticket

A heading with the ticket's slug, then one `yaml` block and nothing after it:

| Key | What it holds |
| --- | --- |
| `delivers` | what is there once this ticket lands, in one sentence |
| `why` | the reason it is a ticket of its own, ending with the ids of the findings that ask for it, each a `decision` or a `known` |
| `worktree` | the worktree it is built in, as a slug |
| `owns` | the paths it may change, from the repository root: a file, a directory with everything below it, or a pattern with `*`, `?` and `**`. Give each path its own item: check refuses `[ ]` classes and several paths in `{ }`, and two worktrees that can both change one path. The paths of a ticket that landed or was dropped are free again |
| `after` | the slugs of the tickets it needs, in the same worktree; leave it out when there are none |
| `plan` | the id of its plan, `null` until it has one. The plan's `epic` names this epic, and check refuses either half without the other |
| `dropped` | the reason, once the ticket is no longer wanted; leave it out until then. A plan of this epic that has an issue and has not landed needs a block that names it, so check asks for one with `dropped` when no ticket does |

The block is YAML. Write a value as a `|-` block whenever it quotes code or a command, or holds a colon, a `#`, a quote mark or a bracket, or starts with a sign: the key, then `|-`, then the text indented on the next line. In a list such as `owns`, put a path that starts with `*` in quotes: `owns: ["*.md"]`. An issue number is the usual trap: everything after ` #` is a comment in YAML, and check refuses the sentence it would cut.

A slug is lowercase words joined by hyphens. It names the ticket in the epic, so say what the ticket is: `count-attempts`, not `ticket-1`. Within a worktree the stack follows `after`, and tickets with no order between them keep the order of the file.

## Example

````markdown
---
id: 20261127-stop-endless-retries
title: Stop endless retries
status: accepted
revision: 1
created: 2026-11-27
head: 1a2b3c4
base: main
cases:
  C1: 20261126-retry-pool
issue: null
---

# Stop endless retries

## Intent

A failing job can no longer keep a worker busy without end: it gives up after five attempts, an operator can see that it did, and the guide says how to restart a stuck worker.

## Non-goals

- A separate pool for retries: the owner chose to keep one pool (C1.e2).

## Tickets

### count-attempts

```yaml
delivers: Each job carries the number of times it ran.
why: The cap needs a count, and the count can land alone. (C1.e1)
worktree: queue
owns: [src/jobs/record.py, tests/jobs/test_record.py]
plan: 20261127-count-the-attempts
```

### stop-at-the-cap

```yaml
delivers: A job that failed five times is not run again.
why: The owner set the cap at five attempts. (C1.e2)
worktree: queue
owns: [src/jobs/retry.py, tests/jobs/test_retry.py]
after: [count-attempts]
plan: null
```

### show-spent-jobs

```yaml
delivers: The status page lists the jobs that gave up.
why: The owner wants operators to see a dropped job without reading logs. (C1.e3)
worktree: queue
owns: [src/status/]
after: [stop-at-the-cap]
plan: null
```

### restart-guide

```yaml
delivers: The operator guide says how to restart a stuck worker by hand.
why: The owner wants the guide now, and it needs none of the new code. (C1.e4)
worktree: guide
owns: [docs/operators.md]
plan: null
```

## Changes
````

## Consistency check

Run it before the owner sees the epic, together with `EPICS check`. Each item is a yes or no question.

- Every decision in the cases that bears on the intent is delivered by a ticket or named under Non-goals.
- Each ticket's reason follows from the findings it names.
- Once every live ticket has landed, the intent is true, and no ticket could be left out without making it false.
- The repository passes after each ticket, in the order `EPICS check` prints.
- Each ticket could be explained to a reviewer in one breath and has one to four things to promise.
- Every path under `owns` exists in the tree or is one the ticket creates, and tests are listed beside the code they cover.
- A ticket that needs something from another worktree has said so by joining it.

## Showing the epic

Write the owner a message before you open the gate's dialog. It gives the path of EPIC, then the intent, then one group per worktree with its tickets in the order check printed: the slug, what it delivers, why, and the paths it owns, each finding id followed by its kind. Say which worktrees can run at the same time and what each ticket waits for. Say whether a reviewer read the cut as it stands, an earlier one or none, what changed because of it, and which findings the owner left as they are. End with the non-goals. When the epic was accepted before, open with what changed since that revision.
