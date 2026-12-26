"""keep: a version control program small enough to read.

It saves the history of a folder in the same format Git uses, so Git can open
what keep writes. Read it from top to bottom. Every part uses only the parts
above it.

    1. Objects      where everything is stored
    2. The index    the list of what goes into the next commit
    3. Trees        folders
    4. Commits      a tree, plus who, when and why
    5. Branches     names for commits
    6. Files        the folder you're working in
    7. Commands     what you type
"""

import hashlib
import inspect
import os
import re
import struct
import sys
import time
import unicodedata
import zlib
from pathlib import Path

REPO = Path(".git")
FILE, PROGRAM, FOLDER = 0o100644, 0o100755, 0o40000


def stop(reason):
    sys.exit(f"keep: {reason}")


# 1. Objects ------------------------------------------------------------------
#
# Everything is an object: files, folders and commits. An object's name is the
# SHA-1 hash of its content. The same content always gets the same name, so it
# is only stored once, and changing one byte gives a different name.


def name_object(kind, content):
    data = f"{kind} {len(content)}\0".encode() + content
    return hashlib.sha1(data).hexdigest(), data


def object_path(name):
    if not re.fullmatch("[0-9a-f]{40}", name):
        stop(f"{name!r} is not an object name")
    return REPO / "objects" / name[:2] / name[2:]


def write_object(kind, content):
    name, data = name_object(kind, content)
    path = object_path(name)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write it under another name first. If the power fails halfway, no
        # broken object is left with a name that says it's fine.
        unfinished = path.with_suffix(".new")
        unfinished.write_bytes(zlib.compress(data))
        os.replace(unfinished, path)
    return name


def read_object(name, expected=None):
    path = object_path(name)
    if not path.exists():
        stop(f"object {name} is missing")
    # The name is also a checksum. If a byte went bad, we find out here.
    try:
        data = zlib.decompress(path.read_bytes())
    except zlib.error:
        data = b""
    if hashlib.sha1(data).hexdigest() != name:
        stop(f"object {name} is damaged")
    header, _, content = data.partition(b"\0")
    kind = header.split()[0].decode()
    if expected and kind != expected:
        stop(f"object {name} is a {kind}, not a {expected}")
    return kind, content


# 2. The index ----------------------------------------------------------------
#
# The index lists every file that goes into the next commit. "add" changes this
# list and "commit" saves it. Here it's a dictionary: path -> (mode, object).
# On disk it's one binary file: a header, the entries, then a checksum.


def read_index():
    path = REPO / "index"
    if not path.exists():
        return {}
    data = path.read_bytes()
    if hashlib.sha1(data[:-20]).digest() != data[-20:]:
        stop("the index is damaged")
    signature, version, count = struct.unpack(">4sLL", data[:12])
    if signature != b"DIRC" or version != 2:
        stop("this index is in a format keep can't read")
    index, start = {}, 12
    for _ in range(count):
        mode = struct.unpack(">L", data[start + 24 : start + 28])[0]
        name = data[start + 40 : start + 60].hex()
        flags = struct.unpack(">H", data[start + 60 : start + 62])[0]
        if flags & 0x3000:
            stop("finish the merge with Git first")
        end = data.index(b"\0", start + 62)
        index[os.fsdecode(data[start + 62 : end])] = (mode, name)
        # Zeros fill each entry up to a multiple of 8 bytes.
        start += (end - start + 8) // 8 * 8
    # Git may add extra sections. A small first letter means "don't go on
    # unless you understand this one", and we don't.
    while start < len(data) - 20:
        section, size = struct.unpack(">4sL", data[start : start + 8])
        if section[:1].islower():
            stop("this index is in a format keep can't read")
        start += 8 + size
    return index


def write_index(index):
    data = struct.pack(">4sLL", b"DIRC", 2, len(index))
    for path in sorted(index, key=os.fsencode):
        mode, name = index[path]
        raw = os.fsencode(path)
        # Git also notes each file's size and times, to spot changes quickly.
        # We leave those at zero, which makes Git compare the content instead.
        entry = struct.pack(">6L", *[0] * 6) + struct.pack(">4L", mode, 0, 0, 0)
        entry += bytes.fromhex(name) + struct.pack(">H", min(len(raw), 0xFFF))
        entry += raw
        data += entry + b"\0" * (8 - len(entry) % 8)
    data += hashlib.sha1(data).digest()
    # Creating the lock fails if it exists, so two programs can't both write.
    lock = REPO / "index.lock"
    try:
        with open(lock, "xb") as file:
            file.write(data)
    except FileExistsError:
        stop(f"another program is using this repository ({lock} exists)")
    os.replace(lock, REPO / "index")


