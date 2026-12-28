# red-thread-plans

The plan side of red-thread: the plan of one ticket, a Markdown file whose acceptance criteria are required by decisions and known facts recorded in one or more investigations (cases), the epic, a Markdown file that cuts larger work into tickets, and the briefs a published ticket is handed out with. It depends on `red-thread-casefile` to read the cases a plan cites, and never writes into a case directory.

The skills run it through `bin/redthread-plan`, `bin/redthread-epic` and `bin/redthread-brief`, which start it with `uv run --no-project` so that nothing is installed into the repository under investigation.

## The plan file

A plan lives beside the cases, in the repository under investigation:

```text
.red-thread/tickets/<plan-id>/plan.md
```

A plan id is the UTC date and a slug of the title, such as `20261126-cap-retries`. A secret in the title or in `--slug` is redacted before the slug is built from it, here and in the id of an epic. `check` still refuses a title that holds a secret. The file opens with YAML frontmatter between `---` lines, which the scripts read, and the body holds the sections a person reads:

```markdown
---
id: 20261126-cap-retries
title: Cap the attempts of each job
status: draft
revision: 1
created: 2026-11-26
head: 1a2b3c4
cases:
  C1: 20261126-retry-pool
lights: null
branch: null
epic: null
issue: null
---

# Cap the attempts of each job

## Intent
## Approach
## Interface
## Invariants
## Non-goals
## Acceptance

- A job that fails five times is not run a sixth time. (C1.e1, C1.e2)

## Tasks
## Risks
## Changes
```

`status` is `draft`, `accepted` or `done`. `lights` is `"on"` when the owner is in the loop while the work runs and `"off"` when they are away, written with the quotes because YAML reads a bare `on` or `off` as a boolean. `cases` gives each case the plan rests on an alias, and a finding id names a finding through it: `C1.e4` is finding `e4` of case C1, and `C2.T1.e2` is finding `e2` of thread T1 in case C2. Each `- ` item under Acceptance is a criterion, wrapped lines included, and ends with the finding ids of the live `decision` or `known` findings that require it. `branch` names the branch the ticket is built on, and `null` means one named after the plan's id. `epic` is the id of the epic the ticket belongs to, and `issue` the address of its GitHub issue.

The plan is edited in place. Once it is accepted, each change adds one to `revision` and a line under Changes.

The section headings, in order, and the ones `check` refuses to find empty are in `src/red_thread_plans/assets/outline.yaml`.

## Commands

| Command | What it does |
| --- | --- |
| `init --title T --case ID [--case ID ...] [--slug S] [--root R]` | writes `plan.md` with its frontmatter and its section headings, and prints its path. It refuses no case, a case that is not under `.red-thread/`, and a plan that exists already |
| `check --plan PATH` | reads the plan, or the `plan.md` in a directory, against its cases and names every fault with its line and its fix. A sound plan then has its issue body judged as `publish` would, for its length, for secrets and for HTML tags outside code. It writes nothing |
| `publish --plan PATH` | writes the issue body to `out/issue.md` beside the plan and prints the `gh` commands that bring the issue in step. It refuses a draft, a plan that belongs to an epic, a body over its line budget or over the 65,536 characters GitHub takes, a body with an HTML tag outside code, and a title or a body that holds a secret |
| `close --plan PATH` | prints the `gh` command that closes the issue once the pull request of the plan's branch has reached the default branch, directly or through another branch |

`publish` and `close` read GitHub through `gh` and change nothing there. Run the commands they print from the main checkout, which the first line names, or from a worktree of it, and call them again until they print none. `in step: no command to run` means that GitHub says what the files say. When something waits, or the owner has to know something, the first line is `no command to run now: read what stands below`.

Each body ends with a comment that holds a digest of the text above it. When the body on GitHub no longer matches its own digest, somebody edited it there, and `publish` says so beside the command that would replace it. A command that replaces a title or a parent, or takes a dependency away, says what GitHub has now.

A body can cite a path under `.red-thread/`, such as a script that proved a finding. The body says once that such a path is a file in the planner's checkout and is not in the repository.

