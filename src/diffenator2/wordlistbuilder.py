from __future__ import annotations
import argparse
import unicodedata
import ahocorasick


DEFAULT_NGRAM_SIZE = 4
JOINERS = "\u200c\u200d"


def all_ngrams(word, size=None):
    if size is None:
      size = DEFAULT_NGRAM_SIZE
    for i in range(max(1,len(word)-size)):
        yield word[i:i+size]


def starts_with_mark(word: str) -> bool:
    """True if the word has no base character for its first mark.

    Shapers put a dotted circle in front of these. Leading joiners are
    skipped, they don't act as a base."""
    word = word.lstrip(JOINERS)
    return bool(word) and unicodedata.category(word[0]).startswith("M")


def maybe_add_word(bank, word, ngram_set, keep_chars: set[str]=None, size=None):
    if word in bank:
      return False

    if starts_with_mark(word):
      return False

    if keep_chars and not all(c in keep_chars for c in word):
      return False

    if all(ngram in ngram_set for ngram in all_ngrams(word, size=size)):
      return False

    bank.add(word)

    for ngram in all_ngrams(word,size=size):
        ngram_set.add(ngram)
    return True


def build_words(fps: list[str], out: str, keep_chars: set[str]=None):
    keep_chars |= set("'")  # used for quoting obscure words in wikipedia
    bank = set()
    seen_keep_chars = set()
    ngram_set = set()
    for fp in fps:
        with open(fp) as doc:
            # This is memory effecient. We do not want to use doc.read()
            # since this will try and load the whole file into memory
            for line in doc:
                words = line.split()
                for word in words:
                    word = word.replace("'", "")  # remove the quote marks
                    if maybe_add_word(bank, word, ngram_set, keep_chars):
                        seen_keep_chars |= set(word)

    unseen_keep_chars = keep_chars - seen_keep_chars
    unseen_count = len(unseen_keep_chars)
    print(
        f"Following {unseen_count}/{len(keep_chars)} characters not seen in any words {unseen_keep_chars}."
    )

    words = remove_substring_words(bank)
    res = set()
    for word in words:
        # if word_freq[word] <= 2:
        #    continue
        res.add(word)
    with open(out, "w", encoding="utf8") as doc:
        doc.write("\n".join(res))


def remove_substring_words(words:set[str]) -> set[str]:
    res = set()
    auto = ahocorasick.Automaton()
    for word in sorted(words, key=lambda w: -len(w)):
        auto.add_word(word, word)
        res.add(word)
    auto.make_automaton()

    for word in words:
        for _, found in auto.iter(word):
            if word != found:
                try:
                    res.remove(found)
                except:
                    all
    return res



def main():
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(required=True, dest="cmd")

    build = subparsers.add_parser("build")
    build.add_argument(
        "input_files", nargs="+", help="Text files to extract words from"
    )
    build.add_argument("--glyphs", "-g", required=True)
    build.add_argument("-o", "--out", default="out.txt")

    args = parser.parse_args()

    if args.cmd == "build":
        glyphs = None if not args.glyphs else set(args.glyphs)
        build_words(args.input_files, args.out, glyphs)
    else:
        raise ValueError(f"{args.cmd} unsupported command")


if __name__ == "__main__":
    main()
