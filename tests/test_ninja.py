import json
import os
import re
import shlex

import pytest

import diffenator2
from diffenator2 import NinjaBuilder, NINJA_BUILD_FILE, _quote_arg
from diffenator2.font import DFont
from . import *


# Characters which a shell or ninja reads as syntax
STYLE_NAME = 'A "b" $c `d` | e\nf'


@pytest.fixture
def ninja_run(tmp_path, monkeypatch):
    """Do not run ninja. Keep the text of each ninja file and the content of
    each args file."""
    runs = []

    def fake_program(name, args):
        with open(NINJA_BUILD_FILE, encoding="utf8") as doc:
            text = doc.read()
        args_files = []
        # The ninja writer wraps a long line with "$" at the end of the line
        for line in re.sub(r"\$\n\s*", "", text).splitlines():
            if line.strip().startswith("args_file = "):
                # Ninja reads "$$" as "$"
                value = line.split(" = ", 1)[1].replace("$$", "$")
                (path,) = shlex.split(value)
                with open(path, encoding="utf8") as doc:
                    args_files.append(json.load(doc))
        runs.append((text, args_files))
        return 0

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(diffenator2.ninja, "_program", fake_program)
    return runs


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell quoting")
def test_proof_args_go_into_json_file(ninja_run):
    cli_args = {"out": "out", "command": "proof", "filter_styles": STYLE_NAME}
    with NinjaBuilder(cli_args) as builder:
        builder.proof_fonts()
        args_dir = builder.args_dir

    ((text, args_files),) = ninja_run
    assert "_diffbrowsers $args_file" in text
    for part in ('"b"', "$c", "`d`", "| e", "\nf"):
        assert part not in text
    assert args_files == [cli_args]
    # The builder removes its files
    assert not os.path.exists(args_dir)
    assert not os.path.exists(NINJA_BUILD_FILE)


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell quoting")
def test_diff_args_go_into_json_file(ninja_run):
    cli_args = {
        "out": "out",
        "command": "diff",
        "diffbrowsers": True,
        "diffenator": True,
        "styles": "instances",
        "filter_styles": "Medium|Bold",
    }
    fonts_before = [DFont(mavenpro_vf, suffix="old")]
    fonts_after = [DFont(mavenpro_vf_mod, suffix="new")]
    with NinjaBuilder(cli_args) as builder:
        builder.diff_fonts(fonts_before, fonts_after)

    ((text, args_files),) = ninja_run
    # No style name and no font path in the ninja file
    for part in ("Medium", "Bold", "MavenPro"):
        assert part not in text

    diffbrowsers, *diffenators = args_files
    assert diffbrowsers == cli_args
    assert len(diffenators) == 2
    for args in diffenators:
        assert args["old_font"] == mavenpro_vf
        assert args["new_font"] == mavenpro_vf_mod
        assert args["coords"]


def test_each_run_has_a_different_command(ninja_run):
    """If two runs have the same command line, ninja skips the second run."""
    with NinjaBuilder({"out": "out", "filter_styles": "Regular"}) as builder:
        builder.proof_fonts()
        builder.cli_args["filter_styles"] = "Bold"
        builder.proof_fonts()

    (text_a, args_a), (text_b, args_b) = ninja_run
    assert text_a != text_b
    assert args_a[0]["filter_styles"] == "Regular"
    assert args_b[0]["filter_styles"] == "Bold"


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell quoting")
@pytest.mark.parametrize(
    "arg, expected",
    [
        ("/tmp/args-1.json", "/tmp/args-1.json"),
        ("/tmp/a b/args-1.json", "'/tmp/a b/args-1.json'"),
        ("/tmp/$a/args-1.json", "'/tmp/$$a/args-1.json'"),
    ],
)
def test_quote_arg(arg, expected):
    assert _quote_arg(arg) == expected