A pull request from a fork never closes an issue, because its branch can have any name, and neither does one that merged before the plan was written. `close` names it and leaves the question to the owner. A plan whose finding was replaced after the work was agreed can still be closed.

`check` stops at the first fault that keeps it from reading the file, and says what to write instead and, where one line is wrong, on which line. Such a fault is an unknown key, a value of the wrong kind such as a bare `lights` value, a value that a ` #` cuts short, because YAML starts a comment there (quote it), a key that stands twice in one block, of which YAML would read the last, and a code block that never closes. A heading inside a closed code block is text.

A plan that can be read is checked whole. `check` refuses:

- **In the frontmatter:** an `id` that is not the name of the directory the file is in, which is what a copy of another plan has, no case, an alias that is not `C` and a number, a case given as a path, a case missing from `.red-thread/`, an accepted or done plan with no `lights`, a title or a branch GitHub would refuse, and an `issue` that is not the address of a GitHub issue.
- **In the headings:** a section heading that is missing, unknown or repeated, text above the first `##` heading other than the title, and Intent, Approach, Acceptance or Tasks left empty.
- **In the finding ids, anywhere in the body:** an id that is unknown, shortened as in `C1.e1, e3` or `C1.e1-e3`, or misspelled as in `c1.e1` or `C1.e03`, and outside Changes the id of a finding that was replaced, unless the plan is done.
- **Under Acceptance:** no criterion, a criterion with no finding id, an id without its case such as a bare `e3`, and the id of a finding that is not a `decision` or `known`.
- **Under Risks:** text that is neither a risk nor one of its parts, two risks with one number, a risk without its three parts, a handling that is not accept, mitigate or you intervene, and a `tasks` that holds more than the numbers of tasks in the plan or `all`.

## The epic file

```text
.red-thread/epics/<epic-id>/epic.md
```

The frontmatter holds `id`, `title`, `status`, `revision`, `created`, `head`, `base` (the branch the work lands on), `cases` and `issue`. The sections are Intent, Non-goals, Tickets and Changes, from `src/red_thread_plans/assets/epic.yaml`. Each ticket is a heading with its slug over one block:

````markdown
### stop-at-the-cap

```yaml
delivers: A job that failed five times is not run again.
why: The owner set the cap at five attempts. (C1.e2)
worktree: queue
owns: [src/jobs/retry.py, tests/jobs/test_retry.py]
after: [count-attempts]
plan: 20261127-stop-at-the-cap
```
````

A worktree is one git worktree and one stack of pull requests, in the order `after` gives. The issue of a ticket is blocked by the ticket directly below it, by the nearest one below that has not landed, which is the one it is cut from, and by those `after` names. `plan` is `null` until the ticket has a plan, and that plan names the epic in return. A ticket that is no longer wanted keeps its block and gets `dropped` with the reason.

| Command | What it does |
| --- | --- |
| `init --title T --base B --case ID [--case ID ...] [--slug S] [--root R]` | writes `epic.md` with its frontmatter and its section headings, and prints its path |
| `check --epic PATH` | reads the epic with its cases and its tickets' plans, an accepted plan as strictly as its own `check`, names every fault with its fix, and prints the order of each worktree's stack. The epic's body and each ticket's body that could go out now are judged as `publish` would. It writes nothing |
| `publish --epic PATH` | writes the bodies to `out/epic.md` and `out/tickets/<slug>.md`, and prints the `gh` commands for the epic's issue, its sub-issues, the links between them and the issues of dropped tickets. A published ticket that has to wait again is named with its issue, which is not up to date until the ticket is ready. The issue of a ticket names its slug, and the epic's issue gives the number of each published ticket beside its slug, so it is edited once more after new tickets are created |
| `close --epic PATH` | prints the `gh` commands that close each ticket whose pull request landed on `base`, then the epic once all have, and the issues of dropped tickets that are still open |
| `status --epic PATH` | reads where each ticket stands and how long it was built and reviewed, writes `status.html` beside the epic, and prints the same table as Markdown |
| `watch --epic PATH [--every MINUTES]` | does the same every five minutes, or as often as `--every` says, and ends once the status of a ticket has changed, with a line for each change. It compares with the last read, also one of an earlier run, so a change that happened in between ends it at once. It also ends when every ticket is merged or closed, and with an error when its first read fails or three in a row do |

