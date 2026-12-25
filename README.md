# charlint

**Keep AI punctuation and invisible characters out of your repository.**

AI tools write em dashes, curly quotes, arrows and emoji where people type plain
ASCII. Attackers hide code in characters nobody can see. charlint reports both, and
leaves the letters of every language alone.

```
docs/a.md:12:40: U+2014 EM DASH
src/app.py:3:9: U+200B ZERO WIDTH SPACE
```

## Use

charlint needs Git and Python 3.10 or newer. It checks the text files Git tracks, so
`git add` new files first.

GitHub Actions, after `actions/checkout`. To use a config file on `ubuntu-22.04`, add
`actions/setup-python` with Python 3.11 or newer too:

```yaml
- uses: ownrun/charlint@v0.1.0
```

Command line, with [uv](https://docs.astral.sh/uv/):

```sh
uvx --from git+https://github.com/ownrun/charlint@v0.1.0 charlint
```

pre-commit, under `repos:` in `.pre-commit-config.yaml`:

```yaml
- repo: https://github.com/ownrun/charlint
  rev: v0.1.0
  hooks:
    - id: charlint
```

## Configure

By default, charlint blocks Unicode's symbols, its hidden characters and its
[General Punctuation](https://www.unicode.org/charts/PDF/U2000.pdf) block, which has
the dashes, curly quotes, bullets and ellipsis.

To allow more in some files, add sets of characters in `.charlint.toml` at the top of
the repository:

```toml
[[allow]]
paths = ["locale/de/**"]
languages = ["de", "en"]
reason = "German translation of English text"

[[allow]]
paths = ["CHANGELOG.md"]
sets = ["Emoji"]
chars = ["multiplication sign", "U+2192"]
reason = "section icons"

[[allow]]
paths = ["vendor/**"]
sets = ["Any"]
reason = "third-party code"
```

| Set | Characters |
|---|---|
| Default | Printable ASCII, letters of every language, and ordinary punctuation and symbols |
| `languages` | Adds the quotes, dashes and spaces that are normal in a language, and the invisible joiners some scripts need |
| `sets = ["Emoji"]` | Adds Unicode's emoji. A few arrows and check marks count, such as U+2714, but not U+2192 or U+2713 |
| `chars` | Adds single characters, by Unicode name or code |
| `sets = ["Any"]` | Adds everything, **even hidden characters**: the files are not checked |

Sets add up. Names are Unicode's own:
[CLDR](https://cldr.unicode.org) locale codes, properties and character names.

To accept only some alphabets in the whole repository, put this at the top of the file.
It takes script names, or the language codes `ru` and `uk`. ASCII always passes:

```toml
letters = ["Latin", "ru"]
```

## Limits

- It finds characters, not AI authorship, and does not fix files.
- Look-alike letters pass, such as a Cyrillic letter in an English word, unless
  `letters` leaves out that alphabet.
- Characters newer than Unicode 18 are reported as unassigned.
- File names and binary files are not checked. Windows is not tested.

## Character data

From the Unicode Character Database 18.0.0 and Unicode CLDR 49.1.0, © Unicode, Inc.,
used under the [Unicode License v3](LICENSE-UNICODE).
