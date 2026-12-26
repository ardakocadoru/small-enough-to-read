"""Checks keep against the real Git, in both directions."""

import hashlib
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

KEEP = Path(__file__).resolve().parent.parent / "version-control" / "keep.py"
ENV = {
    **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    "GIT_AUTHOR_NAME": "Ada",
    "GIT_AUTHOR_EMAIL": "ada@example.com",
    "GIT_COMMITTER_NAME": "Ada",
    "GIT_COMMITTER_EMAIL": "ada@example.com",
    # Ignore the settings of whoever runs the tests.
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "PYTHONUTF8": "1",
}


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="keep-"))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def run_in(self, *command, fails=False):
        done = subprocess.run(
            command, cwd=self.folder, env=ENV, capture_output=True, encoding="utf-8"
        )
        self.assertEqual(done.returncode != 0, fails, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return done.stderr if fails else done.stdout

    def keep(self, *words, fails=False):
        return self.run_in(sys.executable, str(KEEP), *words, fails=fails)

    def git(self, *words):
        return self.run_in("git", *words)

    def write(self, path, content="x\n"):
        path = self.folder / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode())

    def save(self, message):
        self.keep("add", ".")
        self.keep("commit", "-m", message)

    def files(self):
        return {
            p.relative_to(self.folder).as_posix(): p.read_bytes()
            for p in self.folder.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(self.folder).parts
        }


class GitReadsKeep(Case):
    def setUp(self):
        super().setUp()
        self.keep("init")

    def test_git_finds_nothing_wrong(self):
        self.write("hello.txt")
        self.write("docs/deep/er/notes.txt", "notes\n")
        self.write("empty.txt", "")
        self.write("çay ☕.txt")
        self.save("First\n\nWith a longer explanation.")
        self.write("hello.txt", "changed\n")
        self.save("Second")
        self.assertEqual(self.git("fsck", "--strict", "--full"), "")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("log", "--format=%s|%an|%ae"),
                         "Second|Ada|ada@example.com\nFirst|Ada|ada@example.com\n")
        self.assertEqual(self.git("show", "HEAD~1:hello.txt"), "x\n")

    def test_trees_match_git_byte_for_byte(self):
        # Names chosen to catch the odd rule that folders sort with a slash.
        for name in ("a", "a.txt", "a-b/x", "a0", "ab/c/d", "Z", "y/y", "é"):
            self.write(name, name)
        self.write("b/x")
        self.write("b.c")
        self.write("b-c")
        self.save("All")
        ours = self.git("rev-parse", "HEAD^{tree}")
        self.git("read-tree", "--empty")
        self.git("add", ".")
        self.assertEqual(self.git("write-tree"), ours)

    def test_index_entries_of_every_length(self):
        for length in range(1, 40):
            self.write("n" * length)
        self.save("Lengths")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(len(self.git("ls-files").split()), 39)

    def test_git_can_carry_on(self):
        self.write("a.txt")
        self.save("Ours")
        self.write("b.txt")
        self.git("add", ".")
        self.git("commit", "-qm", "Theirs")
        self.assertIn("Theirs", self.keep("log"))
        self.assertIn("Nothing has changed", self.keep("status"))


class KeepReadsGit(Case):
    def test_history_branches_and_files(self):
        self.git("init", "-qb", "main")
        self.write("a/b.txt", "one\n")
        self.git("add", ".")
        self.git("commit", "-qm", "One")
        self.git("switch", "-qc", "feature/x")
        self.write("a/b.txt", "two\n")
        self.write("a/c/d.txt", "new\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Two")
        self.assertEqual(self.keep("branch"), "* feature/x\n  main\n")
        self.keep("switch", "main")
        self.assertEqual(self.files(), {"a/b.txt": b"one\n"})
        self.assertFalse((self.folder / "a/c").exists())
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.keep("switch", "feature/x")
        self.assertEqual(self.files(), {"a/b.txt": b"two\n", "a/c/d.txt": b"new\n"})

    def test_refuses_what_it_cannot_read(self):
        self.git("init", "-qb", "main")
        self.write("a.txt")
        self.git("add", ".")
        self.git("commit", "-qm", "One")
        self.git("gc", "-q")
        before = (self.folder / ".git/HEAD").read_bytes()
        self.write("b.txt")
        for words in (["add", "."], ["commit", "-m", "x"], ["log"], ["switch", "main"]):
            self.assertIn("packed", self.keep(*words, fails=True))
        self.assertEqual((self.folder / ".git/HEAD").read_bytes(), before)


