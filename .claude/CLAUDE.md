# red-thread: agent instructions

red-thread is a Claude Code plugin for investigation with a human gate. The `investigate` skill runs research rounds through scouts and records what they find in a case file. The `distill` skill turns a case file into a brief, an issue, a handoff or a report. The `debug` skill takes a failure to a confirmed cause, a fix the owner approves and a decision on preventing it, and keeps its record in a case file. The `game-plan` skill turns one or more cases into the checked plan of one ticket that the owner accepts, a Markdown file under `.red-thread/tickets/`, the `epic` skill cuts work of several tickets into worktrees and stacks, and the `course-correction` skill adapts a plan when its work hits a fork in the road. Plans and epics are published as GitHub issues and closed once their work has landed. `docs/design.md` holds the design, the owner's decisions and the build status: read it before changing a skill, an agent or the case file format.

## Commands

Every command goes through `make`. Each target delegates to uv, prek or a script under `scripts/`.

- `make setup` installs the prek git hooks and syncs every workspace package and dependency group. A fresh clone has no git hook, so run it before the first commit.
- `make sync` syncs the workspace packages and dependency groups.
- `make format` runs the prek hooks in the `format` group on all files: the hygiene fixers, uv-lock, ruff fix and format, shfmt and mdformat.
- `make lint` runs the prek hooks in the `lint` group on all files: the hygiene checks, ruff check, ty and shellcheck.
- `make typecheck` runs ty alone.
- `make test` runs `pytest -q -m "unit or agents or smoke"`, with coverage.
- `make test.end-to-end` runs `pytest -q -m e2e`: the tests under `tests/casefile/launcher/e2e`, `tests/plans/launcher/e2e` and `tests/navigate/launcher/e2e`, which run `bin/redthread-casefile`, `bin/redthread-plan`, `bin/redthread-epic` and `bin/redthread-navigate` as child processes from a copy of the plugin.
- `make pre-commit` runs every prek hook in `.pre-commit-config.yaml` on all files.
- `make check` runs lint, then test.
- `make quality` runs every prek hook on all files, then `pytest -q -m "not integration"`, which matches CI's quality job.

## Stack

Python 3.14 (`requires-python` in `pyproject.toml`), uv, ruff, ty, pytest with Hypothesis, mdformat and prek. `packages/core` depends on msgspec, PyYAML (through `msgspec.yaml`), detect-secrets and cyclopts. `packages/casefile` depends on core, msgspec and cyclopts, and `packages/plans` on core, casefile, msgspec, PyYAML and cyclopts. `packages/navigate` depends on core, cyclopts, tree-sitter and the grammar wheels for JavaScript, TypeScript, Go, Rust and Terraform (`tree-sitter-javascript`, `tree-sitter-typescript`, `tree-sitter-go`, `tree-sitter-rust` and `tree-sitter-hcl`), all pinned with `==`. `.github/workflows/ci.yml` sets up CI: `astral-sh/setup-uv` takes its uv version from the `UV_VERSION` repository variable, and `actions/setup-node` takes its Node version from the `NODE_VERSION` repository variable.

## Layout

