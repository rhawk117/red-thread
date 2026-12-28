# The brief

A brief is one Markdown file, `T1.md`, `T2.md` and so on, beside `ticket.md` in `.red-thread/briefs/<plan-id>/` of the worktree the ticket is built in. `BRIEFS add` writes its frontmatter and its headings, and you write everything else by hand. `BRIEFS check --ticket TICKET` reads all of them against the ticket, names every fault with its fix, and changes nothing. The consistency check below finds what the script cannot.

The reader is an agent that has never seen the ticket, the plan or your conversation. It reads this file, the code, and its own instructions. What is not in one of the three, it guesses.

## Frontmatter

| Key | What it holds | Who writes it |
| --- | --- | --- |
| `schema`, `ticket`, `revision`, `task` | the format, the number of the issue, the revision of the ticket this was cut from, and the name of the file | add. After a new revision, look at the brief again and set `revision` once it still fits |
| `title` | what the task delivers, in one line | add, from `--title` |
| `head` | the commit the brief was cut against | add; you, when you go through it again at a later commit |
| `depends_on` | the briefs whose result this one needs: `[T1, T2]` | you |
| `owns` | the paths it may change, from the repository root: a file, a directory with everything below it (with a `/` at the end when git tracks nothing below it yet), or a pattern with `*`, `?` and `**`. Tests included. Empty for a brief that changes nothing, such as a review. Check refuses a path the ticket does not own, and two briefs that can change one file while neither waits for the other | you |
| `meets` | the numbers of the ticket's criteria this brief finishes, as pull numbers them. A brief that only prepares one leaves it out. Check refuses a criterion that no brief meets | you |
| `acceptance` | what has to hold when the task is done, one observation to an item, each one somebody can see to be true or false | you |
| `verify` | one command that proves it, run from the root of the worktree | you |
| `agent` | the name of the agent it goes to, as the Agent tool takes it; `null` until it is routed | you, from the matchmaker's report |
| `skills` | the skills the agent loads first | you, from the same report |
| `mcp_tools` | the MCP tools it should use, by their whole names | you, from the same report |

Add no key: check refuses one it does not know. The block is YAML: put `acceptance`, `verify`, `agent` and every path in quotes, because a colon, a `#` or a leading `*` means something else there.

## Sections

All four must have text.

| Section | What it holds |
| --- | --- |
| Objective | what is different once the task is done and why the ticket wants it, in two or three sentences. Give the reason: an agent that knows it decides the cases you did not foresee |
| Context | what the agent would otherwise have to search for: where the change goes, by `path:line`, the names it builds on, the pattern to follow with a file that shows it, what an earlier brief left there, and the traps you found. Quote the ticket's words where they bind the work. Say where, not how: no finished code |
| Boundaries | what it leaves alone: the non-goals and invariants of the ticket that this task could break, files it may read but not change, no commit, no push and nothing on GitHub |
| Report | what it hands back: the files it changed, the `verify` command with the end of its output, each choice it made that the brief left open, and what it could not do |

## Example

For a ticket with two criteria, whose first is "A job that fails five times is not run again.":

````markdown
---
schema: red-thread/brief@1
ticket: 42
revision: 1
task: T1
title: Stop a job after its fifth failure
head: 3f2a91c
depends_on: []
owns: ["src/jobs/retry.py", "tests/jobs/test_retry.py"]
meets: [1]
acceptance:
  - "a job that failed five times is not put back on the queue"
  - "a job that failed four times still is"
verify: "uv run pytest -q tests/jobs/test_retry.py"
agent: "python-tools:implementer"
skills: []
mcp_tools: []
---

# Stop a job after its fifth failure

## Objective

A failing job is put back on the queue without end and keeps a worker busy. After this task the queue gives up on it once it has failed five times. The owner set the number at five.

## Context

- `Worker.requeue` at `src/jobs/retry.py:52` puts a failed job back. It is the only place that does.
- `Job.attempts` at `src/jobs/record.py:18` counts the runs, and the worker raises it before it calls `requeue`.
- Settings of the queue live in `QueueOptions` at `src/jobs/options.py:9`; read the cap from `max_attempts`, which is there already with the default 5.
- `tests/jobs/test_retry.py:30` shows how the tests build a worker with a queue in memory.

## Boundaries

