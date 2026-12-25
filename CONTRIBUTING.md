# Contributing

charlint uses only Python's standard library, plus `tomli` on Python 3.10. Please keep
it that way.

Before you open a pull request, run the tests and charlint itself:

```sh
python3 -m unittest discover tests
python3 charlint.py
```

- **Rules** are at the top of `charlint.py`. A change needs a sample in
  `tests/test_charlint.py`: one that must be blocked, or one that must pass.
- **False alarms:** open an issue with the character's code, such as U+2014, and where
  it is normal.
- **Character data** in `charlint_unicode.py` is generated from Unicode, so do not edit
  it. Change `tools/make_unicode.py`, then run:

  ```sh
  python3 tools/make_unicode.py > unicode.tmp && mv unicode.tmp charlint_unicode.py
  ```

## Releasing

1. In a pull request, change `__version__` in `charlint.py` and the versions in
   `README.md`. A test checks that they match.
2. After merging, tag `main`:

   ```sh
   git switch main && git pull
   git tag -s v0.2.0 -m "charlint 0.2.0" && git push origin v0.2.0
   ```

CI then creates the release and lists the merged pull requests. Never move a tag that
is already published.
