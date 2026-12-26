"""Builds the site: runs a session in keep, and records which lines ran.

    python tools/build.py           write the pages
    python tools/build.py --check   fail if the pages are out of date
"""

import contextlib
import html
import importlib.util
import io
import json
import keyword
import os
import re
import subprocess
import sys
import tempfile
import time
import tokenize
from pathlib import Path

from session import STEPS

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "version-control" / "keep.py"
SITE = ROOT / "site"
START = 1767258000  # 1 January 2026, 09:00 UTC. A fixed time gives fixed names.


class OneSystem:
    """The os module, except that it always says it isn't Windows.

    keep does a few things differently there, and the pages should come out the
    same wherever they're built.
    """

    name = "posix"

    def __getattr__(self, wanted):
        return getattr(os, wanted)


def load_keep():
    spec = importlib.util.spec_from_file_location("keep", SOURCE)
    keep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(keep)
    keep.os = OneSystem()
    return keep


def record(keep, words):
    """Run one command. Return its output, the lines that ran and the calls."""
    lines, calls = set(), []

    def trace(frame, event, _):
        code = frame.f_code
        if code.co_filename != str(SOURCE):
            return None
        if event == "call" and code.co_name.isidentifier() and code.co_name not in calls:
            calls.append(code.co_name)
        if event == "line":
            lines.add(frame.f_lineno)
        return trace

    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        sys.settrace(trace)
        try:
            keep.main(words)
        finally:
            sys.settrace(None)
    return output.getvalue(), lines, calls


def look(keep):
    """Return every file in the folder, in a form people can read."""
    files = {}
    for path in sorted(filter(Path.is_file, Path(".").rglob("*")), key=Path.as_posix):
        name, kind = path.as_posix(), "file"
        if name.startswith(".git/objects/"):
            kind, content = keep.read_object(path.parent.name + path.name)
            if kind == "tree":
                text = ""
                while content:
                    entry, _, content = content.partition(b"\0")
                    text += f"{entry.decode()} {content[:20].hex()}\n"
                    content = content[20:]
            else:
                text = content.decode()
        elif name == ".git/index":
            text = "".join(
                f"{mode:o} {target} {file}\n"
                for file, (mode, target) in keep.read_index().items()
            )
        else:
            text = path.read_text(encoding="utf-8")
        files[name] = {"kind": kind, "text": text}
    return files


def play():
    keep = load_keep()
    os.environ["GIT_AUTHOR_NAME"] = "Ada"
    os.environ["GIT_AUTHOR_EMAIL"] = "ada@example.com"
    os.environ["TZ"] = "UTC"
    clock = START
    keep.time.time = lambda: clock
    keep.time.localtime = time.gmtime
    keep.time.strftime = lambda form, when: (
        "+0000" if form == "%z" else REAL_STRFTIME(form, when)
    )
    steps, before = [], {}
    for step in STEPS:
        for path, content in step.get("write", {}).items():
            Path(path).parent.mkdir(exist_ok=True)
            Path(path).write_bytes(content.encode())
        typed, lines, calls = [], set(), []
        for words in step.get("commands", []):
            output, ran, called = record(keep, words)
            typed.append({"line": show_command("keep", words), "output": output})
            lines |= ran
            calls += [name for name in called if name not in calls]
        for words in step.get("git", []):
            typed.append({"line": show_command("git", words), "output": run_git(words)})
        clock += 600
        now = look(keep)
        files = [
            {
                "path": path,
                "state": "new" if path not in before
                else "same" if before[path] == file else "changed",
                **file,
            }
            for path, file in now.items()
        ]
        gone = sorted(before.keys() - now.keys())
        steps.append({"typed": typed, "lines": sorted(lines), "calls": calls,
                      "files": files, "gone": gone})
        before = now
    return steps


REAL_STRFTIME = time.strftime


def show_command(program, words):
    return " ".join([program, *(f'"{w}"' if " " in w else w for w in words)])


def run_git(words):
    settings = ["-c", "core.abbrev=7", "-c", "color.ui=false", "-c", "log.decorate=short"]
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    done = subprocess.run(["git", *settings, *words], env=env, check=True,
                          capture_output=True, encoding="utf-8")
    assert not done.stderr, done.stderr
    return done.stdout


