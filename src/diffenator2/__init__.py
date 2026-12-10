from __future__ import annotations
import json
import logging
import os
import shlex
import subprocess
import tempfile
from ninja.ninja_syntax import Writer, escape as ninja_escape
from diffenator2.renderer import FONT_SIZE
from diffenator2.utils import dict_coords_to_string, partition, resource_filename
from diffenator2.font import DFont, get_font_styles
from diffenator2.matcher import FontMatcher
import shutil
import ninja


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


MAX_STYLES = 1
THRESHOLD = 0.90  # Percent difference
NINJA_BUILD_FILE = "build.ninja"


def _quote_arg(arg: str) -> str:
    """Quote one argument for the command line of a ninja rule.

    Ninja gives each command to /bin/sh on POSIX and to CreateProcess on
    Windows. Ninja also expands "$" before it runs the command."""
    if os.name == "nt":
        quoted = subprocess.list2cmdline([arg])
    else:
        quoted = shlex.quote(arg)
    return ninja_escape(quoted)


class NinjaBuilder:
    NINJA_LOG_FILE = ".ninja_log"
    NINJA_BUILD_FILE = "build.ninja"

    def __init__(self, cli_args):
        self.cli_args = cli_args
        self.ninja_file = open(NINJA_BUILD_FILE, "w", encoding="utf8")
        self.w = Writer(self.ninja_file)
        # Ninja gives each command to a shell. Font data (style names, file
        # names) must not get to the shell, so each sub-command reads its
        # arguments from a JSON file. The ninja file has only the file path.
        self.args_dir = tempfile.mkdtemp(prefix="diffenator2-")
        self.args_count = 0

    def _args_file(self, args: dict) -> str:
        """Write args to a new JSON file. Return the path, quoted for ninja.

        Each file has a different name. Thus each command line is different
        and ninja does not skip a build which has new arguments."""
        self.args_count += 1
        path = os.path.join(self.args_dir, f"args-{self.args_count}.json")
        with open(path, "w", encoding="utf8") as doc:
            json.dump(args, doc)
        return _quote_arg(path)

    def run(self):
        self.w.close()
        ninja._program("ninja", [])

    def proof_fonts(self):
        self.ninja_file = open(NINJA_BUILD_FILE, "w", encoding="utf8")
        self.w = Writer(self.ninja_file)
        self.w.rule("proofing", "_diffbrowsers $args_file")
        self.w.newline()
        self.w.build(
            self.cli_args["out"],
            "proofing",
            variables={"args_file": self._args_file(self.cli_args)},
        )
        self.run()
        self.w.close()
        self.ninja_file.close()

    def diff_fonts(self, fonts_before, fonts_after):
        self.ninja_file = open(NINJA_BUILD_FILE, "w", encoding="utf8")
        self.w = Writer(self.ninja_file)
        if self.cli_args["diffbrowsers"]:
            self.w.rule("diffbrowsers", "_diffbrowsers $args_file")
            self.w.build(
                self.cli_args["out"],
                "diffbrowsers",
                variables={"args_file": self._args_file(self.cli_args)},
            )
        self.w.newline()

        if self.cli_args["diffenator"]:
            self.w.rule("diffenator", "_diffenator $args_file")
            matcher = FontMatcher(fonts_before, fonts_after)

            getattr(matcher, self.cli_args["styles"])(self.cli_args["filter_styles"])
            styles = zip(matcher.old_styles, matcher.new_styles)
            for idx, (old_style, new_style) in enumerate(styles):
                coords = new_style.coords
                # The target is only a label for ninja. Do not use the style
                # name: it comes from the font and ninja reads it as syntax.
                o = os.path.join(self.cli_args["out"], f"diffenator-{idx}")
                args = {
                    **self.cli_args,
                    "coords": dict_coords_to_string(coords),
                    "old_font": old_style.font.ttFont.reader.file.name,
                    "new_font": new_style.font.ttFont.reader.file.name,
                    "out": self.cli_args["out"],
                }
                self.w.build(
                    o, "diffenator", variables={"args_file": self._args_file(args)}
                )
        self.run()
        self.w.close()
        self.ninja_file.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        # rm ninja cache files so we can rerun the tool
        self.ninja_file.close()
        shutil.rmtree(self.args_dir, ignore_errors=True)
        if os.path.exists(self.NINJA_BUILD_FILE):
            os.remove(self.NINJA_BUILD_FILE)
        if os.path.exists(self.NINJA_LOG_FILE):
            os.remove(self.NINJA_LOG_FILE)


def ninja_proof(
    fonts,
    out: str = "out",
    styles="instances",
    filter_styles: str = "",
    characters: str = ".*",
    pt_size: int = 20,
    command="proof",
    user_wordlist: str = "",
    diffbrowsers_templates=[],
    **kwargs
):
    if not os.path.exists(out):
        os.mkdir(out)

    args = {
        **locals(),
        **locals().pop("kwargs"),
        **{"fonts": [f.path for f in fonts]}
    }
    with NinjaBuilder(cli_args=args) as builder:
        if filter_styles:
            builder.proof_fonts()
            return

        font_styles = get_font_styles(fonts, styles)
        partitioned = partition(font_styles, MAX_STYLES)
        for font_styles in partitioned:
            filter_styles = "|".join(s.name for s in font_styles)
            builder.cli_args["out"] = out
            builder.cli_args["filter_styles"] = filter_styles
            builder.proof_fonts()


def ninja_diff(
    fonts_before: list[DFont],
    fonts_after: list[DFont],
    diffbrowsers: bool = True,
    diffenator: bool = True,
    out: str = "out",
    imgs: bool = False,
    styles: str = "instances",
    characters: str = ".*",
    user_wordlist: str = "",
    filter_styles: str = "",
    font_size: int = 20,
    pt_size: int = 20,
    threshold: float = THRESHOLD,
    precision: int = FONT_SIZE,
    no_words: bool = False,
    no_tables: bool = False,
    diffenator_template = resource_filename(
        "diffenator2", os.path.join("templates", "diffenator.html")
    ),
    command="diff",
    diffbrowsers_templates=[],
    debug_gifs: bool = False,
    **kwargs
):
    args = {
        **locals(),
        **locals().pop("kwargs"),
        **{"fonts_before": [f.path for f in fonts_before]},
        **{"fonts_after": [f.path for f in fonts_after]}
    }
    if not os.path.exists(out):
        os.mkdir(out)

    with NinjaBuilder(cli_args=args) as builder:
        if filter_styles:
            builder.diff_fonts(fonts_before, fonts_after)
            return

        matcher = FontMatcher(fonts_before, fonts_after)
        getattr(matcher, styles)()
        if not matcher.old_styles and not matcher.new_styles:
            raise ValueError(
                f"Matcher was not able to detect any matching styles for {styles} "
                "method.\nPlease ensure that variable fonts have fvar instances, "
                "both fonts have designspaces which overlap or ensure that both "
                "sets of static fonts have some matching styles."
            )

        partitioned = partition(matcher.old_styles, MAX_STYLES)
        for p in partitioned:
            filter_styles = "|".join(style.name for style in p)
            builder.cli_args["out"] = out
            builder.cli_args["filter_styles"] = filter_styles
            builder.diff_fonts(fonts_before, fonts_after)
