"""HtmlPage reload: a page that is written again loads itself, and any other page stays put."""

from red_thread_core.documents import Document
from red_thread_core.writers.page import HtmlPage

from tests.casefile.pages.html_reading import find_tags

DOCUMENT = Document(title='t')


def list_refreshes(page: str) -> list[str]:
    metas = find_tags(page, 'meta')
    return [meta['content'] for meta in metas if meta.get('http-equiv') == 'refresh']


class TestReload:
    def test_a_page_reloads_after_the_seconds_it_is_given(self) -> None:
        page = HtmlPage(document=DOCUMENT, reload_seconds=60).render()

        assert list_refreshes(page) == ['60']

    def test_a_page_without_a_time_never_reloads(self) -> None:
        assert list_refreshes(HtmlPage(document=DOCUMENT).render()) == []
