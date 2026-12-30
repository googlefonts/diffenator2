from pathlib import Path

import pytest

import diffenator2
from diffenator2.wordlistbuilder import maybe_add_word, starts_with_mark


WORDLISTS = sorted((Path(diffenator2.__file__).parent / "data/wordlists").glob("*.txt"))


@pytest.mark.parametrize("path", WORDLISTS, ids=lambda p: p.stem)
def test_words_dont_start_with_a_mark(path):
    words = path.read_text(encoding="utf-8").split("\n")
    assert [w for w in words if starts_with_mark(w)] == []


@pytest.mark.parametrize(
    "word, expected",
    [
        ("\u0dba\u0ddd\u0da2\u0db1\u0dcf", True),  # Sinhala, starts with a letter
        ("\u0ddd\u0da2\u0db1\u0dcf", False),  # same word without its first letter
        ("\u200d\u0ddd\u0da2\u0db1\u0dcf", False),  # the joiner is not a base
        ("\u200d\u0dbb\u0dcf\u0db8\u0dba", True),
    ],
)
def test_maybe_add_word_skips_words_starting_with_a_mark(word, expected):
    bank = set()
    assert maybe_add_word(bank, word, set()) is expected
    assert bank == ({word} if expected else set())