- Change only the two files under `owns`. `src/jobs/options.py` belongs to another ticket.
- Keep the order of the queue as it is: the ticket names it as an invariant.
- No new dependency, no commit, no push.

## Report

The files you changed, the last lines of the verify command, and each choice this brief left open with what you chose.
````

## Consistency check

Each item is a yes or no question.

- Could an agent that reads only this file and the code do the task without asking anything?
- Is every `path:line` one you opened at `head`?
- Would `verify` fail if the acceptance did not hold? A command that passes before the work and says nothing about it proves nothing. For a new test file, the brief says what the tests have to show.
- Does the repository pass after each brief, in the order check prints?
- Once the last brief is done, does every criterion of the ticket hold, in the ticket's own words?
- Is every invariant that a task could break named in that task's Boundaries?

## Showing the briefs

Write the owner one message before the gate opens, readable on a phone:

- One sentence on the cut: how many briefs, how many of them can run at the same time, and why not fewer.
- One short paragraph per brief: its name and title, the files it changes, the criteria it meets in words, the command that proves it, and the agent that gets it with the matchmaker's reason. Name the skills when there are any, and say when no specialist was found.
- What differs from the ticket's own tasks, and what in the code made you change it. Leave this out when nothing does.
- Where the briefs are, for whoever wants to read them whole.

## Handing out a brief

For the session that builds the ticket.

1. **Take the order from check.** The briefs on one line can run at the same time. Start the next line once every brief it waits for is done, proven and committed. On a ticket whose work has begun, leave out a brief that is done: `git log --oneline 'origin/BASE'..HEAD` names it in a commit, and its `verify` passes. Keep its file, because check counts the criteria it meets.
2. **Dispatch** the agent the brief names, with the absolute path of the brief:

   ```text
   Do the task in /abs/path/.red-thread/briefs/20261126-cap-retries/T1.md. Read that file first. Its
   frontmatter says which files you may change (owns), what has to hold afterwards (acceptance) and
   the command that proves it (verify). Load each skill it lists under skills before you start, and
   use the tools under mcp_tools. Run the verify command before you report, and report as its Report
   section says. If the task cannot be done as it is written, stop and say why.
   ```

   Start a line of the prompt with "Do the task in" and the absolute path, word for word: a hook of red-thread logs from them when the brief is handed out and when its agent stops, and the status page of the epic reads that log. Use other words when you send an agent for anything else about a brief, such as reading it.

   Add what the matchmaker's note said that the dispatch has to carry. Leave the sentence about skills and tools out when the brief lists none.
3. **An agent that works in a worktree of its own** starts from the default branch, unless the session's settings say `worktree.baseRef: "head"`, and sees nothing that is uncommitted. So commit what it builds on first, and begin the dispatch with "Run `git checkout --detach SHA` first", where SHA is `git rev-parse HEAD`. The result names its worktree. Bring back what it changed: look with `git -C 'WORKTREE' status --short`, then for each file under `owns`:

   ```sh
   git -C 'WORKTREE' add --intent-to-add -- 'FILE'
   git -C 'WORKTREE' diff --binary HEAD -- 'FILE' > 'PATCH'
   git apply 'PATCH'
   ```

   The first line is for a file it added. PATCH is a file outside the repository. When the agent committed its work, compare with SHA instead of HEAD. Keep the worktree until the brief is proven.
4. **Prove it yourself.** A report says what the agent meant to do. Look at `git status --short`: a changed file that neither this brief nor one still running owns is a fault. Run `verify`, and hold the diff against each line of `acceptance`. Then commit the files of this brief, by name, with the brief's own name (T1) in the message. After the commit, remove the agent's worktree when it had one, as meet-the-team says under "Clearing up a worktree".
5. **When it falls short**, send the same agent what you saw, with SendMessage. For an agent in a worktree of its own, first take its last patches back here with `git apply -R 'PATCH'`, and bring back the new ones as in step 3. When the second try fails as well, the fault is usually in the brief: mend it, run check, and hand it out again.
6. **When a promise cannot be kept**, stop the briefs that depend on it. With the lights on, tell the owner and offer `/red-thread:course-correction`. With the lights off, leave a comment on the issue that says what stands in the way and what the choices are, as the issue asks, and stop.
7. **After the last brief**, run the project's own checks, and read the whole diff against every criterion, invariant and non-goal of the ticket. A pull request goes against the base that pull printed, and it needs the owner's yes unless they asked for it.
