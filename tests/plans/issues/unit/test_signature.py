"""The signature: a body as publish wrote it is known again, and any other edit is noticed."""

from hypothesis import given
from hypothesis import strategies as st
from red_thread_plans.issues.signature import is_as_written, sign_body


class TestSignature:
    lines = st.tuples(st.text(), st.text(' \t', max_size=3)).map(''.join)
    bodies = st.lists(lines, min_size=1).map('\n'.join).filter(str.strip)
    words = st.text(st.characters(exclude_categories=('C', 'Z')), min_size=1)
    places = st.integers(min_value=0)
    endings = st.tuples(st.text(' \t'), st.sampled_from(('\n', '\r\n'))).map(''.join)

    @given(body=bodies, ending=endings, after=st.text(' \t\r\n'))
    def test_a_body_as_written_is_known_whatever_ends_its_lines(
        self, body: str, ending: str, after: str
    ) -> None:
        stored = sign_body(body).rstrip().replace('\n', ending)

        assert is_as_written(f'{stored}{after}')

    @given(body=bodies, word=words, place=places)
    def test_a_word_put_in_anywhere_is_noticed(self, body: str, word: str, place: int) -> None:
        signed = sign_body(body)
        index = place % (len(signed) + 1)

        assert not is_as_written(f'{signed[:index]}{word}{signed[index:]}')

    @given(written=st.lists(words, min_size=1), place=places)
    def test_a_line_taken_out_is_noticed(self, written: list[str], place: int) -> None:
        kept = sign_body('\n'.join(written)).splitlines()
        kept.pop(place % len(kept))

        assert not is_as_written('\n'.join(kept))
