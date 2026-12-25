#!/usr/bin/env python3
"""Block the characters AI tools commonly add, and invisible ones, in a Git repository's tracked text files."""

import argparse
import functools
import os
import re
import subprocess
import sys
import unicodedata

import charlint_letters as data

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    try:
        import tomli as tomllib
    except ModuleNotFoundError:
        tomllib = None

__version__ = "0.1.0"

CONFIG = ".charlint.toml"
# Unicode's own names, matched in any case as Unicode recommends.
LETTERS = {name.lower(): ranges for name, ranges in data.LETTERS.items()}
PUNCTUATION = {code.lower(): ranges for code, ranges in data.PUNCTUATION.items()}
NOT_PLAIN = re.compile(r"[^\t\r\n\x20-\x7e]")

# Math signs, and other symbols: emoji, arrows, check marks.
BLOCKED_CATEGORIES = {"Sm", "So"}
# Symbols too, but ordinary text: copyright, registered, degree, numero and trade mark signs, box drawing,
# and the full-width bar and tilde of Chinese punctuation.
ORDINARY_SYMBOLS = {0x00A9, 0x00AE, 0x00B0, 0x2116, 0x2122, *range(0x2500, 0x2580), 0xFF5C, 0xFF5E}
# Middle dot, dashes, curly quotes, bullet, ellipsis, long dashes. Not the whole dash category (Pd), which
# includes the hyphens of Hebrew, Armenian and others.
BLOCKED_PUNCTUATION = {0x00B7, *range(0x2010, 0x2016), *range(0x2018, 0x2020), 0x2022, 0x2026, 0x2E3A, 0x2E3B}
# Drawn as nothing, but Unicode calls them letters or marks: Hangul fillers, variation selectors and the like.
INVISIBLE = {
    0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, *range(0x180B, 0x1810), 0x3164,
    *range(0xFE00, 0xFE10), 0xFFA0, *range(0xE0100, 0xE01F0),
}  # fmt: skip
# Named sets for `sets`, by Unicode's own names. A name among a file's allowed characters stands for the whole set.
EMOJI, ANY = "emoji", "any"
UNNAMED = {"Cc": "control character", "Co": "private-use character", "Cn": "unassigned character"}


class CannotRun(Exception):
    """The check could not be done, which must never look like a clean result."""


def git(*args, cwd=None):
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True)
    except FileNotFoundError:
        raise CannotRun("git is not installed") from None
    if done.returncode:
        raise CannotRun(os.fsdecode(done.stderr).strip())
    return os.fsdecode(done.stdout)


def parse_ranges(text):
    pairs = (part.partition("-") for part in text.split())
    return [(int(low, 16), int(high or low, 16)) for low, _, high in pairs]


def parse_char(spec):
    """Accept U+2014, or a Unicode name as "EM DASH" or "em-dash"."""
    if re.fullmatch(r"U\+[0-9A-Fa-f]{4,6}", spec) and int(spec[2:], 16) <= sys.maxunicode:
        return chr(int(spec[2:], 16))
    for name in (spec, spec.replace("-", " ")):
        try:
            char = unicodedata.lookup(name)
        except KeyError:
            continue
        if len(char) == 1:
            return char
    raise CannotRun(f"{CONFIG}: unknown character {spec!r}; use its Unicode name or U+XXXX")


def language_chars(code):
    """Return the punctuation that is normal in a language, falling back from pt-BR to pt."""
    tag = code.replace("_", "-").lower()
    while tag and tag not in PUNCTUATION:
        tag = tag.rpartition("-")[0]
    if not tag:
        raise CannotRun(f"{CONFIG}: unknown language {code!r}; use a code such as de, pt-BR or uk")
    return {chr(char) for low, high in parse_ranges(PUNCTUATION[tag]) for char in range(low, high + 1)}


def emoji_pattern():
    """Match whole emoji, so that selectors and joiners pass only as part of one."""
    one = "[" + "".join(f"{chr(low)}-{chr(high)}" for low, high in parse_ranges(data.EMOJI)) + "]"
    keycap = "[0-9#*]\ufe0f\u20e3"
    region_flag = "\U0001f3f4[\U000e0061-\U000e007a]{5}\U000e007f"  # England, Scotland, Wales
    return re.compile(f"{region_flag}|{keycap}|{one}[\ufe0e\ufe0f]?(?:\u200d{one}\ufe0f?)*")


def strings(table, key):
    value = table[key]
    if not isinstance(value, list) or not value or not all(isinstance(item, str) for item in value):
        raise CannotRun(f"{CONFIG}: {key} must be a non-empty list of strings")
    return value


def check_keys(table, known, where):
    if unknown := set(table) - known:
        raise CannotRun(f"{CONFIG}: unknown key in {where}: {', '.join(sorted(unknown))}")


