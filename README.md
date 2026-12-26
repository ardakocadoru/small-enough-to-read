# Small Enough to Read

Learn how Git works by reading a version control program from top to bottom. It's 508 lines of Python, comments included, and the real Git can open what it writes.

**[Follow it step by step](https://ardakocadoru.github.io/small-enough-to-read/version-control/)** (free, in your browser) or **[read the source](version-control/keep.py)**

[![The reading page. On the left, the command keep commit. In the middle, the program printed on green-bar paper, with the lines that ran marked in yellow. On the right, the new commit, tree and branch files.](docs/reader.png)](https://ardakocadoru.github.io/small-enough-to-read/version-control/)

Git's own source is far too big to read in one sitting. The idea underneath is small: a few kinds of file, each named after what's inside it. This program has that idea and very little else.

The page plays back a short session. For each command, it marks the exact lines that ran and shows every file they left in `.git`. The marks come from running the program and recording it, so they can't drift from the code.

## What you'll understand afterwards

- why a commit has that long name, and why you can't quietly change an old one
- what `git add` really does, and what the index is
- why making a branch is instant, however big the project is
- why switching branches doesn't lose anything
- that Git stores whole files, not differences, until it packs them

## Try it

You need Python 3.10 or later. There's nothing to install.

```sh
git clone https://github.com/ardakocadoru/small-enough-to-read
mkdir demo
cd demo
python ../small-enough-to-read/version-control/keep.py init
```

Then make a file and use `add`, `commit`, `status`, `log`, `branch`, `switch` and `show` the same way. At any point, run `git log` or `git fsck` in the same folder and see what Git makes of it.

Commits are signed as "Someone" unless you set `GIT_AUTHOR_NAME` and `GIT_AUTHOR_EMAIL`.

## How we know it's right

The tests run keep and Git side by side:

- Git checks everything keep writes with `git fsck --strict`, and finds nothing wrong
- both programs give the same folder the same name, byte for byte
- each one carries on from a history the other started
- twelve rounds of random changes end up the same in both

They also check that keep refuses to overwrite unsaved work, notices damaged objects, and rejects file names that would write outside the folder.

```sh
python -m unittest discover tests
```

## What it leaves out

Merging, remotes, `.gitignore`, links, submodules, line-ending conversion, and repositories that Git has packed, which includes most clones. When keep meets something it can't handle, it stops and says so. Use it to understand Git, not to replace it.

Like most Git repositories, it names objects with SHA-1. That hash is no longer safe against someone who sets out to forge a match, so Git checks for known attacks and also supports SHA-256. keep does neither.

## Programs

| Program | Works with | Status |
| --- | --- | --- |
| [Version control](version-control/keep.py) | Git | Ready |
| A web server | Any browser | Planned |
| A database | SQLite files | Planned |

Each one has to be short enough to read in one sitting, use no libraries, and work with the real thing.

## Go deeper

- [Git Internals](https://git-scm.com/book/en/v2/Git-Internals-Plumbing-and-Porcelain), the chapter of Pro Git about the same files
- [The index format](https://git-scm.com/docs/index-format), described by the people who made it
- [Write yourself a Git](https://github.com/thblt/write-yourself-a-git) and [Gitlet](https://github.com/maryrosecook/gitlet), two other small versions of Git

## Contributing

Corrections are welcome, and so are clearer explanations. Start with [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE). The fonts, Spline Sans and Spline Sans Mono, are included under the [SIL Open Font License](site/assets/fonts).

Git is a trademark of Software Freedom Conservancy, and SQLite of Hipp, Wyrick & Company. This project isn't connected to or endorsed by either of them.
