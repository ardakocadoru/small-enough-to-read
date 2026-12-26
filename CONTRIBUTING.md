# Contributing

## Corrections

If the program does something Git wouldn't, open an issue with the commands you typed. A failing test is even better. If an explanation lost you, say where. That's a bug too.

## Changes to a program

A program earns its place by being readable. Before adding a feature, ask whether it teaches something new. If a change makes the program longer, it should explain more, not just do more.

- Python's standard library only
- lines up to 80 characters
- every part uses only the parts above it
- comments say why, in short plain sentences

After changing `keep.py` or anything in `tools/`, rebuild the pages with Python 3.12 and run the tests:

```sh
python tools/build.py
python -m unittest discover tests
```

## New programs

Open an issue first. A new program needs to be one that many people use and few have looked inside, and it has to work with the real thing in a way the tests can prove.

## Where code and words come from

Write everything yourself. Work from public documentation and from what the real program does.

- Don't copy or translate code from the original program, or from another small version of it, whatever its license
- Don't paste text or pictures from documentation, books or articles. Explain it in your own words and link to them
- Don't use logos, don't put another project's name in the name of a program, and read its trademark rules first

By contributing, you confirm that the work is yours to share under the MIT license.
