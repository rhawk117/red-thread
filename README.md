<div align="center">

# red-thread

**Find out what is true before Claude starts building on it.**<br>
A Claude Code plugin that investigates first. Scouts bring back cited facts, you decide when the evidence is enough, and the plan is written from what was found.

[![CI](https://img.shields.io/github/actions/workflow/status/rhawk117/red-thread/ci.yml?event=pull_request&label=CI&logo=githubactions&logoColor=white)](https://github.com/rhawk117/red-thread/actions/workflows/ci.yml)
[![Supply chain](https://img.shields.io/github/actions/workflow/status/rhawk117/red-thread/weekly-security-scan.yml?label=supply%20chain&logo=githubactions&logoColor=white)](https://github.com/rhawk117/red-thread/actions/workflows/weekly-security-scan.yml)
[![License](https://img.shields.io/github/license/rhawk117/red-thread)](LICENSE)

[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757?logo=claude&logoColor=white)](https://code.claude.com/docs/en/plugins)
[![Skills](https://img.shields.io/badge/skills-8-C0392B)](#skills)
[![Agents](https://img.shields.io/badge/agents-8-C0392B)](#agents)
[![Python 3.14](https://img.shields.io/badge/python-3.14-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)

[Try it](#try-it) · [What it fixes](#what-it-fixes) · [How it works](#how-it-works) · [Skills](#skills) · [Agents](#agents) · [Your data](#where-your-data-goes) · [Development](#development)

</div>

______________________________________________________________________

Ask Claude why something breaks and you get an answer that sounds right. Sometimes it is. Other times you find out an hour later that you fixed the wrong thing, and nobody can say which part of the answer was read in the code and which part was a guess.

red-thread keeps those two apart. Every claim goes into a case file with the line, URL or command it came from. When the code changes under a claim, the board tells you:

```text
# 20261228-retry-queue-stall
Target: Why does the retry queue stall under load?
Bar: One cause that survived an experiment, with its line
Kind: root-cause | Round: 2 | HEAD: cba852a
Findings: 4 live, 1 retired

## Known (2)
- [e1] A job that times out goes back on the queue it came from (`src/worker.py:11`; code-sense; citation changed)
- [e4] Two dead jobs out of ten took 992 of 1000 turns (`python3 scripts/replay.py 1000`; lab-rat)

## Hypotheses (1)
- [e2] Jobs that always time out are retried for ever and use up the workers' turns (refuted if: such a job leaves the queue after some number of attempts; primary)

## Ruled out (1)
- [e5] VERIFIED: More workers do not help. With four times the turns, the two dead jobs took 3992 of 4000 (retires: e3; `python3 scripts/replay.py 4000`; lab-rat)
```

This is a small sample case, filled in by hand and printed by the plugin's own script. The fact `e1` was correct when it was recorded. Then somebody edited line 11, so it now reads `citation changed` and no longer counts as evidence. The idea that the pool was too small is still on record as a dead end, with the command that ruled it out, so the next session doesn't have to try it again.

## Try it

You need [uv](https://docs.astral.sh/uv/) and git. No marketplace lists the plugin yet, so load it from a clone:

```sh
git clone https://github.com/rhawk117/red-thread ~/red-thread
cd path/to/your-repository
claude --plugin-dir ~/red-thread
```

Then ask it something you have been wondering about in that repository:

```text
/red-thread:investigate why does the retry queue stall under load
```

It asks what a good answer has to establish, sends out scouts, and stops to show you what they found. An investigation leaves your code alone: the case is written to `.red-thread/`, which git ignores, and experiments run in a separate worktree. That makes it a good first thing to try.

If something is broken right now, start from the failure instead:

```text
/red-thread:debug tests/test_pool.py::test_starvation fails since the retry change
```

> [!TIP]
> Give `--plugin-dir` each time you start a session. Running `/red-thread:investigate` on a target that already has a case resumes that case.

<details>
<summary><b>Requirements and permissions</b></summary>

| You need | For |
| --- | --- |
| Claude Code | running the skills, agents and hooks |
| [uv](https://docs.astral.sh/uv/) | the plugin's scripts. It fetches Python 3.14 and their dependencies on the first run, and installs nothing into your project |
| git | commits, worktrees and the local exclude file |
| [GitHub CLI](https://cli.github.com/) 2.94 or later, logged in with `gh auth login` | publishing and closing plans and epics, reading the ticket that `kick-off` starts, filing a distilled issue, and letting the scouts read issues, pull requests and CI logs. The rest works without it |

A command you type runs at once. When Claude loads one of these skills by itself, Claude Code may ask you first. A `Skill(...)` allow rule in `/permissions` skips that question ([how to write one](https://code.claude.com/docs/en/skills)).

</details>

## What it fixes

| What goes wrong | What red-thread does |
| --- | --- |
| Claude states a guess as if it had checked | A finding counts as known only with a citation: a `path:line` with the quoted line, a URL or a command. A script checks every finding and names each fault with its line and fix |
| It starts building before anybody understands the problem | Every round of research stops at a gate. You choose whether to dig further, have the conclusion reviewed, or stop |
| It patches the symptom | `debug` reproduces the failure, tests rival causes by experiment, and changes your code only after you approve the fix |
| Compaction or a new session loses what you learned | The case is a set of Markdown files. A new session, also on another model, picks it up from there |
| Notes go stale as the code moves | Citations are checked against the current code every time the board is printed. Those that moved, changed or went missing are flagged |
| Reading files fills the conversation | Scouts read in their own context and send back claims with citations |
| A plan rests on something nobody verified | Each criterion of a plan names a decision or a verified fact in a case, and the script refuses a plan that names no case |

The first real case was about red-thread itself: how does a citation become a flag on the board? The answer was that on the text board it never did. A scout confirmed the bug by experiment, no test had covered it, and the board above now prints the flag because of that case. It took five headless turns and $5.17 on 2026-11-21, and one of those turns was a new session on a different model that resumed from the case file alone. [docs/design.md](docs/design.md) has the full record, including what went wrong.

## How it works

```mermaid
flowchart LR
    ask["Your question"] --> scouts["Scouts bring<br>cited facts"]
    scouts --> gate{"You decide"}
    gate -->|dig further| scouts
    gate -->|enough| distill["distill<br>a write-up"]
    gate -->|enough| plan["game-plan or epic<br>GitHub issues"]
    plan --> kick["kick-off<br>briefs for agents"]
```

1. **Frame.** `investigate` agrees three things with you: the target, the kind of case (`root-cause`, `claim`, `research` or `survey`) and the bar the answer must meet.
2. **Research.** Each round sends scouts for facts and writes what they find into `.red-thread/<case-id>/`.
3. **Gate.** You see what is known, what is still open and what another round would change. Then you steer.
4. **Distill.** `distill` turns the case into a brief, a GitHub issue, a handoff or a report. A script assembles it from the case file, so every line keeps its citation.
5. **Plan.** `game-plan` writes the plan of one ticket, and `epic` cuts larger work into several. With your approval both become GitHub issues that a plain Claude Code session can build from.
6. **Kick off.** `kick-off` reads a ticket back from its issue, cuts it into briefs against the code as it is now, and picks one of your installed agents for each.

You can stop after any step. Plenty of questions only need the first three.

## Skills

| Command | Use it when |
| --- | --- |
| `/red-thread:investigate` | you want to understand something before you change it |
| `/red-thread:debug` | something is broken and you want it working |
| `/red-thread:distill` | a case is done and somebody else has to read it |
| `/red-thread:game-plan` | a case holds what you need and the work fits one ticket |
| `/red-thread:epic` | the work is more than one pull request, or you want to know how far it is |
| `/red-thread:kick-off` | a published ticket is about to be built |
| `/red-thread:cross-examine` | you want to be questioned about a design until it is settled |
| `/red-thread:course-correction` | the work ran into something the plan did not expect |

### From a failure to a fix

After the fix, `debug` reports why the defect was introduced and why nothing caught it. It prices the guards that would have caught it and offers an investigation of any technical debt behind it. You decide which of those are worth building.

### From a case to tickets

```text
/red-thread:game-plan cap the attempts of each job
/red-thread:epic stop endless retries
```

Both start from at least one case, so run `investigate` or `debug` first, also when you already know what to do.

- `game-plan` questions the design with you and writes the plan under `.red-thread/tickets/`. It offers a preview of the interface, and a review by an agent that never heard the reasoning.
- `epic` cuts the work into tickets that can be built side by side, offers the same kind of review of that cut, has `game-plan` plan each one, and writes the cut under `.red-thread/epics/`.
- Both show you the issues before anything reaches GitHub, bring them in step when the plan changes, and close them once the pull requests have merged.
- While the tickets are built, ask `/red-thread:epic` how far the work is. It writes a status page beside the epic, shows the same table in the chat, and can keep both up to date while the session is open.

### From a ticket to agents

In the worktree the ticket is built in, give `kick-off` the number of its issue:

```text
/red-thread:kick-off 42
```

It checks that the ticket's base is there and that nobody put it on hold. Then it writes one brief per task under `.red-thread/briefs/`: the files the task may change, what has to hold afterwards and the command that proves it. An agent reads the files of the agents you have installed, from any plugin, and proposes one for each brief with its reason. You see the briefs and the choice before anything is built, unless the plan says that the lights are off.

## Agents

The skills dispatch these for you. Each has one job, and a hook refuses a red-thread agent that tries to dispatch one outside its roster.

| Agent | Model | Job |
| --- | --- | --- |
| `code-sense` | Haiku 5.5 | looks things up in your repository, its git history, and its issues and pull requests |
| `code-lens` | Haiku 5.5 | finds where a symbol is defined and what refers to it, in Python, JavaScript, TypeScript, Go, Rust and Terraform |
| `web-head` | Haiku 5.5 | reads official docs, changelogs and upstream issues |
| `lab-rat` | Sonnet 5.6 | runs one experiment on one hypothesis, in a worktree of its own |
| `research-lead` | Sonnet 5.6 | runs one thread of a case that splits into several |
| `peer-review` | Sonnet 5.6 | opens each citation and tries to break each claim, without being told how the case got there |
| `blueprint` | Opus 5.6 | drafts and type-checks the interface of a planned ticket in a throwaway worktree |
| `matchmaker` | Sonnet 5.6 | picks an installed agent for each brief |

## Where your data goes

- **Cases, plans and briefs stay in `.red-thread/`** in the repository you are working in. The plugin adds that directory to git's local exclude file, so `git add -A` does not pick it up.
- **Publishing is your choice.** A case can become a private page on claude.ai if you choose that when it is framed. Issues reach GitHub only after you have seen them and approved.
- **Known secret patterns are checked for.** Outputs replace the ones they match, and a plan that holds one is not published. A kind of secret the patterns don't know gets through, so read an issue before you approve it.

[SECURITY.md](SECURITY.md) lists what the hooks and scripts run and store, and how to report a problem.

## Where it stands

red-thread is at version 0.1.0. Investigating, debugging and planning have been run from start to finish in real Claude Code sessions, on a small repository made for the purpose, with an agent answering the dialogs. `kick-off` and the status page of an epic are newer and have not been used on real work yet. There are no numbers that compare the plugin with plain Claude Code. If you try it and something is off, [open an issue](https://github.com/rhawk117/red-thread/issues).

## Development

```sh
make setup     # install the git hooks and sync the dependencies
make check     # lint, then the fast tests
make quality   # every hook, then the tests of CI's quality job
```

- `uv run pytest -q -m integration` runs the tests of CI's integration job. The tests of the page's script need Node and skip without it. The same job also validates the plugin with `claude plugin validate --strict .`.
- Tests live in `tests/<tree>/<concept>/<tier>/`, and the directory sets the tier: `unit`, `integration`, `smoke` or `e2e`.
- `.claude/CLAUDE.md` lists every command, the layout, the conventions and what to verify before calling work done. `.claude/rules/` holds the Python and testing rules.
- `docs/design.md` holds the design, each decision with its date, and the build status. Read it before changing a skill, an agent or the case file format.

<details>
<summary><b>What is in the repository</b></summary>

| Path | What it is |
| --- | --- |
| `skills/` | the eight skills above, each with its reference files |
| `skills/agents/` | six skills that agents and other skills load, not commands you run: `navigate`, `meet-the-team`, `artifact-authoring`, `risk-register`, `break-it-down` and `publish-issues` |
| `agents/` | the eight agents, with the four scouts under `agents/swarm/` |
| `hooks/roster.py` | denies a red-thread agent's dispatch outside its roster |
| `hooks/progress.py` | logs, beside a brief, when it is handed out and when its agent starts and stops |
| `packages/core` | what the other packages share: the page and its writers, redaction, the file formats and the command-line scaffolding |
| `packages/casefile` | creates, checks and renders a case file, and writes the outputs of `distill`: `init`, `check`, `render` and `export` |
| `packages/plans` | starts and checks a plan, an epic or a brief, writes the issue bodies and prints the `gh` commands. For an epic, `status` and `watch` show how far each ticket is |
| `packages/navigate` | code navigation for `code-lens`: `map`, `find` and `slice` over six languages |
| `bin/` | how the skills and agents run those packages, without installing anything into your project: `redthread-casefile`, `redthread-plan`, `redthread-epic`, `redthread-brief` and `redthread-navigate` |

</details>

## License

[MIT](LICENSE)