def paint(source):
    """Return the source as HTML lines, with comments, strings and names marked."""
    lines = source.splitlines()
    marks = [[] for _ in lines]
    previous = ""
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        kind = None
        if token.type == tokenize.COMMENT:
            kind = "c"
        elif token.type == tokenize.STRING or token.type in FSTRINGS:
            kind = "s"
        elif token.type == tokenize.NAME:
            if previous == "def":
                kind = "d"
            elif keyword.iskeyword(token.string):
                kind = "k"
        previous = token.string
        if not kind:
            continue
        (row, start), (last, end) = token.start, token.end
        for line in range(row, last + 1):
            left = start if line == row else 0
            right = end if line == last else len(lines[line - 1])
            if left < right:
                marks[line - 1].append((left, right, kind))
    painted = []
    for text, found in zip(lines, marks):
        out, at = "", 0
        for left, right, kind in sorted(found):
            out += html.escape(text[at:left], quote=False)
            out += f'<i class="{kind}">{html.escape(text[left:right], quote=False)}</i>'
            at = right
        painted.append(out + html.escape(text[at:], quote=False))
    return painted


FSTRINGS = {
    getattr(tokenize, name)
    for name in ("FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END")
    if hasattr(tokenize, name)
}


def build():
    source = SOURCE.read_text(encoding="utf-8")
    here = os.getcwd()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        os.chdir(folder)
        try:
            steps = play()
        finally:
            os.chdir(here)

    painted = paint(source)
    names = {
        m[1]: number
        for number, line in enumerate(source.splitlines(), 1)
        if (m := re.match(r"def (\w+)", line))
    }
    listing = "".join(
        f'<span class="line" id="L{n}">{line}\n</span>' for n, line in enumerate(painted, 1)
    )
    prose = ""
    for number, step in enumerate(STEPS, 1):
        text = "".join(f"<p>{html.escape(p, quote=False)}</p>" for p in step["text"])
        typed = "\n".join(
            f"<b>$ {html.escape(t['line'], quote=False)}</b>\n{html.escape(t['output'], quote=False)}".rstrip()
            for t in steps[number - 1]["typed"]
        )
        yours = "".join(
            f'<p class="yours">First, you save <code>{path}</code>:</p><pre class="typed">{content.rstrip()}</pre>'
            for path, content in step.get("write", {}).items()
        )
        prose += (
            f'<li data-step="{number}"><h2><a href="#step-{number}">{step["title"]}</a></h2>'
            f'<div class="body">{yours}<pre class="typed" tabindex="0" aria-label="What you type, and the answer">{typed}</pre>{text}</div></li>\n'
        )
    # The front page lights up one line list per command.
    shown = {"init": 0, "add": 1, "commit": 5, "switch": 9}
    lit = {word: steps[index]["lines"] for word, index in shown.items()}
    count = len(source.splitlines())
    fill = {
        "COUNT": str(count),
        "STEPS": prose,
        "LISTING": listing,
        "SMALL": "".join(f"<span>{html.escape(l, quote=False)}\n</span>" for l in source.splitlines()),
    }
    data = {"steps": steps, "names": names}

    def page(name):
        text = (ROOT / "tools" / name).read_text(encoding="utf-8")
        text = re.sub(r"\{\{(\w+)\}\}", lambda m: fill[m[1]], text)
        return text

    def module(name, value):
        return f"// Made by tools/build.py.\nexport const {name} = {json.dumps(value, ensure_ascii=False, indent=1)};\n"

    return {
        SITE / "index.html": page("home.html"),
        SITE / "version-control" / "index.html": page("reader.html"),
        SITE / "version-control" / "session.js": module("SESSION", data),
        SITE / "assets" / "lit.js": module("LIT", lit),
    }


def main():
    stale = []
    for path, text in build().items():
        if "--check" in sys.argv:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(path.relative_to(ROOT).as_posix())
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode())
    if stale:
        sys.exit("Out of date, run python tools/build.py: " + ", ".join(stale))


if __name__ == "__main__":
    main()