# 3. Trees --------------------------------------------------------------------
#
# A tree is one folder: a list of names, each pointing to a file's object or to
# another tree. A tree's name depends on everything inside it, so two folders
# with the same name are the same all the way down.


def write_tree(index, folder=""):
    entries = {}
    for path, entry in index.items():
        if path.startswith(folder):
            first, slash, _ = path[len(folder) :].partition("/")
            if not slash:
                entries[first] = entry
            elif first + slash not in entries:
                subtree = write_tree(index, folder + first + slash)
                entries[first + slash] = (FOLDER, subtree)
    content = b""
    # Folders sort as if their names ended in a slash. Git insists on it.
    for name in sorted(entries, key=os.fsencode):
        mode, target = entries[name]
        content += b"%o %s\0" % (mode, os.fsencode(name.rstrip("/")))
        content += bytes.fromhex(target)
    return write_object("tree", content)


def read_tree(name, folder=""):
    _, content = read_object(name, "tree")
    files = {}
    while content:
        entry, _, content = content.partition(b"\0")
        mode, _, raw = entry.partition(b" ")
        mode, part = int(mode, 8), os.fsdecode(raw)
        target, content = content[:20].hex(), content[20:]
        if not is_safe(part):
            stop(f"refusing to use a file called {part!r}")
        if mode == FOLDER:
            files.update(read_tree(target, folder + part + "/"))
        elif mode in (FILE, PROGRAM):
            files[folder + part] = (mode, target)
        else:
            stop(f"{folder + part} is a link or a submodule")
    return files


def is_safe(part):
    # Someone else may have made this tree. A name like ".." or ".git" could
    # write outside the folder, or change the repository itself.
    seen = "".join(c for c in part if c.isprintable()).rstrip(" .").lower()
    return seen not in ("", ".git", "git~1") and not set(part) & set("/\\:")


# 4. Commits ------------------------------------------------------------------
#
# A commit is a few lines of text: the tree it saved, the commit before it, who
# made it and when, and a message. History is just commits naming their parents.


def write_commit(tree, parent, message):
    name = os.environ.get("GIT_AUTHOR_NAME") or "Someone"
    email = os.environ.get("GIT_AUTHOR_EMAIL") or "someone@example.com"
    who = re.sub("[<>\n]", "", name) + " <" + re.sub("[<>\n]", "", email) + ">"
    now = int(time.time())
    when = f"{now} {time.strftime('%z', time.localtime(now))}"
    lines = [f"tree {tree}"]
    if parent:
        lines.append(f"parent {parent}")
    lines += [f"author {who} {when}", f"committer {who} {when}", "", message]
    return write_object("commit", ("\n".join(lines) + "\n").encode())


def read_commit(name):
    _, content = read_object(name, "commit")
    header, _, message = content.decode(errors="replace").partition("\n\n")
    commit = {"message": message.strip()}
    for line in header.split("\n"):
        key, _, value = line.partition(" ")
        # A merge has several parents. We follow the first.
        commit.setdefault(key, value)
    return commit


# 5. Branches -----------------------------------------------------------------
#
# A branch is a file holding the name of one commit. That's all it is. HEAD is a
# file that says which branch you're on.


def branch_path(branch):
    parts = branch.split("/")
    if not all(re.fullmatch(r"(?a:\w[\w.-]*)", part) for part in parts):
        stop(f"{branch!r} won't work as a branch name")
    if ".." in branch or any(part.endswith((".", ".lock")) for part in parts):
        stop(f"{branch!r} won't work as a branch name")
    return REPO / "refs" / "heads" / branch


def read_head():
    """Return the current branch, or None, and the current commit, or None."""
    head = (REPO / "HEAD").read_text().strip()
    if not head.startswith("ref: refs/heads/"):
        return None, head
    branch = head.removeprefix("ref: refs/heads/")
    path = branch_path(branch)
    return branch, path.read_text().strip() if path.exists() else None


def move_branch(branch, commit):
    path = branch_path(branch) if branch else REPO / "HEAD"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(f"{commit}\n".encode())