def load_config(root):
    """Return the allowed letter ranges (None: any letter) and, per file, the allowed characters and named sets."""
    try:
        with open(os.path.join(root, CONFIG), "rb") as file:
            if tomllib is None:
                raise CannotRun(f"{CONFIG}: reading it needs Python 3.11 or newer, or the tomli package")
            config = tomllib.load(file)
    except FileNotFoundError:
        return None, {}
    except (OSError, ValueError) as error:
        raise CannotRun(f"{CONFIG}: {error}") from None
    check_keys(config, {"letters", "allow"}, "the file")

    letters = None
    if "letters" in config:
        names = [name.lower() for name in strings(config, "letters")]
        if unknown := [name for name in names if name not in LETTERS]:
            raise CannotRun(f"{CONFIG}: unknown letters {', '.join(unknown)}; known: {', '.join(data.LETTERS)}")
        letters = [pair for text in (data.SHARED, *(LETTERS[name] for name in names)) for pair in parse_ranges(text)]

    allowed = {}
    entries = config.get("allow", [])
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise CannotRun(f"{CONFIG}: write exceptions as [[allow]]")
    for entry in entries:
        check_keys(entry, {"paths", "chars", "languages", "sets", "reason"}, "[[allow]]")
        if "paths" not in entry or not isinstance(entry.get("reason"), str) or not entry["reason"].strip():
            raise CannotRun(f"{CONFIG}: every [[allow]] needs paths and a reason")
        if not entry.keys() & {"languages", "sets", "chars"}:
            raise CannotRun(f'{CONFIG}: every [[allow]] needs languages, sets or chars; sets = ["Any"] skips the files')
        chars = {parse_char(spec) for spec in strings(entry, "chars")} if "chars" in entry else set()
        for code in strings(entry, "languages") if "languages" in entry else ():
            chars |= language_chars(code)
        for name in strings(entry, "sets") if "sets" in entry else ():
            if name.lower() not in (EMOJI, ANY):
                raise CannotRun(f"{CONFIG}: unknown set {name!r}; known: Emoji, Any")
            chars.add(name.lower())
        paths = [f":(top,glob){path}" for path in strings(entry, "paths")]
        for name in git("ls-files", "-z", "--", *paths, cwd=root).split("\0")[:-1]:
            allowed[name] = allowed.get(name, set()) | chars
    return letters, allowed


def make_rule(letters):
    @functools.cache
    def problem(char):
        """Say what is wrong with a character, or return None."""
        code, category = ord(char), unicodedata.category(char)
        if 0xDC80 <= code <= 0xDCFF:  # how surrogateescape decodes a bad byte
            return f"invalid UTF-8 byte 0x{code - 0xDC00:02X}"
        label = f"U+{code:04X} {unicodedata.name(char, UNNAMED.get(category, 'unnamed character'))}"
        if code in ORDINARY_SYMBOLS:
            return None
        if category in BLOCKED_CATEGORIES or category[0] in "ZC" or code in BLOCKED_PUNCTUATION or code in INVISIBLE:
            return label
        if letters is not None and category[0] in "LM" and not any(low <= code <= high for low, high in letters):
            return f"{label} (not in letters)"
        return None

    return problem


def find(text, problem, allowed):
    """Yield (line, column, problem), once per distinct character on a line."""
    if not NOT_PLAIN.search(text):
        return
    if EMOJI in allowed:
        text = emoji_pattern().sub(lambda match: "x" * len(match.group()), text)  # same length keeps the columns
    for number, line in enumerate(text.split("\n"), start=1):
        seen = set(allowed)
        for match in NOT_PLAIN.finditer(line):
            char = match.group()
            if char not in seen:
                seen.add(char)
                if message := problem(char):
                    yield number, match.start() + 1, message


def printable(name):
    return "".join(c if c.isprintable() else f"\\u{ord(c):04x}" for c in name)


def annotation(name, line, column, message):
    def escape(text):
        return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

    file = escape(name).replace(":", "%3A").replace(",", "%2C")
    return f"::error file={file},line={line},col={column}::{escape(message)}"


def run(paths):
    root = git("rev-parse", "--show-toplevel").removesuffix("\n")
    if paths:
        listing = git("--literal-pathspecs", "ls-files", "-z", "--full-name", "--error-unmatch", "--", *paths)
    else:
        listing = git("ls-files", "-z", cwd=root)
    letters, allowed = load_config(root)
    problem = make_rule(letters)
    on_github = os.environ.get("GITHUB_ACTIONS") == "true"

    checked = binary = found = 0
    for name in dict.fromkeys(listing.split("\0")[:-1]):  # a merge conflict lists a file more than once
        path = os.path.join(root, name)
        if os.path.islink(path) or not os.path.isfile(path):  # link, submodule, or deleted but not yet committed
            continue
        try:
            with open(path, "rb") as file:
                content = file.read()
        except OSError as error:
            raise CannotRun(f"cannot read {printable(name)}: {error.strerror}") from None
        text = content.decode("utf-8", "surrogateescape")
        # A NUL byte inside valid text does not make a file binary, or one could be added to hide the rest.
        # At the very start it does: WebAssembly, fonts and icons begin with one, and source code cannot.
        if content.startswith(b"\0") or b"\0" in content and any("\udc80" <= char <= "\udcff" for char in text):
            binary += 1
            continue
        checked += 1
        exceptions = allowed.get(name, set())
        if ANY in exceptions:
            continue
        for line, column, message in find(text, problem, exceptions):
            found += 1
            message = f"{printable(name)}:{line}:{column}: {message}"
            print(annotation(name, line, column, message) if on_github else message)

    summary = f"charlint: {found} problems in {checked} text files; {binary} binary files skipped"
    print(summary + (f". Add exceptions in {CONFIG}" if found else ""), file=sys.stderr)
    return 1 if found else 0


def main():
    parser = argparse.ArgumentParser(prog="charlint", description=__doc__)
    parser.add_argument("paths", nargs="*", metavar="PATH", help="tracked files or folders (default: whole repository)")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="backslashreplace")
    try:
        return run(args.paths)
    except CannotRun as error:
        print(f"charlint: error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
