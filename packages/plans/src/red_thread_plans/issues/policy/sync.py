"""What an issue on GitHub still differs in from its draft, and the edit that settles it."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_plans.issues.commands import write_parent_flags
from red_thread_plans.issues.domain import Report, Step
from red_thread_plans.issues.signature import is_as_written, settle_text

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import IssueDraft, TrackedIssue

type Flags = tuple[str, ...]


@dataclass(slots=True, kw_only=True, frozen=True)
class SyncPolicy:
    draft: IssueDraft
    tracked: TrackedIssue
    siblings: frozenset[str] = frozenset()

    @property
    def title_flags(self) -> Flags:
        if self.tracked.title == self.draft.title:
            return ()
        return ('--title', self.draft.title)

    @property
    def body_flags(self) -> Flags:
        if settle_text(self.tracked.body) == settle_text(self.draft.body):
            return ()
        return ('--body-file', str(self.draft.body_file))

    @property
    def parent_flags(self) -> Flags:
        parent = self.tracked.parent
        if parent is not None and parent.url == self.draft.parent:
            return ()
        return write_parent_flags(self.draft)

    @property
    def unwanted_links(self) -> tuple[str, ...]:
        linked = self.tracked.blocked_by.urls & self.siblings
        return tuple(sorted(linked.difference(self.draft.blocked_by)))

    @property
    def dependency_flags(self) -> Flags:
        added = sorted(frozenset(self.draft.blocked_by) - self.tracked.blocked_by.urls)
        removed = self.unwanted_links
        adding = ('--add-blocked-by', ','.join(added)) if added else ()
        removing = ('--remove-blocked-by', ','.join(removed)) if removed else ()
        return (*adding, *removing)

    @property
    def changes(self) -> dict[str, Flags]:
        flags = {
            'title': self.title_flags,
            'body': self.body_flags,
            'parent': self.parent_flags,
            'dependencies': self.dependency_flags,
        }
        return {name: held for name, held in flags.items() if held}

    @property
    def replaced(self) -> str:
        parent = self.tracked.parent
        title = f'its title is {self.tracked.title!r}' if self.title_flags else ''
        above = f'its parent is {parent.url}' if parent and self.parent_flags else ''
        links = f'it is blocked by {", ".join(self.unwanted_links)}' if self.unwanted_links else ''
        said = ' and '.join(filter(None, (title, above, links)))
        return f'. Until this edit, GitHub says {said}' if said else ''

    @property
    def edit(self) -> Step | None:
        changes = self.changes
        if not changes:
            return None
        flags = (flag for held in changes.values() for flag in held)
        changed = f'its {", ".join(changes)} changed{self.replaced}'
        return Step(
            purpose=f'edit the issue of {self.draft.label}: {changed}',
            command=('gh', 'issue', 'edit', self.tracked.url, *flags),
        )

    @property
    def overwritten(self) -> str | None:
        if not self.body_flags or is_as_written(self.tracked.body):
            return None
        return (
            f'someone edited the body of {self.tracked.url} on GitHub after it was published. Show'
            ' the owner what the edit above replaces before it runs.'
        )

    @property
    def report(self) -> Report:
        url, label = self.tracked.url, self.draft.label
        if url != self.draft.url:
            moved = f'the issue of {label} has moved to {url}: write that as issue in'
            return Report(notes=(f'{moved} {self.draft.record}, then run publish again.',))

        if self.tracked.is_closed:
            closed = f'{url} is closed, but {label} is not done. Run close if its work has landed'
            return Report(notes=(f'{closed}. If not, ask the owner whether to reopen it.',))

        steps = filter(None, (self.edit,))
        return Report(steps=tuple(steps), notes=tuple(filter(None, (self.overwritten,))))