# 6. Files --------------------------------------------------------------------
#
# There are three versions of your folder: the last commit, the index, and the
# files on disk. "status" is the difference between them.


def files_in_commit(commit):
    return read_tree(read_commit(commit)["tree"]) if commit else {}


def files_on_disk():
    found = set()
    for folder, folders, files in os.walk("."):
        links = [f for f in folders if os.path.islink(os.path.join(folder, f))]
        folders[:] = [f for f in folders if f != ".git" and f not in links]
        for file in files + links:
            found.add(Path(folder, file).as_posix())
    return found


def describe(path, before=None):
    """Return what the index would say about a file as it is now."""
    if os.path.islink(path):
        stop(f"{path} is a link, which keep doesn't support")
    if os.name == "nt":
        # Windows doesn't mark programs, so keep whatever was there before.
        mode = before[0] if before else FILE
    else:
        mode = PROGRAM if os.stat(path).st_mode & 0o100 else FILE
    return mode, name_object("blob", Path(path).read_bytes())[0]


def fold(path):
    # Some disks treat "A" and "a", or two ways of typing "é", as the same file.
    # We assume every disk does. That's the safe mistake to make.
    return unicodedata.normalize("NFC", path).casefold() + "/"


def compare(old, new):
    changes = []
    for path in sorted({*old, *new}):
        if path not in old:
            changes.append(f"new      {path}")
        elif path not in new:
            changes.append(f"deleted  {path}")
        elif old[path] != new[path]:
            changes.append(f"changed  {path}")
    return changes


def find_changes():
    """Return what's in the index, what isn't yet, and what keep never saw."""
    index, disk = read_index(), files_on_disk()
    now = {path: describe(path, index[path]) for path in index if path in disk}
    committed = files_in_commit(read_head()[1])
    return compare(committed, index), compare(index, now), disk - index.keys()


# 7. Commands -----------------------------------------------------------------


def init():
    """Start keeping history in this folder"""
    if REPO.exists():
        stop("this folder already has a repository")
    (REPO / "objects").mkdir(parents=True)
    (REPO / "refs" / "heads").mkdir(parents=True)
    (REPO / "HEAD").write_bytes(b"ref: refs/heads/main\n")
    settings = "[core]\n\trepositoryformatversion = 0\n\tbare = false\n"
    if os.name == "nt":
        settings += "\tfilemode = false\n"
    (REPO / "config").write_bytes(settings.encode())
    print("Started an empty repository")


def add(*paths):
    """Put files, or whole folders, in the next commit"""
    index, disk = read_index(), files_on_disk()
    for wanted in paths or stop("say which files to add, or . for all"):
        wanted = Path(wanted).as_posix()
        matches = {
            path
            for path in {*index, *disk}
            if wanted in (".", path) or path.startswith(wanted + "/")
        }
        if not matches:
            stop(f"there is no file called {wanted}")
        for path in matches:
            if path not in disk:
                del index[path]
                continue
            mode, _ = describe(path, index.get(path))
            index[path] = mode, write_object("blob", Path(path).read_bytes())
            # If a file became a folder, the file is gone.
            for parent in Path(path).parents:
                index.pop(parent.as_posix(), None)
    write_index(index)


def status():
    """Show what has changed since the last commit"""
    ready, waiting, unknown = find_changes()
    print(f"On branch {read_head()[0] or '(none)'}")
    for title, changes in (
        ("In the next commit", ready),
        ("Changed, but not added", waiting),
        ("Not added yet", sorted(unknown)),
    ):
        if changes:
            print(f"\n{title}:")
            print("\n".join(f"  {change}" for change in changes))
    if not (ready or waiting or unknown):
        print("Nothing has changed")


def commit(option=None, message=None):
    """Save the index as a commit: commit -m "why you did it" """
    if option != "-m" or not (message or "").strip():
        stop('say why, like this: commit -m "Fix the title"')
    if (REPO / "MERGE_HEAD").exists():
        stop("finish the merge with Git first")
    index = read_index()
    branch, parent = read_head()
    if not compare(files_in_commit(parent), index):
        stop("there is nothing new to commit")
    name = write_commit(write_tree(index), parent, message.strip())
    move_branch(branch, name)
    print(f"[{branch or 'no branch'} {name[:7]}] {message.strip()}")


