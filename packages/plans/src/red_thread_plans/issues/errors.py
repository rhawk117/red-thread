"""Every way a publish or a close is refused, worded as the fix to apply."""

from red_thread_plans.errors import PlanError

KEY_MARKER = '[REDACTED:private-key]'
WHOLE_KEY = f' One {KEY_MARKER} stands for the whole key, from its BEGIN line to its END line.'
OLD_GH_SAYS = 'Unknown JSON field'
OLD_GH_ADVICE = (
    'this gh is older than 2.94.0, the first one that can do this. Upgrade it. It said: '
)


class UnacceptedPlanError(PlanError):
    def __init__(self, *, label: str) -> None:
        self.label = label
        super().__init__(
            f'{label} is a draft, and only what the owner accepted is published. When a copy ending'
            ' in .accepted lies beside it, a revision was left unfinished: ask the owner whether to'
            ' go on with it or to put the accepted text back. Otherwise take it to its gate first.'
        )


class TicketOfEpicError(PlanError):
    def __init__(self, *, epic: str) -> None:
        self.epic = epic
        super().__init__(
            f'this plan is a ticket of epic {epic}. Run redthread-epic on the epic instead, which'
            ' places the ticket under its parent issue.'
        )


class UnpublishedError(PlanError):
    def __init__(self, *, label: str) -> None:
        self.label = label
        super().__init__(
            f'{label} has no issue to close: its issue key is null. Publish it first, or write'
            ' status: done if the work landed without one.'
        )


class IssueOverBudgetError(PlanError):
    def __init__(self, *, label: str, lines: int, budget: int) -> None:
        self.label = label
        self.lines = lines
        self.budget = budget
        super().__init__(
            f'the body of {label} has {lines} lines, over its budget of {budget}. Shorten the'
            ' sections it shows, or cut the ticket: a ticket this long is often two.'
        )


class IssueTooLongError(PlanError):
    def __init__(self, *, label: str, length: int, limit: int) -> None:
        self.label = label
        self.length = length
        self.limit = limit
        super().__init__(
            f'the body of {label} has {length} characters, and GitHub takes at most {limit}. Look'
            ' for a log or data in the sections it shows, and name the file that holds it instead.'
        )


class TagInIssueError(PlanError):
    def __init__(self, *, label: str, tags: tuple[str, ...]) -> None:
        self.label = label
        self.tags = tags
        super().__init__(
            f'the body of {label} has HTML outside code: {", ".join(tags)}. GitHub drops such a tag'
            ' or acts on it, and it can hide the text after it. In the file it comes from, put each'
            ' one in backticks that open and close on one line, with the whole web address when it'
            ' is part of one. Lines that are only indented do not count as code here: put them in'
            ' a fence.'
        )


class SecretInIssueError(PlanError):
    def __init__(self, *, label: str, scrubbed: tuple[str, ...]) -> None:
        self.label = label
        self.scrubbed = scrubbed
        listed = '\n'.join(f'  {line}' for line in scrubbed)
        whole_key = WHOLE_KEY if KEY_MARKER in listed else ''
        super().__init__(
            f'{label} holds what reads as a secret. Write each line like this in the file it comes'
            ' from, or, when it is no secret, reword it so that no value follows a name such as'
            ' token or password. A code sample may give the parameter or the type another'
            f' name.{whole_key} The lines:\n{listed}'
        )


class MissingGhError(PlanError):
    def __init__(self, *, program: str) -> None:
        self.program = program
        super().__init__(
            f'{program} is not on the PATH. Install the GitHub CLI, https://cli.github.com, and'
            ' sign in with gh auth login.'
        )


class GhFailedError(PlanError):
    def __init__(self, *, command: str, reason: str) -> None:
        self.command = command
        self.reason = reason
        advice = OLD_GH_ADVICE if OLD_GH_SAYS in reason else ''
        super().__init__(f'{command} failed: {advice}{reason or "it printed no reason"}')


class GhAnswerError(PlanError):
    def __init__(self, *, command: str, reason: str) -> None:
        self.command = command
        self.reason = reason
        super().__init__(
            f'{command} printed an answer that cannot be read: {reason}. Run that command to see'
            ' what it prints.'
        )