- The plugin sits at the repository root, and `.claude-plugin/plugin.json` contains its manifest. The root `pyproject.toml` is both the plugin project and the uv workspace root, with members under `packages/`.
- `agents/` holds the seven agent files: `research-lead`, `peer-review` and `blueprint` (drafts the interface of a ticket in a throwaway worktree), and the scouts `code-sense`, `code-lens`, `web-head` and `lab-rat` under `agents/swarm/`, which are dispatched as `red-thread:swarm:<name>`. Each is written for the model its frontmatter names. Check a change with `rygentic-agenttool validate <file>`.
- `hooks/hooks.json` runs `hooks/roster.py`, a PEP 723 script, before every Agent call. It denies a red-thread agent's dispatch outside its roster. A new agent file needs an entry in that roster, and a test fails without one. Check a change with `rygentic-hooktool validate --strict hooks/hooks.json`.
- `skills/investigate/`, `skills/distill/`, `skills/debug/`, `skills/game-plan/`, `skills/epic/`, `skills/cross-examine/` and `skills/course-correction/` hold the seven user-facing skills. Each keeps its supporting files under `references/` (one per case kind, one per lens, for `debug` the failure shapes and the escape analysis, for `game-plan` the plan file and for `epic` the epic file; `cross-examine` and `course-correction` have none) and links every one of them from `SKILL.md`. `skills/agents/` holds six more skills that are not invocable and have no `references/`: `navigate`, preloaded into the agents that read code, and `meet-the-team`, which introduces the agents to whoever dispatches them, is preloaded into `research-lead` and is loaded by name from `investigate`, `debug`, `game-plan`, `epic`, `cross-examine` and `course-correction`, and `artifact-authoring`, which says how to word a finding, a report, a gate summary, a distill title and a handoff, is preloaded into `research-lead` and is loaded by name from `investigate`, `debug`, `distill`, `game-plan`, `epic`, `cross-examine` and `course-correction`, and `risk-register` (finding risks, their signals and the handling the owner picks), loaded by name from `game-plan`, `break-it-down` (sizing a ticket and cutting its tasks), loaded by name from `game-plan`, `epic` and `course-correction`, and `publish-issues` (bringing GitHub issues in step with a plan or an epic, and closing them), loaded by name from the same three. `plugin.json` lists `skills/agents/` under `skills` so that they load. Check a change with `rygentic-skilltool validate <skill directory>`.
- `packages/core` holds `red_thread_core`, which the other three packages build on: the document model, the HTML and Markdown writers, redaction, the store protocols, where the pages of `.red-thread/` sit (`places.py`), and `packaged.py`, which reads a file under a package's own `src/<module>/assets/` through `importlib.resources` and decodes a YAML one into a frozen Struct. Every package keeps its assets there. The page's skeleton, styles and script are in core's, and the page loads Tailwind and mermaid from cdnjs at pinned versions.
- `packages/casefile` holds `red_thread_casefile`, which creates, checks and renders a case file; the skills and leads write its findings by hand. Its commands are `init`, `render`, `check` and `export`. Its assets are the map header, `wording.yaml` (section headings, note prefixes, page notes and the glossary) and `lenses.yaml` (the lenses and the reading lines), loaded once by the `CaseFiles` factory and injected; edit the YAML, not code, to change that wording.
- `packages/plans` holds `red_thread_plans`, which starts, checks, publishes and closes plans and epics, and reads the cases they rest on without writing into them. Its commands are `init`, which writes the file with its frontmatter and section headings, `check`, which reads it and writes nothing, and `publish` and `close`, which read GitHub through `gh` and print the `gh` commands to run; the skills write the body by hand. Its assets are `outline.yaml` (a plan's sections), `epic.yaml` (an epic's) and `issue.yaml` (the words and the line budget of an issue). `bin/redthread-plan` and `bin/redthread-epic` run it the same way as `bin/redthread-casefile`.
- `bin/redthread-casefile` is how the skills and agents run that package. It sources `bin/redthread-lib`, whose `redthread::run_package` starts it with `uv run --no-project`, so it installs nothing into the project under investigation. `bin/` holds what ships with the plugin; `scripts/` holds repository tooling.
- `packages/navigate` holds `red_thread_navigate`, the code navigation tool behind `code-lens`. Its verbs are `map`, `find` and `slice`, and its tree-sitter queries are vendored under its `assets/queries/`.
- `bin/redthread-navigate` is how the agents run that package, started the same way as `bin/redthread-casefile`.
- `tests/<tree>/<concept>/{unit,integration,smoke,e2e}/` holds the tests, in the trees `core`, `casefile`, `plans`, `navigate` and `plugin`. The root `conftest.py` marks each test from its tier directory. The tests under `tests/casefile/pages/integration` run the page's script under `node` and skip when it is missing.
- A case lives in `.red-thread/<case-id>/` in the repository under investigation: `case.md` (YAML frontmatter, then rounds of findings), `threads/T<n>.md`, `board.html` and `out/`. A plan lives beside the cases in `.red-thread/tickets/<plan-id>/plan.md`: YAML frontmatter, then Markdown sections, edited in place. An epic lives in `.red-thread/epics/<epic-id>/epic.md` in the same form.
- `.claude/hooks/pyhooks.py` is the project's own hook script, a PEP 723 script that `.claude/settings.json` wires to Write, Edit and Read. ty does not check it, because `ty.toml` includes only `packages` and `tests`.
- Read `.claude/rules/python.md` before writing Python and `.claude/rules/testing.md` before writing tests. Both load on their own when you touch a matching file.

## Conventions

- Commit subjects follow Conventional Commits as the history does: `type(scope): subject`, with the subject in lowercase imperative and no closing period.
- The plugin version lives in both `pyproject.toml` and `.claude-plugin/plugin.json`. Keep the two equal: `tests/plugin/manifest` fails when they differ.
- An agent file or a skill is a prompt for one model. Write it for the model that will read it, and state what changed and why in `docs/design.md` when the change alters a decision recorded there.

## Boundaries

- Always: run the Verification commands before calling work done.
- Ask first: edits to `pyproject.toml`, `ruff.toml`, `pytest.toml`, `ty.toml` and `CLAUDE.md`, which `.claude/settings.json` lists under `permissions.ask`; edits to `uv.lock`; version bumps, which the release workflow (`.github/workflows/cd.yml`) owns; changes to `.claude/settings.json` or `.claude/hooks/pyhooks.py`, because every session runs the hooks they define.
- Never: weaken the ruff or ty configuration; hand-edit `uv.lock`, which the uv-lock hook regenerates; commit `.red-thread/`, which `init` adds to the repository's local git exclude file.

## Verification

`.github/workflows/ci.yml` defines CI's quality job, which runs every prek hook on all files and then the tests. Match it with `make pre-commit`, then `uv run pytest -q -m "not integration"`, because `make test` skips the unmarked tests that CI runs. CI's integration job runs `pytest -q -m integration` and validates the plugin with `claude plugin validate`. CI runs Hypothesis with the `ci` profile, which tries more examples than the local default: `HYPOTHESIS_PROFILE=ci` before the pytest command matches it. `make check` is the faster local loop, but it skips the `format` group (the hygiene fixers, uv-lock, shfmt and mdformat), so it can pass where CI fails.

## Claude Code

- `make lint`, `make check` and `make pre-commit` pass inside the Bash sandbox: three fixer hooks skip `uv.lock`, `.claude/settings.json` and `.claude/hooks/pyhooks.py`, which are read-only there. `claude plugin validate --strict .` still fails there on `.mcp.json`, a sandbox mount point that shows up as a character device. A failure that names such a path comes from the sandbox, not the repository: report it instead of changing code to get past it.
- `uv add`, `uv lock` and `make sync` fail inside the Bash sandbox, and so does a nested `claude` run. Each needs a command run outside it.
- The project hooks run on every tool call: before a Write or Edit, a check asks for approval when the change adds a lint or type suppression; after it, the formatter runs; after a Read, ruff and ty report diagnostics on the file.