def log():
    """List the commits that led here, newest first"""
    name = read_head()[1] or stop("there are no commits yet")
    while name:
        commit = read_commit(name)
        author, seconds, _ = commit["author"].rsplit(" ", 2)
        day = time.strftime("%Y-%m-%d", time.localtime(int(seconds)))
        title = commit["message"].partition("\n")[0]
        print(f"{name[:7]}  {day}  {author.partition(' <')[0]}  {title}")
        name = commit.get("parent")


def branch(name=None):
    """List the branches, or start one here: branch idea"""
    current, commit = read_head()
    if name:
        path = branch_path(name)
        # Branches are files, so "a" and "a/b" can't both exist.
        if path.exists() or any(parent.is_file() for parent in path.parents):
            stop(f"another branch is in the way of {name}")
        move_branch(name, commit or stop("make a commit first"))
        return
    folder = REPO / "refs" / "heads"
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        found = path.relative_to(folder).as_posix()
        print("*" if found == current else " ", found)


def switch(name=None):
    """Make this folder match another branch: switch idea"""
    path = branch_path(name or stop("say which branch"))
    if not path.is_file():
        stop(f"there is no branch called {name}")
    ready, waiting, unknown = find_changes()
    if ready or waiting:
        stop("commit your changes first, or they would be lost")
    index = read_index()
    wanted = files_in_commit(path.read_text().strip())
    for new in wanted.keys() - index.keys():
        for old in unknown:
            a, b = fold(new), fold(old)
            if a.startswith(b) or b.startswith(a):
                stop(f"{old} isn't in any commit and would be overwritten")
    # Read everything before touching a file, so a bad object can't leave the
    # folder half changed.
    updates = {
        file: read_object(entry[1], "blob")[1]
        for file, entry in wanted.items()
        if index.get(file) != entry
    }
    for file in index.keys() - wanted.keys():
        os.remove(file)
        for folder in Path(file).parents:
            if folder == Path(".") or any(folder.iterdir()):
                break
            folder.rmdir()
    for file, content in updates.items():
        Path(file).parent.mkdir(parents=True, exist_ok=True)
        Path(file).write_bytes(content)
        if os.name != "nt":
            os.chmod(file, wanted[file][0] & 0o777)
    write_index(wanted)
    (REPO / "HEAD").write_bytes(f"ref: refs/heads/{name}\n".encode())
    print(f"Switched to {name}")


def show(start=None):
    """Print any object, by the first few letters of its name: show 3f2a"""
    if not re.fullmatch("[0-9a-f]{4,40}", start or ""):
        stop("give at least the first 4 letters of an object's name")
    found = [p.name for p in (REPO / "objects" / start[:2]).glob("?" * 38)]
    names = [start[:2] + p for p in found if (start[:2] + p).startswith(start)]
    if len(names) != 1:
        stop(f"{len(names)} objects start with {start}")
    kind, content = read_object(names[0])
    print(f"{kind} {names[0]}\n")
    while kind == "tree" and content:
        entry, _, rest = content.partition(b"\0")
        print(os.fsdecode(entry), rest[:20].hex())
        content = rest[20:]
    print(content.decode(errors="replace"), end="")


COMMANDS = (init, add, status, commit, log, branch, switch, show)


def check_repository():
    """Stop if keep would misread this repository."""
    if not REPO.is_dir():
        stop("there is no repository in this folder. Start one with: init")
    config = (REPO / "config").read_text(errors="replace")
    if not re.search(r"repositoryformatversion\s*=\s*0\s", config):
        stop("this repository is in a format keep can't read")
    # To save space, Git sometimes packs many objects into one file. Reading
    # those is the biggest thing we left out.
    packs = (REPO / "objects" / "pack").glob("*.pack")
    if (REPO / "packed-refs").exists() or any(packs):
        stop("Git has packed this repository, and keep can't read packs")


def main(arguments):
    commands = {command.__name__: command for command in COMMANDS}
    if not arguments or arguments[0] not in commands:
        for name, command in commands.items():
            print(f"{name:8}{command.__doc__.strip()}")
        sys.exit(1 if arguments else 0)
    command = commands[arguments[0]]
    if command is not init:
        check_repository()
    try:
        inspect.signature(command).bind(*arguments[1:])
    except TypeError:
        stop(f"too many words after {command.__name__}")
    try:
        command(*arguments[1:])
    except OSError as error:
        stop(error)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
