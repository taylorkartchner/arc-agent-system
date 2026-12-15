"""Tests for the pieces that keep agents safe and memory consistent. Standard library only.

    python3 -m unittest discover -s tests -v
"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VAULT = ROOT / "examples" / "vault"


def load(name, path):
    """Import a script that has no .py extension (the VM's commands)."""
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class DoneListSummary(unittest.TestCase):
    """The final text's "N of M pass" is computed from the file, never taken from the agent."""

    @classmethod
    def setUpClass(cls):
        cls.s = staticmethod(load("donelist_summary", ROOT / "arc-cloud/vm/bin/donelist-summary").summarize)

    def items(self, *items):
        return json.dumps({"goal": "g", "items": list(items)})

    def test_all_passing_with_evidence(self):
        text = self.items({"requirement": "a", "passes": True, "evidence": "ran it, 0 errors"},
                          {"requirement": "b", "passes": True, "evidence": "file exists, 12 KB"})
        self.assertEqual(self.s(text), "Done-list: 2 of 2 pass.")

    def test_passing_without_evidence_counts_as_failing(self):
        out = self.s(self.items({"requirement": "a", "passes": True, "evidence": "  "},
                                {"requirement": "b", "passes": False}))
        self.assertTrue(out.startswith("Done-list: 0 of 2 pass."))
        self.assertIn("1. a (marked passing but no evidence)", out)
        self.assertIn("2. b", out)

    def test_malformed_file_never_passes(self):
        for bad in ("not json", "{}", '{"items": []}', '{"items": ["x"]}', '{"items": {"a": 1}}'):
            self.assertIn("unreadable", self.s(bad), bad)

    def test_missing_file(self):
        self.assertEqual(self.s(None, expected=True), "Done-list: none written.")
        self.assertEqual(self.s(None, expected=False), "")

    def test_long_lists_are_capped(self):
        out = self.s(self.items(*({"requirement": f"r{i}", "passes": False} for i in range(12))))
        self.assertIn("- and 4 more", out)


class PrePushGuard(unittest.TestCase):
    """config/git/pre-push rejects any non-fast-forward push, whatever flags were used."""

    def git(self, *args, cwd, check=True):
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        hooks = ROOT / "arc-code/config/git"
        return subprocess.run(["git", "-c", f"core.hooksPath={hooks}", "-c", "init.defaultBranch=main", *args],
                              cwd=cwd, env=env, capture_output=True, text=True, check=check)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.git("init", "-q", "--bare", "remote.git", cwd=self.tmp)
        self.git("clone", "-q", "remote.git", "work", cwd=self.tmp)
        self.work = self.tmp / "work"
        (self.work / "f").write_text("1")
        self.git("add", "f", cwd=self.work)
        self.git("commit", "-qm", "one", cwd=self.work)
        self.git("push", "-q", "origin", "HEAD:main", cwd=self.work)

    def test_fast_forward_is_allowed(self):
        (self.work / "f").write_text("2")
        self.git("commit", "-qam", "two", cwd=self.work)
        self.assertEqual(self.git("push", "-q", "origin", "HEAD:main", cwd=self.work).returncode, 0)

    def test_force_push_is_blocked(self):
        (self.work / "f").write_text("rewritten")
        self.git("commit", "-q", "--amend", "-am", "rewritten", cwd=self.work)
        r = self.git("push", "--force", "origin", "HEAD:main", cwd=self.work, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("BLOCKED by global pre-push hook", r.stderr)


class OneDriveHelper(unittest.TestCase):
    """vm/helpers/onedrive refuses unsafe paths and off-limits folders before rclone ever runs."""

    def run_helper(self, *args):
        return subprocess.run([sys.executable, "-I", str(ROOT / "arc-cloud/vm/helpers/onedrive"), *args],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def test_refuses_traversal_and_odd_paths(self):
        for path in ("../etc/passwd", "Projects/../Finance", "Projects//x", "./x", "a:b", "-rf", "x\ny"):
            r = self.run_helper("cat", path)
            self.assertNotEqual(r.returncode, 0, path)
            self.assertIn("not an allowed path", r.stderr, path)

    def test_refuses_off_limits_folders(self):
        for path in ("Finance/taxes.pdf", "finance", "Personal Vault/id.png"):
            r = self.run_helper("cat", path)
            self.assertIn("off limits", r.stderr, path)

    def test_unknown_verbs_print_usage(self):
        r = self.run_helper("rm", "Projects/x")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("onedrive ls [PATH]", r.stderr)


class RepoHelper(unittest.TestCase):
    """vm/helpers/repo only pushes well-formed branch names, and only as fast-forwards."""

    def test_refuses_bad_branch_names(self):
        for branch in ("../main", "-d", "main.lock", "a..b", "feature branch", "refs/heads/x;rm"):
            r = subprocess.run([sys.executable, "-I", str(ROOT / "arc-cloud/vm/helpers/repo"), "push", "ARC", branch],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertNotEqual(r.returncode, 0, branch)
            self.assertIn("bad branch name", r.stderr, branch)


class TelegramPlanner(unittest.TestCase):
    """The planner's JSON is model output: tasks.checked() refuses scopes a task may not have."""

    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("TELEGRAM_BOT_TOKEN", "0:test")
        os.environ.setdefault("TELEGRAM_CHAT_ID", "0")
        cls.t = load("tasks", ROOT / "arc-cloud/vm/telegram/tasks.py")

    def test_onedrive_targets(self):
        for ok in ("Projects/Some-Project", "Career/Resume"):
            self.assertTrue(self.t.od_ok(ok), ok)
        for bad in ("Finance/Taxes", "Projects/../Finance", "/Projects", "Projects/a:b", "Projects/$(id)", "Other"):
            self.assertFalse(self.t.od_ok(bad), bad)

    def test_checked_clamps_and_filters(self):
        p = self.t.checked({"mode": "task", "target": "Projects/X", "hours": 999, "skills": ["slay", "../../etc", "a b"]})
        self.assertEqual(p["hours"], 24)
        self.assertEqual(p["skills"], ["slay"])
        self.assertEqual(self.t.checked({"mode": "task", "target": "Projects/X", "hours": 0})["hours"], 8)

    def test_checked_refuses_bad_targets(self):
        with self.assertRaises(ValueError):
            self.t.checked({"mode": "task", "target": "Finance/Statements"})

    def test_answers_pass_through(self):
        self.assertEqual(self.t.checked({"mode": "answer", "title": "x"}), {"mode": "answer", "title": "x"})


class MemoryHook(unittest.TestCase):
    """The session-start hook puts context.md and the project's last open items in front of the agent."""

    def test_loads_context_and_open_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "vault"
            shutil.copytree(VAULT, vault)
            r = subprocess.run([sys.executable, str(ROOT / "arc-code/hooks/inject_memory_precis.py")],
                               input=json.dumps({"cwd": "/home/me/coding-projects/example-project"}),
                               env={**os.environ, "ARCMEMORY_VAULT": str(vault)}, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        context = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("An index, not the knowledge", context)                       # context.md
        self.assertIn("Decide whether the weekly summary", context)                 # the session note's Open Items
        self.assertIn("projects/example-project/{PROJECT,DECISIONS,ERRORS}.md", context)

    def test_never_blocks_a_session(self):
        r = subprocess.run([sys.executable, str(ROOT / "arc-code/hooks/inject_memory_precis.py")], input="not json",
                           env={**os.environ, "ARCMEMORY_VAULT": "/nonexistent"}, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)


class VaultCheck(unittest.TestCase):
    """vault_check.py passes the example vault and catches what breaks it."""

    def check(self, vault, *flags):
        return subprocess.run([sys.executable, str(ROOT / "arc-code/tools/vault_check.py"), "--vault", str(vault), "--quiet", *flags],
                              capture_output=True, text=True)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT, self.vault)

    def test_example_vault_is_clean(self):
        r = self.check(self.vault)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "vault: clean"))

    def test_catches_broken_links_bad_frontmatter_and_drift(self):
        lesson = self.vault / "brain/lessons/wsl-cannot-see-windows-localhost.md"
        lesson.write_text(lesson.read_text().replace("type: lesson", "type: lesson-ish")
                          + "\nSee [nowhere](../nope.md) and [[wikilink]].\n")
        (self.vault / "brain/INDEX.md").write_text("# stale\n")
        r = self.check(self.vault)
        self.assertEqual(r.returncode, 1)
        r = subprocess.run([sys.executable, str(ROOT / "arc-code/tools/vault_check.py"), "--vault", str(self.vault)],
                           capture_output=True, text=True)
        for expected in ("broken link ../nope.md", "wikilink [[wikilink]]", "type 'lesson-ish' does not fit lessons/",
                         "brain/INDEX.md: generated content out of date"):
            self.assertIn(expected, r.stdout)

    def test_fix_regenerates_generated_pages(self):
        (self.vault / "brain/INDEX.md").write_text("# stale\n")
        self.assertEqual(self.check(self.vault, "--fix").stdout.strip(), "vault: clean")
        self.assertIn("Lead with the answer", (self.vault / "brain/INDEX.md").read_text())

    def test_context_word_cap(self):
        (self.vault / "context.md").write_text("word " * 501)
        self.assertIn("1 problem", self.check(self.vault).stdout)


if __name__ == "__main__":
    unittest.main()
