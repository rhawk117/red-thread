# Security Policy

This repository distributes a Claude Code plugin. Its components can influence agent behavior, run local commands, read and write files, and start external tools. Review plugin updates and executable components before you enable them in a sensitive environment.

## Supported versions

Security fixes go to the latest published release and the `main` branch. Older releases may not get backports. If you find an issue in an older release, report it with the affected version so maintainers can assess its impact.

| Version | Receives security fixes |
| --- | --- |
| `main` | Yes |
| Latest published release | Yes |
| Older releases | Not guaranteed |

## Reporting a vulnerability

> [!IMPORTANT]
> Report vulnerabilities privately. Do not put exploit details, credentials or sensitive files in a public issue or pull request.

1. Open the repository's **Security** tab and select **Report a vulnerability**, if private vulnerability reporting is enabled.
2. Describe the affected release or commit, the plugin component, any prerequisites, the steps to reproduce and the potential impact. Add a minimal proof of concept when it helps, with all secrets removed.
3. If private reporting is unavailable, open a public issue that asks for a private security contact channel and nothing else. Leave the vulnerability details out of it.

Maintainers will assess reports, coordinate a fix, and decide whether a GitHub Security Advisory or release notice is appropriate. Timing depends on severity, reproducibility and maintainer availability. No fixed service-level agreement is implied.

## What to report

Reports are most useful when they involve one of these areas.

| Area | Examples |
| --- | --- |
| Hooks and executables | Unsafe subprocess execution, command injection, unexpected side effects, access outside intended paths |
| Skills, commands, agents and workflows | Instructions that lead to unsafe tool use, disclose sensitive data or bypass expected user approval |
| Case files, published pages and issues | A known kind of secret that `check` does not report, or that reaches an exported output or an issue body, a command that changes GitHub without the owner's approval, a citation check that reads outside the repository, a page that loads a script without an integrity hash |
| Plugin manifests and configuration | Unsafe defaults, path traversal, unintended component loading, insecure handling of environment variables |
| Dependencies and releases | Compromised packages, vulnerable transitive dependencies, tampered artifacts, weaknesses in CI and release automation |

## Automated security checks

The repository uses PySentry to audit Python dependency metadata and resolved dependencies. Scanner policy, including failure thresholds and advisory sources, lives in `pyproject.toml`. uv installs the scanner through the `security` dependency group.

| Check | Workflow | Behavior |
| --- | --- | --- |
| Dependency audit in CI | `.github/actions/pysentry`, run by the quality job in `.github/workflows/ci.yml` before any dependency is installed | A composite action that checks dependencies. A successful result can be reused from a cache keyed to dependency metadata and an ISO-week window. |
| Scheduled audit | `.github/workflows/weekly-security-scan.yml` | Runs weekly and forces a fresh scan whether or not dependencies changed. It can also be started manually. |

What happens with the results:

- SARIF reports go to GitHub Code Scanning where repository permissions and features allow it.
- Scheduled runs also keep a report artifact when one is produced.
- A failing scheduled audit creates or updates a GitHub issue with an audit summary and any available findings. A later successful audit closes the open tracking issue.

> [!NOTE]
> An audit can fail for reasons other than a known vulnerability, such as a scanner or infrastructure error. A missing SARIF report does not mean the repository passed its security checks.

### Limitations

These checks find issues covered by their advisory sources and configured policies. They do not show that the plugin, its dependencies or its releases are free of malicious behavior. Dependency auditing in particular does not reliably detect prompt injection, unsafe agent instructions, malicious hooks, compromised MCP servers, secret exfiltration or undisclosed vulnerabilities.

> [!WARNING]
> Automated tracking issues are public, so they are not a disclosure channel. If a finding involves an unreported exploitable weakness or sensitive data, report it privately and keep the extra details out of the issue.

## What the plugin's hooks do