`check` reads the frontmatter, the headings and the finding ids of an epic as it reads those of a plan, and refuses the same faults: an `id` that is not the name of the directory, an alias that is not `C` and a number, text above the first `##` heading, and a finding id that is unknown, shortened or misspelled, in every section and in `delivers`, `why` and `dropped` of each ticket. The id of a finding that was replaced may stand under Changes, in a ticket that is done or dropped, and in the sections of an epic that is done. While the `id` is refused, `check` does not say whether the epic and its plans name each other, so that no plan is changed to a wrong id. Intent and Tickets must have text, and `base` is held to the rules for a branch.

It also refuses what only an epic can have wrong: a ticket block it cannot read, text above the first ticket, a slug or an owned path in the wrong form, a `why` with an id without its case, such as `e2` alone, a `why` with no `decision` or `known` behind it in a ticket that is not dropped, a dependency on a ticket that is not there or is in another worktree, a cycle, two worktrees whose tickets still to land could change the same path, two tickets that share an issue or a branch, two branches of which one is a directory of the other while neither ticket is done (git cannot hold both `retry` and `retry/cap`), a ticket not yet landed that rests on a retired finding, a ticket whose plan is missing or does not name the epic, and a plan that names the epic and that no ticket names. When such a plan has an issue and is not done, give it a block of its own with `dropped` and the reason, and `publish` closes the issue. When it is done, keep a ticket block for it or write `epic: null` in it.

An owned path without a wildcard covers itself and everything below it. `*`, `**` and `?` are the wildcards: a `[ ]` class and several paths in `{ }` are refused, so give each path its own entry.

The words of an issue body and its line budget are in `src/red_thread_plans/assets/issue.yaml`.

## The briefs of a ticket

```text
.red-thread/briefs/<plan-id>/ticket.md
.red-thread/briefs/<plan-id>/T1.md
```

They live in the worktree a ticket is built in, which holds neither its plan nor its cases: `redthread-brief` reads the ticket from its GitHub issue. `ticket.md` is the copy `pull` writes and nobody edits. Each `T<n>.md` is one task for one agent: frontmatter with `schema`, `ticket`, `revision`, `task`, `title`, `head`, `depends_on`, `owns`, `meets`, `acceptance`, `verify`, `agent`, `skills` and `mcp_tools`, then the sections Objective, Context, Boundaries and Report, from `src/red_thread_plans/assets/brief.yaml`. `skills/kick-off/references/brief.md` says what each holds.

| Command | What it does |
| --- | --- |
| `pull --issue ISSUE [--root R]` | reads the issue through `gh`, by its number or its address, writes `ticket.md` and prints where the ticket stands: its branch and base, its place in its epic, what it owns, the lights and its criteria by number. Run again, it says whether the revision or the text changed since the last pull. It refuses an issue that is closed, that `publish` did not write, or whose block for programs it cannot read, and it says when somebody edited the text by hand |
| `add --ticket PATH --title T` | writes the next brief with its frontmatter and its section headings, and prints its path. A number is not used again while a later one is there |
| `check --ticket PATH` | reads every brief against `ticket.md` and the files git tracks, names every fault with its fix, and prints the briefs in the order to run them, those that can run at the same time on one line. It writes nothing and does not read GitHub |

`check` refuses a file that is not named after a task, a brief of another issue or of an older revision, an empty section, a brief with no `acceptance` or no `verify`, a dependency that is not there or runs in a circle, a path the ticket does not own, two briefs that can change one file while neither waits for the other, a criterion the ticket does not have, a criterion no brief meets, and one of red-thread's own agents, because none of them builds. A brief with no agent yet passes and is named as such.
