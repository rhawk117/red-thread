"""Whether text bound for GitHub holds a secret."""

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_core.lines import split_lines

from red_thread_plans.issues.errors import SecretInIssueError

if TYPE_CHECKING:
    from red_thread_core.redaction import SecretPatterns


@dataclass(slots=True, kw_only=True, frozen=True)
class SecretPolicy:
    label: str
    text: str
    patterns: SecretPatterns

    @property
    def scrubbed(self) -> tuple[str, ...]:
        held = Counter(split_lines(self.text))
        cleaned = Counter(split_lines(self.patterns.scrub_text(self.text)))
        return tuple((cleaned - held).elements())

    def get_secret_problem(self) -> SecretInIssueError | None:
        if scrubbed := self.scrubbed:
            return SecretInIssueError(label=self.label, scrubbed=scrubbed)
        return None