class RandomHistory(Case):
    def test_keep_and_git_agree(self):
        """Make random changes, and compare with Git after each commit."""
        dice = random.Random(7)
        names = ["a", "b.txt", "c/d", "c/e", "c/f/g", "c.x", "h/i", "h-/j"]
        self.keep("init")
        saved = {}
        for step in range(12):
            for name in dice.sample(names, 3):
                path = self.folder / name
                if path.exists() and dice.random() < 0.4:
                    path.unlink()
                else:
                    self.write(name, str(dice.random()))
            self.save(f"Step {step}")
            self.keep("branch", f"step{step}")
            self.assertEqual(self.git("status", "--porcelain"), "")
            saved[f"step{step}"] = self.files()
        self.assertEqual(self.git("fsck", "--strict", "--full"), "")
        for name in dice.sample(sorted(saved), 6):
            self.keep("switch", name)
            self.assertEqual(self.files(), saved[name])
            self.assertEqual(self.git("status", "--porcelain"), "")


class NothingIsLost(Case):
    def setUp(self):
        super().setUp()
        self.keep("init")
        self.write("a.txt", "one\n")
        self.save("One")
        self.keep("branch", "old")
        self.write("a.txt", "two\n")
        self.write("new.txt", "saved\n")
        self.save("Two")

    def test_switch_keeps_unsaved_changes(self):
        self.write("a.txt", "precious\n")
        self.assertIn("commit your changes", self.keep("switch", "old", fails=True))
        self.keep("add", ".")
        self.keep("switch", "old", fails=True)
        self.assertEqual(self.files()["a.txt"], b"precious\n")

    def test_switch_keeps_unknown_files(self):
        self.keep("switch", "old")
        for path in ("new.txt", "NEW.txt", "new.txt/inside"):
            with self.subTest(path):
                self.write(path, "precious\n")
                before = self.files()
                self.assertIn("overwritten", self.keep("switch", "main", fails=True))
                self.assertEqual(self.files(), before)
                top = self.folder / path.split("/")[0]
                shutil.rmtree(top) if top.is_dir() else top.unlink()

    def test_switch_with_a_missing_object_changes_nothing(self):
        name = self.git("rev-parse", "old:a.txt").strip()
        self.remove_object(name)
        before = self.files()
        self.assertIn("missing", self.keep("switch", "old", fails=True))
        self.assertEqual(self.files(), before)

    def test_damage_is_noticed(self):
        name = self.git("rev-parse", "HEAD:a.txt").strip()
        path = self.remove_object(name)
        path.write_bytes(zlib.compress(b"blob 4\0tw0\n"))
        self.assertIn("damaged", self.keep("show", name, fails=True))

    def test_scrambled_object_is_noticed(self):
        name = self.git("rev-parse", "HEAD:a.txt").strip()
        self.remove_object(name).write_bytes(b"not even compressed")
        self.assertIn("damaged", self.keep("show", name, fails=True))

    def test_index_with_parts_we_cannot_read(self):
        self.git("update-index", "--split-index")
        for words in (["status"], ["add", "."], ["switch", "old"]):
            self.assertIn("can't read", self.keep(*words, fails=True))

    def test_other_spellings_of_the_same_name(self):
        self.write("caf\u00e9.txt", "saved\n")
        self.save("Accent")
        self.keep("switch", "old")
        self.write("cafe\u0301.txt", "precious\n")
        self.assertIn("overwritten", self.keep("switch", "main", fails=True))
        self.assertIn(b"precious\n", self.files().values())

    def test_respects_another_programs_lock(self):
        (self.folder / ".git/index.lock").write_bytes(b"")
        self.write("a.txt", "three\n")
        self.assertIn("another program", self.keep("add", ".", fails=True))

    def test_unfinished_merge_is_left_to_git(self):
        (self.folder / ".git/MERGE_HEAD").write_text("0" * 40)
        self.write("a.txt", "three\n")
        self.keep("add", ".")
        self.assertIn("merge", self.keep("commit", "-m", "x", fails=True))

    def remove_object(self, name):
        path = self.folder / ".git/objects" / name[:2] / name[2:]
        path.chmod(0o644)
        path.unlink()
        return path


