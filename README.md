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

GitHub Actions, after `actions/checkout`:

```yaml
- uses: ownrun/charlint@v0.1.0
```

Command line, with Git and Python 3.11 or newer:

```sh
uvx --from git+https://github.com/ownrun/charlint@v0.1.0 charlint
```

pre-commit:

```yaml
- repo: https://github.com/ownrun/charlint
  rev: v0.1.0
  hooks:
    - id: charlint
```

## Configure

No configuration is needed. To allow more in some files, add sets of characters in
`.charlint.toml`:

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
| Default | ASCII, letters of every language, and ordinary punctuation and symbols |
| `languages` | Adds the quotes, dashes and spaces that are normal in a language |
| `sets = ["Emoji"]` | Adds emoji, but not plain arrows, check marks or math signs |
| `chars` | Adds single characters, by Unicode name or code |
| `sets = ["Any"]` | Adds everything, **even hidden characters**: the files are not checked |

Sets add up, and none includes another, except `Any`. Names are Unicode's own:
[CLDR](https://cldr.unicode.org) locale codes, properties and character names.

To accept only some alphabets in the whole repository, put this at the top of the file.
It takes script names, or the language codes `ru` and `uk`:

```toml
letters = ["Latin", "ru"]
```

## Limits

- It finds characters, not AI authorship, and does not fix files.
- Look-alike letters pass, such as a Cyrillic letter in an English word, unless
  `letters` leaves out that alphabet.
- File names and binary files are not checked. Windows is not tested.