The plugin ships two hooks. `hooks/hooks.json` runs `hooks/roster.py` before every Agent tool call. The script reads the call and prints a decision. It refuses a dispatch only when a red-thread agent dispatches another red-thread agent outside its roster: a lead may dispatch the four scouts, and a scout, the skeptic or the interface drafter dispatches nobody. A dispatch whose caller or target is not a red-thread agent is left alone. When the hook cannot read its input, or cannot run at all, the dispatch goes ahead. It is not a permission control: it does not run or approve commands, and it does not replace the permission prompts of Claude Code.

It also runs `hooks/progress.py` before and after every Agent tool call, and whenever a subagent starts or stops. The script writes only when a line of a call's prompt starts with `Do the task in` and the path of a brief that exists under `.red-thread/briefs/` in any repository, with at most the order to check out a commit before it, or when the agent of such a call starts or stops again. It then adds one line to `events.jsonl` beside that brief: the time, what happened, the number of the brief, and the type and id of the agent. The prompt and the agent's answer are not written. To find the log of an agent that starts or stops, it runs `git worktree list` and reads the logs in the worktrees of that repository. It prints nothing and decides nothing, so it never stops a call. Like every hook, it runs with your permissions and outside the sandbox of the Bash tool.

## Local working state

A case's working files live in `.red-thread/<case-id>/` at the root of the repository under investigation: the case record, the thread files, the rendered board and the exported outputs. The findings quote lines of code and command output, and either can hold a secret. They are written by hand, so a secret that a finding quotes is in the file. When a case is created, the script adds `.red-thread/` to git's local exclude file (`info/exclude`), so the directory stays out of git without a commit, and a careless `git add -A` cannot ship it. Never commit it or move the exclusion into a tracked `.gitignore`.

Three commands treat a secret in a case differently:

- `check` reports each finding, target or bar whose text matches a secret pattern it knows, and prints the text with the secret replaced. It changes no file, so the secret stays in the case until somebody edits it.
- `render` prints the text of a case in the terminal as it stands.
- `export` and the board page (`render --html`) replace every secret pattern they know in what they write. The case keeps the secret, so run `check` and fix what it reports before you publish a board.

The patterns are most of the detectors of the detect-secrets package and a few of red-thread's own. They lower the risk and do not remove it: a secret of a kind they do not know passes all three commands.

A case stays on the machine unless its owner chooses at framing to publish it. A published case is a private page on claude.ai that holds what the board holds, and the skills record comments on that page as findings of the case. The page, local or published, loads its stylesheet build and its diagram library from cdnjs at pinned versions with integrity hashes.

Plans live in `.red-thread/tickets/` and epics in `.red-thread/epics/`, under the same exclusion. Publishing one creates GitHub issues that quote the findings a plan rests on, and on a public repository anyone can read them. The scripts read GitHub through `gh`, write each issue body to a file and print the commands that would send it. They change nothing on GitHub themselves, and they refuse a title, a body or a closing comment that matches a secret pattern they know. A type after a colon in a code sample, such as `password: SecretStr`, is let through. The skill shows what would be sent, says who could read it, and runs the commands only after the owner approves.

`redthread-epic status` and `redthread-epic watch` read issues, pull requests, branches and commits through `gh` and write `status.html` and `status.json` beside the epic. The titles in the page go through the same secret patterns. Neither file leaves the machine, and neither command changes anything on GitHub. The page loads the same stylesheet build and diagram library from cdnjs as the board, and loads itself again every minute while it is open.

An issue filed from a case with `distill` is different. It quotes findings too, and `export` replaces the known secret patterns in the file that becomes its body. The session types the title and runs `gh issue create` itself, after the owner approves. No script checks that title, so read it before you approve.

## Guidance for users

- Install updates from trusted repository releases, and review changes to hooks, scripts, executables and external-tool configuration.
- Run the plugin with the fewest privileges it needs. Don't give agent processes broad access to credentials, production infrastructure or unrelated files.
- Review requests to run commands, especially when they come from untrusted content.
- Keep dependencies and the plugin current, and look into security advisories for the version you have installed.

Security tooling reduces exposure. It does not replace reviewing what executable plugin behavior does and which permissions it holds.
