"""Markdown from the document tree: what an output writes to a .md file."""

from dataclasses import dataclass, field
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_core.writers.escapes import escape, mask

if TYPE_CHECKING:
    from collections.abc import Iterable

    from red_thread_core.documents import (
        Block,
        Code,
        Document,
        InlineWriter,
        Line,
        Link,
        Section,
        Table,
        TableRow,
        Text,
    )

PIPE = '|'
ESCAPED_PIPE = r'\|'
RULE = '---'


@dataclass(slots=True, kw_only=True, frozen=True)
class MarkdownInlines:
    def write_text(self, node: Text) -> str:
        return node.value

    def write_code(self, node: Code) -> str:
        return f'`{node.value}`'

    def write_link(self, node: Link) -> str:
        if not node.label:
            return node.url
        return f'[{node.label}]({node.url})'


@dataclass(slots=True, kw_only=True, frozen=True)
class MaskedInlines:
    inlines: MarkdownInlines = field(default_factory=MarkdownInlines)

    def write_text(self, node: Text) -> str:
        return node.value

    def write_code(self, node: Code) -> str:
        return mask(self.inlines.write_code(node))

    def write_link(self, node: Link) -> str:
        return mask(self.inlines.write_link(node))


def write_inlines(line: Line, writer: InlineWriter[str]) -> str:
    return ''.join(node.write(writer) for node in line)


def write_markdown_line(line: Line) -> str:
    return escape(write_inlines(line, MarkdownInlines()), write_inlines(line, MaskedInlines()))


def write_table_cell(line: Line) -> str:
    return write_markdown_line(line).replace(PIPE, ESCAPED_PIPE)


def write_table_line(cells: Iterable[str]) -> str:
    return f'| {" | ".join(cells)} |'


def write_table_row(row: TableRow) -> str:
    return write_table_line(map(write_table_cell, row.cells))


def write_markdown_table(table: Table) -> tuple[str, ...]:
    rule = write_table_line(RULE for _ in table.headers)
    return (write_table_line(table.headers), rule, *map(write_table_row, table.rows))


def write_block(block: Block) -> tuple[str, ...]:
    return block.write_markdown()


def write_section(section: Section) -> tuple[str, ...]:
    blocks = chain.from_iterable(map(write_block, section.blocks))
    return ('', f'## {section.title}', '', *blocks)


@dataclass(slots=True, kw_only=True, frozen=True)
class MarkdownWriter:
    document: Document

    def render(self) -> str:
        document = self.document
        summary = map(write_markdown_line, document.summary)
        sections = (*document.sections, *document.appendix)
        written = chain.from_iterable(map(write_section, sections))
        lines = (f'# {document.title}', '', *summary, *written)
        return '\n'.join(lines) + '\n'
