"""Tests for rendering resource profile sources"""

import pytest

from learning_resources.factories import (
    ContentFileFactory,
    UnitContentFileFactory,
    UnitFactory,
)
from learning_resources.models import UnitContentFile
from learning_resources.profiles.sources import (
    FILE_BUDGET_SHARE,
    Source,
    estimate_tokens,
    pack_parts,
    read_text_checksum,
    truncate,
    unit_sources,
)


def test_truncate_fits():
    """Text under the limit is unchanged"""
    assert truncate("short text", 10) == ("short text", 10)


def test_truncate_at_page_marker():
    """Long text is cut at the last page marker before the limit"""
    page = "word " * 300
    text = f"[page 1] {page}[page 2] {page}[page 3] {page}"
    truncated, included = truncate(text, max_tokens=estimate_tokens(text) - 100)
    kept, marker = truncated.split("\n[... truncated:")
    assert kept == f"[page 1] {page}[page 2] {page}".rstrip()
    assert included == len(f"[page 1] {page}[page 2] {page}")
    assert f"of {len(text):,} characters" in marker


def test_truncate_hard_cut():
    """Text with no break in the second half of the limit is cut at the limit"""
    text = "word " * 1000
    truncated, included = truncate(text, max_tokens=100)
    # "word", then " word" 99 times
    kept = ("word " * 100).rstrip()
    assert included == len(kept)
    assert estimate_tokens(kept) == 100
    assert truncated.startswith(f"{kept}\n[... truncated: the first 499 of 5,000")


def test_truncate_counts_tokens_not_characters():
    """
    Text with more tokens per character than English, here Chinese, is cut
    at the token limit
    """
    text = "牛顿第二定律描述了力与加速度之间的关系。" * 100
    truncated, included = truncate(text, max_tokens=50)
    assert estimate_tokens(text[:included]) <= 50
    assert estimate_tokens(text[: included + 1]) > 50
    assert truncated.startswith(text[:included] + "\n[... truncated:")


def test_read_text_checksum_is_of_the_text_sent():
    """
    A truncated file's checksum is of the kept text as it is sent, without
    the trailing whitespace truncate() strips, so whitespace changes there
    that leave the text sent the same keep the checksum
    """
    page = "word " * 300
    texts = [
        f"[page 1] {page}[page 2] {page}[page 3] {page}",
        f"[page 1] {page}[page 2] {page[:-1]}\t[page 3] {page}",
    ]
    max_tokens = estimate_tokens(texts[0]) - 100
    sent = [truncate(text, max_tokens) for text in texts]
    assert sent[0] == sent[1]
    truncated, included = sent[0]
    kept = truncated.split("\n[... truncated:")[0]

    checksums = {read_text_checksum(text, included) for text in texts}
    assert checksums == {read_text_checksum(kept, len(kept))}


@pytest.mark.django_db
def test_unit_sources():
    """A unit's published files with text are rendered in order, with position ids"""
    unit = UnitFactory.create()
    files = [
        ContentFileFactory.create(
            run=unit.run,
            content=f"text {index}",
            title=f"T{index}",
        )
        for index in range(4)
    ]
    files[1].content = ""
    files[1].save()
    files[3].published = False
    files[3].save()
    for position, content_file in reversed(list(enumerate(files))):
        UnitContentFileFactory.create(
            unit=unit,
            content_file=content_file,
            position=position,
            relation=UnitContentFile.Relation.ASSESSMENT,
        )

    sources = unit_sources(unit, max_file_tokens=100)

    assert [source.content_file_id for source in sources] == [files[0].id, files[2].id]
    assert [source.source_id for source in sources] == ["S01", "S02"]
    assert sources[1].text == "text 2"
    files[2].refresh_from_db()
    assert sources[1].checksum == files[2].checksum
    assert sources[1].text_checksum == read_text_checksum("text 2", 6)
    assert sources[1].summary()["text_checksum"] == sources[1].text_checksum
    assert sources[1].header == (
        f"=== SOURCE S02 | type={files[2].content_type} | title='T2'"
        " | relation=assessment ==="
    )
    assert sources[1].block == f"{sources[1].header}\ntext 2\n=== END S02 ===\n"
    assert not sources[1].truncated


@pytest.mark.django_db
@pytest.mark.parametrize("budget", [None, 500])
def test_unit_sources_fit_budget(budget):
    """A file over a share of the input budget is truncated to fit it"""
    unit = UnitFactory.create()
    for position, text in enumerate(["Short file.", "A long transcript. " * 500]):
        UnitContentFileFactory.create(
            unit=unit,
            content_file=ContentFileFactory.create(run=unit.run, content=text),
            position=position,
        )

    short, long = unit_sources(unit, max_file_tokens=25000, input_token_budget=budget)

    assert short.text == "Short file."
    assert long.truncated is (budget is not None)
    if budget is not None:
        assert long.tokens <= budget * FILE_BUDGET_SHARE
        assert long.tokens > budget * FILE_BUDGET_SHARE / 2
        assert long.text.endswith("characters of this file are included ...]")
    full_text = ("A long transcript. " * 500).strip()
    # the checksum is of the part read, so text past it can change
    assert long.text_checksum == read_text_checksum(full_text, long.included_chars)
    assert long.text_checksum == read_text_checksum(
        f"{full_text} more", long.included_chars
    )


def _source(index, tokens):
    """Return a source whose block is the given number of tokens"""
    # a word is a token, and the newlines and END line around the text are 8
    text = ("word " * (tokens - 8)).rstrip()
    return Source(
        source_id=f"S{index:02d}",
        content_file_id=index,
        checksum="",
        header="",
        text=text,
        included_chars=len(text),
        total_chars=len(text),
    )


@pytest.mark.parametrize(
    ("tokens", "budget", "expected"),
    [
        ([100, 100, 100], 300, [[1, 2, 3]]),
        ([100, 100, 100], 250, [[1, 2], [3]]),
        ([100, 50, 100, 100], 150, [[1, 2], [3], [4]]),
        # a source over the budget by itself is a part of its own
        ([50, 400, 50], 100, [[1], [2], [3]]),
        ([], 100, []),
    ],
)
def test_pack_parts(tokens, budget, expected):
    """Sources are packed in order into parts that fit the budget"""
    sources = [_source(index, count) for index, count in enumerate(tokens, 1)]
    assert [source.tokens for source in sources] == tokens

    parts = pack_parts(sources, budget)

    assert [[source.content_file_id for source in part] for part in parts] == expected