class HostileRepositories(Case):
    def plant(self, kind, content):
        data = f"{kind} {len(content)}\0".encode() + content
        name = hashlib.sha1(data).hexdigest()
        path = self.folder / ".git/objects" / name[:2] / name[2:]
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(zlib.compress(data))
        return name

    def test_names_that_would_escape(self):
        self.keep("init")
        self.write("a.txt")
        self.save("One")
        names = ["..", ".", ".git", ".GIT", ".git ", ".git.", "git~1", ".g\u200cit",
                 "a/b", "a\\b", "C:x", "../x"]
        for name in names:
            with self.subTest(name):
                blob = self.plant("blob", b"bad")
                tree = self.plant("tree", b"100644 " + name.encode() + b"\0" + bytes.fromhex(blob))
                commit = self.plant("commit", f"tree {tree}\nauthor A <a> 0 +0000\n\nx\n".encode())
                (self.folder / ".git/refs/heads/bad").write_text(commit + "\n")
                before = self.files()
                self.assertIn("refusing", self.keep("switch", "bad", fails=True))
                self.assertEqual(self.files(), before)

    def test_links_are_refused(self):
        self.keep("init")
        self.write("a.txt")
        self.save("One")
        blob = self.plant("blob", b"/etc")
        tree = self.plant("tree", b"120000 link\0" + bytes.fromhex(blob))
        commit = self.plant("commit", f"tree {tree}\nauthor A <a> 0 +0000\n\nx\n".encode())
        (self.folder / ".git/refs/heads/bad").write_text(commit + "\n")
        self.assertIn("link", self.keep("switch", "bad", fails=True))

    def test_branch_names_stay_inside(self):
        self.keep("init")
        self.write("a.txt")
        self.save("One")
        for name in ("../../HEAD", "/etc/x", "a..b", "-x", "a.lock", "a b", "", "a//b", "C:x"):
            with self.subTest(name):
                self.keep("switch", name, fails=True)
                if name:
                    self.keep("branch", name, fails=True)


class Documents(unittest.TestCase):
    def test_readme_gives_the_right_length(self):
        count = len(KEEP.read_text(encoding="utf-8").splitlines())
        readme = (KEEP.parent.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"{count} lines of Python", readme)

    def test_lines_fit_on_the_paper(self):
        for number, line in enumerate(KEEP.read_text(encoding="utf-8").splitlines(), 1):
            self.assertLessEqual(len(line), 80, number)


class Words(Case):
    def test_mistakes_get_an_answer(self):
        self.assertIn("init", self.keep("status", fails=True))
        self.keep("init")
        self.assertIn("already", self.keep("init", fails=True))
        self.assertIn("no commits", self.keep("log", fails=True))
        self.assertIn("first", self.keep("branch", "x", fails=True))
        self.assertIn("nothing new", self.keep("commit", "-m", "x", fails=True))
        self.assertIn("no file", self.keep("add", "missing", fails=True))
        self.assertIn("no file", self.keep("add", "../x", fails=True))
        self.assertIn("which files", self.keep("add", fails=True))
        self.assertIn("say why", self.keep("commit", fails=True))
        self.assertIn("too many", self.keep("log", "x", fails=True))
        self.write("a.txt")
        self.save("One")
        self.keep("branch", "a")
        self.assertIn("in the way", self.keep("branch", "a/b", fails=True))
        self.keep("branch", "c/d")
        self.assertIn("in the way", self.keep("branch", "c", fails=True))
        self.assertIn("no branch", self.keep("switch", "c", fails=True))
        self.keep("nonsense", fails=True)
        self.assertIn("status", self.keep())

    def test_show(self):
        self.keep("init")
        self.write("a.txt", "hello\n")
        self.save("One")
        for ref, expected in (("HEAD", "tree "), ("HEAD^{tree}", "100644 a.txt "), ("HEAD:a.txt", "hello")):
            name = self.git("rev-parse", ref).strip()
            self.assertIn(expected, self.keep("show", name[:8]))
        self.keep("show", "ffff", fails=True)

    def test_file_becomes_folder_and_back(self):
        self.keep("init")
        self.write("a", "file\n")
        self.save("File")
        self.keep("branch", "file")
        (self.folder / "a").unlink()
        self.write("a/b", "inside\n")
        self.keep("add", "a/b")
        self.keep("commit", "-m", "Folder")
        self.assertEqual(self.git("fsck", "--strict"), "")
        self.keep("switch", "file")
        self.assertEqual(self.files(), {"a": b"file\n"})
        self.keep("switch", "main")
        self.assertEqual(self.files(), {"a/b": b"inside\n"})

    @unittest.skipIf(os.name == "nt", "Windows doesn't mark programs")
    def test_programs_and_links(self):
        self.keep("init")
        self.write("run.sh")
        (self.folder / "run.sh").chmod(0o755)
        self.save("Program")
        self.assertIn("100755", self.git("ls-files", "-s"))
        self.assertEqual(self.git("status", "--porcelain"), "")
        (self.folder / "link").symlink_to("run.sh")
        self.assertIn("is a link", self.keep("add", ".", fails=True))


if __name__ == "__main__":
    unittest.main()
