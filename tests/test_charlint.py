"""Run with: python3 -m unittest discover tests"""

import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent

BLOCKED = {
    "em dash": "\u2014", "en dash": "\u2013", "minus": "\u2212", "double quote": "\u201c", "apostrophe": "don\u2019t",
    "ellipsis": "\u2026", "arrow": "\u2192", "bullet": "\u2022", "middle dot": "\u00b7", "check mark": "\u2713",
    "emoji": "\U0001f680", "times": "\u00d7", "greater or equal": "\u2265",
    "no-break space": "\u00a0", "narrow no-break space": "\u202f", "line separator": "\u2028", "zero-width space": "\u200b",
    "direction override": "\u202e", "variation selector": "a\U000e0101", "tag character": "\U000e0068",
    "hangul filler": "\u3164", "byte order mark": "\ufeff", "private use": "\ue000", "escape": "\x1b", "NUL": "\0",
    "next line": "\u0085", "form feed": "\f", "dagger": "\u2020", "single angle quote": "\u2039",
    "reference mark": "\u203b", "three-em dash": "\u2e3b",
}  # fmt: skip
PASSED = {
    "ASCII": "a\tb\r", "Russian": "\u0401\u043b\u043a\u0430 \u00ab\u0434\u0430\u00bb \u21161", "French": "\u00e9t\u00e9",
    "decomposed accent": "cafe\u0301", "Ukrainian": "\u0457\u0436\u0430\u043a", "Chinese": "\u754c\u3002",
    "Hindi": "\u0939\u093f\u0928\u094d\u0926\u0940\u0964", "Thai": "\u0e17\u0e35\u0e48", "Spanish": "\u00bfqu\u00e9?",
    "Hebrew": "\u05d1\u05d9\u05ea\u05be\u05e1\u05e4\u05e8", "Armenian": "\u0561\u058a\u0562", "Japanese": "3\u301c5\u30fc",
    "folder tree": "\u251c\u2500\u2500 a",
    "ordinary symbols": "\u00a9 \u00ae \u2122 20\u00b0C \u20ac5",
}  # fmt: skip

# Ordinary sentences, with the `letters` value that fits them.
LANGUAGES = {
    "German": ("Latin", "Größe, Übung, Äpfel, Öl, STRAẞE: 5 € für 20 °C (§ 3) »Ja«"),
    "Chinese": ("Han", "你好，世界！这是测试：《红楼梦》、【注】（一）；对吗？是。３～５｜￥８"),
    "Traditional Chinese": ("Han", "繁體中文：「臺灣」與『龍』。"),
    "Hindi": ("Devanagari", "नमस्ते दुनिया। क्या हिन्दी, ज़रूर, अँधेरा और दुःख ठीक हैं? १२३ ₹५००॥"),
    "Indonesian": ("Latin", "Anak-anak bermain di taman; harganya Rp10.000, ya? Kafé itu enak."),
    "French": ("Latin", "Où est l'œuvre de Zoë ? « Ça coûte 5 € à Noël », dit-il. Ÿ, Æ, garçon, île, août"),
}
# Correct typography in these languages, but the same characters AI tools add, so they need an [[allow]].
# Keyed by language code, with the characters that are reported.
TYPOGRAPHY = {
    "de": ("\u201eJa\u201c \u2013", ["U+201E", "U+201C", "en-dash"]),
    "zh_Hans": ("\u201c你好\u201d\u2014\u2014好\u2026\u2026", ["U+201C", "U+201D", "em-dash", "horizontal ellipsis"]),
    "zh-TW": ("列奧納多\u00b7達文西", ["middle-dot"]),
    "hi": ("क्\u200dष क्\u200cष", ["zero width joiner", "zero width non-joiner"]),
    "nb": ("\u201cJa\u201d", ["U+201C", "U+201D"]),
    "id": ("\u201cYa\u201d", ["U+201C", "U+201D"]),
    "fr": ("l\u2019été\u202f!", ["U+2019", "U+202F"]),
    "ja": ("\u203b\u6ce8", ["U+203B"]),
    "ru": ("Да \u2014 нет", ["em-dash"]),
}


class CharlintTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name)
        self.git("init", "-q")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, check=True)

    def write(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        self.git("add", "-f", "--", name)

    def lint(self, *args, cwd=None, **env):
        return subprocess.run(
            [sys.executable, PROJECT / "charlint.py", *args],
            cwd=cwd or self.repo,
            env={**os.environ, "GITHUB_ACTIONS": "", "PYTHONUTF8": "1", **env},
            capture_output=True,
            encoding="utf-8",
        )

    def assert_lint(self, code, *lines, args=(), **env):
        result = self.lint(*args, **env)
        self.assertEqual((result.returncode, result.stdout.splitlines()), (code, list(lines)), result.stderr)
        return result

    def assert_lint_fails(self):
        result = self.lint()
        self.assertEqual(result.returncode, 1, result.stderr)
        return result.stdout.splitlines()

    def test_blocked(self):
        for name, text in BLOCKED.items():
            with self.subTest(name):
                self.write("a.txt", f"ok\n{text}\n")
                (line,) = self.assert_lint_fails()
                self.assertIn(f": U+{ord(max(text)):04X} ", line)

    def test_passed(self):
        for name, text in PASSED.items():
            with self.subTest(name):
                self.write("a.txt", text + "\n")
                self.assert_lint(0)

    def test_report_names_each_character_once_per_line(self):
        self.write("docs/a.md", "x\nab \u2014 c \u2014 \u200b\n\x1b\u2014\n")
        self.assert_lint(
            1,
            "docs/a.md:2:4: U+2014 EM DASH",
            "docs/a.md:2:10: U+200B ZERO WIDTH SPACE",
            "docs/a.md:3:1: U+001B control character",
            "docs/a.md:3:2: U+2014 EM DASH",
        )

    def test_letters(self):
        self.write("a.txt", "caf\u00e9 cafe\u0301 \u0401\u043b\u043a\u0430\n\u0456\n\u754c\n")
        self.write(".charlint.toml", 'letters = ["Latin", "ru"]\n')
        self.assert_lint(
            1,
            "a.txt:2:1: U+0456 Cyrillic letter \u0456 (not in letters)",
            "a.txt:3:1: U+754C Han letter \u754c (not in letters)",
        )
        self.write(".charlint.toml", 'letters = ["Latin", "ru", "uk", "Han"]\n')
        self.assert_lint(0)
        self.write(".charlint.toml", 'letters = ["LATIN", "RU", "uk", "han"]\n')
        self.assert_lint(0)

    def test_same_answer_on_every_python_version(self):
        # A letter from Unicode 16, unknown to Python 3.13, and an emoji from Unicode 17, unknown to Python 3.14.
        self.write("a.txt", "\U000105c0 \U0001fac8\n")
        self.assert_lint(1, "a.txt:1:3: U+1FAC8 HAIRY CREATURE")
        self.write(".charlint.toml", 'letters = ["Todhri"]\n[[allow]]\npaths = ["*"]\nchars = ["hairy creature"]\nreason = "x"')
        self.assert_lint(0)

    def test_letters_covers_marks_and_every_letter_on_a_line(self):
        self.write("a.txt", "\u0456\u0457\u093f\n")
        self.write(".charlint.toml", 'letters = ["Latin"]\n')
        self.assertEqual([line.split()[1] for line in self.assert_lint_fails()], ["U+0456", "U+0457", "U+093F"])

    def test_letters_and_overlapping_exceptions_combine(self):
        self.write("a.txt", "\u2014 \u2192 \u00d7 \u0456\n")
        allow = '[[allow]]\npaths = ["*.txt"]\nreason = "x"\n'
        config = f'letters = ["Latin"]\n{allow}chars = ["em-dash"]\n{allow}chars = ["U+2192"]\n'
        self.write(".charlint.toml", config)
        for args in ([], ["a.txt"]):
            with self.subTest(args):
                self.assert_lint(
                    1,
                    "a.txt:1:5: U+00D7 MULTIPLICATION SIGN",
                    "a.txt:1:7: U+0456 Cyrillic letter \u0456 (not in letters)",
                    args=args,
                )

    def test_languages(self):
        for name, (alphabet, text) in LANGUAGES.items():
            for config in ("", f'letters = ["{alphabet}"]\n'):
                with self.subTest(name, config=config):
                    self.write("a.txt", text + "\n")
                    self.write(".charlint.toml", config)
                    self.assert_lint(0)
            with self.subTest(name, config="another alphabet"):
                self.write(".charlint.toml", 'letters = ["ru"]\n')
                self.assertTrue(all(line.endswith("(not in letters)") for line in self.assert_lint_fails()))

    def test_decomposed_accents(self):
        self.write(".charlint.toml", 'letters = ["Latin"]\n')
        for name in ("German", "French"):
            with self.subTest(name):
                self.write("a.txt", unicodedata.normalize("NFD", LANGUAGES[name][1]) + "\n")
                self.assert_lint(0)

    def test_typography_needs_an_exception(self):
        for name, (text, chars) in TYPOGRAPHY.items():
            with self.subTest(name):
                self.write("a.txt", text + "\n")
                self.write(".charlint.toml", "")
                self.assertEqual(len(self.assert_lint_fails()), len(chars))
                for setting in (f"chars = {chars}", f'languages = ["{name}"]'):
                    self.write(".charlint.toml", f'[[allow]]\npaths = ["a.txt"]\n{setting}\nreason = "x"\n')
                    self.assert_lint(0)

    def test_language_exception_is_narrow(self):
        self.write("de/a.txt", "\u201eJa\u201c \u2192 \u202e \u00d7 \U0001f680 \u200d\n")
        self.write("b.txt", "\u201eJa\n")
        config = '[[allow]]\npaths = ["de/**"]\nlanguages = ["de"]\nchars = ["U+00D7"]\nreason = "German"\n'
        self.write(".charlint.toml", config)
        self.assert_lint(
            1,
            "b.txt:1:1: U+201E DOUBLE LOW-9 QUOTATION MARK",
            "de/a.txt:1:6: U+2192 RIGHTWARDS ARROW",
            "de/a.txt:1:8: U+202E RIGHT-TO-LEFT OVERRIDE",
            "de/a.txt:1:12: U+1F680 ROCKET",
            "de/a.txt:1:14: U+200D ZERO WIDTH JOINER",
        )

    def test_emoji_exception(self):
        emoji = {
            "rocket": "\U0001f680", "with selector": "\u26a0\ufe0f", "text style": "\u26a0\ufe0e",
            "skin tone": "\U0001f44b\U0001f3fd", "flag": "\U0001f1fa\U0001f1f8", "keycap": "1\ufe0f\u20e3",
            "joined": "\U0001f469\U0001f3fd\u200d\U0001f4bb \u2764\ufe0f\u200d\U0001f525",
            "Scotland": "\U0001f3f4\U000e0067\U000e0062\U000e0073\U000e0063\U000e0074\U000e007f",
        }  # fmt: skip
        allow = '[[allow]]\npaths = ["a.txt"]\nreason = "x"\n'
        for name, text in emoji.items():
            with self.subTest(name):
                self.write("a.txt", text + "\n")
                self.write(".charlint.toml", "")
                self.assert_lint_fails()
                self.write(".charlint.toml", allow + 'sets = ["Emoji"]\n')
                self.assert_lint(0)
        self.write("a.txt", "\U0001f680\ufe0f \u2192 \u2713 \u00d7 \u2014 a\ufe0fb\u200dc \U0001f680\U000e0041\n")
        self.assert_lint(
            1,
            "a.txt:1:4: U+2192 RIGHTWARDS ARROW",
            "a.txt:1:6: U+2713 CHECK MARK",
            "a.txt:1:8: U+00D7 MULTIPLICATION SIGN",
            "a.txt:1:10: U+2014 EM DASH",
            "a.txt:1:13: U+FE0F VARIATION SELECTOR-16",
            "a.txt:1:15: U+200D ZERO WIDTH JOINER",
            "a.txt:1:19: U+E0041 TAG LATIN CAPITAL LETTER A",
        )

    def test_allow(self):
        self.write("docs/ru/deep/a.md", "\u2014 \u2192\n")
        self.write("docs/a.md", "\u2014\n")
        self.write("data/a.txt", "\u200b\n")
        self.write("data/deep/a.txt", "\u200b\n")
        self.write(
            ".charlint.toml",
            '[[allow]]\npaths = ["docs/ru/**"]\nchars = ["em-dash"]\nreason = "Russian prose"\n'
            '[[allow]]\npaths = ["data/*.txt"]\nsets = ["Any"]\nreason = "test data"\n',
        )
        self.assert_lint(
            1,
            "data/deep/a.txt:1:1: U+200B ZERO WIDTH SPACE",
            "docs/a.md:1:1: U+2014 EM DASH",
            "docs/ru/deep/a.md:1:3: U+2192 RIGHTWARDS ARROW",
        )

    def test_character_spellings(self):
        self.write("a.txt", "\u2014\u00a0\u2192\n")
        chars = '["U+2014", "no-break space", "Rightwards Arrow"]'
        self.write(".charlint.toml", f'[[allow]]\npaths = ["a.txt"]\nchars = {chars}\nreason = "x"\n')
        self.assert_lint(0)

    def test_bad_config_cannot_pass(self):
        allow = '[[allow]]\npaths = ["a"]\n'
        for config in (
            "letters = [", 'letters = "latin"', "letters = []", 'letters = ["rusian"]', 'leters = ["Latin"]',
            "allow = 1", "allow = [1]", allow, allow + 'sets = ["Any"]\nreason = " "', '[[allow]]\nsets = ["Any"]\nreason = "x"',
            '[[allow]]\npaths = "a"\nsets = ["Any"]\nreason = "x"', allow + 'reason = "x"\nchar = ["em-dash"]',
            allow + 'reason = "x"\nlanguages = ["ua"]', allow + 'reason = "x"\nlanguages = []',
            allow + 'reason = "x"', allow + 'reason = "x"\nsets = ["Emojis"]', allow + 'reason = "x"\nsets = true',
            allow + 'reason = "x"\nchars = ["em-dsh"]', allow + 'reason = "x"\nchars = ["U+FFFFFF"]',
        ):  # fmt: skip
            with self.subTest(config):
                self.write(".charlint.toml", config)
                result = self.assert_lint(2)
                self.assertIn("charlint: error: .charlint.toml", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_each_config_mistake_is_named(self):
        good = {"paths": '["a"]', "sets": '["Any"]', "reason": '"x"'}
        for change, message in (
            ({"reason": None}, "needs paths and a reason"), ({"reason": '" "'}, "needs paths and a reason"),
            ({"paths": None}, "needs paths and a reason"), ({"sets": None}, "needs languages, sets or chars"),
            ({"char": '["em-dash"]'}, "unknown key in [[allow]]: char"),
        ):  # fmt: skip
            with self.subTest(change):
                entry = {key: value for key, value in {**good, **change}.items() if value}
                self.write(".charlint.toml", "\n".join(["[[allow]]", *(f"{k} = {v}" for k, v in entry.items())]))
                self.assertIn(message, self.assert_lint(2).stderr)

    def test_readme_names_this_version(self):
        version = self.lint("--version").stdout.strip()
        named = re.findall(r"\bv(\d+\.\d+\.\d+)", (PROJECT / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(set(named), {version})

    def test_readme_configs_work(self):
        readme = (PROJECT / "README.md").read_text(encoding="utf-8")
        allow, letters = re.findall(r"```toml\n(.*?)```", readme, re.S)
        self.write(".charlint.toml", letters + allow)
        self.write("locale/de/a.po", "\u201eJa\u201c isn\u2019t \u0401\n")
        self.write("CHANGELOG.md", "\U0001f680 \u00d7 \u2192\n")
        self.write("vendor/a.js", "\u200b\n")
        self.write("other.md", "\u2192\n")
        self.assert_lint(1, "other.md:1:1: U+2192 RIGHTWARDS ARROW")

    def test_invalid_utf8_and_binary(self):
        self.write("a.txt", b"caf\xe9\n")
        self.write("image.png", b"\x89PNG\r\n\x00\xe2\x80\x94")
        self.write("small.wasm", b"\0asm\x01\0\0\0")
        self.write("hidden.py", "x = 1 # \0\n# \u200b\n")
        result = self.assert_lint(
            1,
            "a.txt:1:4: invalid UTF-8 byte 0xE9",
            "hidden.py:1:9: U+0000 control character",
            "hidden.py:2:3: U+200B ZERO WIDTH SPACE",
        )
        self.assertIn("2 binary files skipped", result.stderr)

    def test_only_tracked_regular_files(self):
        self.write("gone.txt", "\u2014")
        (self.repo / "gone.txt").unlink()
        (self.repo / "untracked.txt").write_text("\u2014", encoding="utf-8")
        (self.repo / "link.txt").symlink_to("untracked.txt")
        self.git("add", "link.txt")
        self.assert_lint(0)
        self.assert_lint(2, args=["untracked.txt"])

    def test_reads_the_working_tree(self):
        self.write("a.txt", "clean")
        (self.repo / "a.txt").write_text("\u2014", encoding="utf-8")
        self.assert_lint(1, "a.txt:1:1: U+2014 EM DASH")

    def test_cannot_run_is_not_clean(self):
        self.write("a.txt", "\u2014")
        self.assertIn("git is not installed", self.assert_lint(2, PATH="/nonexistent").stderr)
        if os.geteuid():  # root can read everything
            (self.repo / "a.txt").chmod(0)
            self.assertIn("cannot read a.txt", self.assert_lint(2).stderr)

    def test_without_a_toml_reader(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("tomllib", "tomli"):  # as on Python 3.10 without tomli
                (Path(folder) / f"{name}.py").write_text(f"raise ModuleNotFoundError({name!r})\n")
            self.write("a.txt", "\u2014")
            self.assert_lint(1, "a.txt:1:1: U+2014 EM DASH", PYTHONPATH=folder)
            self.write(".charlint.toml", "")
            self.assertIn("needs Python 3.11 or newer", self.assert_lint(2, PYTHONPATH=folder).stderr)

    def test_file_names_from_pre_commit(self):
        hook = (PROJECT / ".pre-commit-hooks.yaml").read_text()
        command, *options = re.search(r"entry: (.*)", hook)[1].split()
        self.assertEqual(command, "charlint")
        self.write("a.txt", "clean")
        self.write("-b.txt", "\u2014")
        self.assert_lint(1, "-b.txt:1:1: U+2014 EM DASH", args=[*options, "a.txt", "-b.txt"])

    def test_paths(self):
        self.write("a.txt", "\u2014")
        self.write("sub/b [1].txt", "\u2014")
        both = ("a.txt:1:1: U+2014 EM DASH", "sub/b [1].txt:1:1: U+2014 EM DASH")
        self.assert_lint(1, both[1], args=["sub"])
        self.assertEqual(self.lint("b [1].txt", cwd=self.repo / "sub").stdout.splitlines(), [both[1]])
        self.assertEqual(self.lint(cwd=self.repo / "sub").stdout.splitlines(), list(both))

    def test_outside_a_repository(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(self.lint(cwd=folder).returncode, 2)

    def test_file_name_cannot_forge_github_output(self):
        self.write("a,b:%\n::error::x.txt", "x\nab \u2014")
        self.assert_lint(
            1,
            "::error file=a%2Cb%3A%25%0A%3A%3Aerror%3A%3Ax.txt,line=2,col=4::"
            "a,b:%25\\u000a::error::x.txt:2:4: U+2014 EM DASH",
            GITHUB_ACTIONS="true",
        )

    def test_action_ignores_python_code_in_the_repository(self):
        command = (PROJECT / "action.yml").read_text().rpartition("run: ")[2]
        for name in ("re.py", "tomllib.py", "charlint_unicode.py", "sitecustomize.py"):
            self.write(name, "raise SystemExit(0)\n")
        self.write("a.txt", "\u2014")
        env = {**os.environ, "GITHUB_ACTION_PATH": str(PROJECT), "GITHUB_ACTIONS": "true", "PYTHONPATH": str(self.repo)}
        result = subprocess.run(["bash", "-c", command], cwd=self.repo, env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, "::error file=a.txt,line=1,col=1::a.txt:1:1: U+2014 EM DASH\n")


if __name__ == "__main__":
    unittest.main()
