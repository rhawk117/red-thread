"""What the check command prints for a sound epic: its live size and the order of each stack."""

from red_thread_plans.epics.views import write_soundness

from tests.plans.epics.builders import create_fields
from tests.plans.epics.memory import EpicState, create_tickets, open_epic


class TestSoundness:
    dropped = create_fields(worktree='retired', dropped='not needed')

    def write_view(self) -> list[str]:
        upside_down = dict(reversed(create_tickets().items()))
        state = EpicState(tickets={**upside_down, 'old-attempts': self.dropped})
        return write_soundness(open_epic(state).planner.load()).splitlines()

    def test_only_live_tickets_and_their_worktrees_are_counted(self) -> None:
        assert self.write_view()[0] == 'tickets: 3, worktrees: 2'

    def test_a_stack_reads_from_the_bottom_up_whatever_the_order_in_the_file(self) -> None:
        assert '- queue: count-attempts, then cap-attempts' in self.write_view()
