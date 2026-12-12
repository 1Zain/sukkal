import os
import subprocess
import tempfile
import unittest
from unittest import mock

import helpers  # noqa: F401  (sets sys.path)
from sukkal_cli import checks, config, context, diff, gh, main, post, state


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root,
                   check=True, capture_output=True)


def write(root, path, text):
    full = os.path.join(root, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w" if isinstance(text, str) else "wb") as f:
        f.write(text)


class RoleTests(unittest.TestCase):
    def test_author_when_you_wrote_the_pr_or_asked(self):
        with mock.patch.object(gh, "viewer", return_value="Dev"):
            self.assertEqual(context.pr_role({}, "dev"), "author")
            self.assertEqual(context.pr_role({}, "lead"), "reviewer")
            self.assertEqual(context.pr_role({"author": True}, "lead"), "author")
            self.assertEqual(context.pr_role({}, None), "reviewer")
            self.assertEqual(context.pr_role({"reviewer": True}, "dev"), "reviewer")
        self.assertEqual(context.pr_role({"local": True}, None), "author")
        with mock.patch.object(gh, "viewer", side_effect=gh.GhError("offline")):
            self.assertEqual(context.pr_role({}, "dev"), "reviewer")


class AuthorSettingsTests(unittest.TestCase):
    def test_defaults_and_bad_values(self):
        cfg = config.resolve()
        self.assertEqual(config.author_settings(cfg), {"polish": ["error-handling", "style", "docs"],
                                                       "max_polish": 5})
        self.assertEqual(config.author_settings({"author": {"polish": "style, docs", "max_polish": "x"}}),
                         {"polish": ["style", "docs"], "max_polish": 5})
        self.assertEqual(config.author_settings({"author": "nonsense"})["polish"], [])

    def test_author_flag(self):
        self.assertTrue(config.parse_flags(["42", "--author"])["author"])


class ReviewCommentTests(unittest.TestCase):
    def test_unresolved_threads_from_others(self):
        def thread(resolved, who, body, path="api/x.py", line=3):
            return {"isResolved": resolved, "isOutdated": False, "path": path, "line": line,
                    "comments": {"nodes": [{"body": body, "url": "u", "author": {"login": who}}]}}
        nodes = [thread(True, "lead", "fixed already"),
                 thread(False, "dev", "note to self"),
                 thread(False, "lead", "**🟠 Major** Missing check <!-- sukkal:fp=abc123 -->"),
                 thread(False, "lead", 'Use the key token="ghp_' + "a1B2" * 9 + '" here ' + "x" * 500),
                 thread(False, "dev", "**🔴 Critical** Posted with --reviewer <!-- sukkal:fp=def456 -->")]
        data = {"repository": {"pullRequest": {"reviewThreads": {"nodes": nodes}}}}
        with mock.patch.object(gh, "graphql", return_value=data):
            items = context.open_review_comments("o/r", 4, "dev")
        self.assertEqual(len(items), 3)  # the author's own Sukkal finding counts; their plain note doesn't
        self.assertTrue(items[2]["from_sukkal"])
        self.assertEqual(items[0]["text"], "**🟠 Major** Missing check")
        self.assertTrue(items[0]["from_sukkal"])
        self.assertFalse(items[1]["from_sukkal"])
        self.assertNotIn("a1B2a1B2", items[1]["text"])
        self.assertLessEqual(len(items[1]["text"]), 400)
        with mock.patch.object(gh, "graphql", side_effect=gh.GhError("no")):
            self.assertEqual(context.open_review_comments("o/r", 4, "dev"), [])


class PolishTests(unittest.TestCase):
    def test_extra_checks_only_for_the_author(self):
        available, cfg = checks.builtin(), config.resolve()
        reviewed = ["app/orders.py"]
        to_run, _ = checks.plan(available, cfg, {}, reviewed, has_rules=True)
        polish = context.polish_checks(available, cfg, {}, reviewed, to_run, [], True)
        names = [c["name"] for c in polish]
        self.assertIn("error-handling", names)
        self.assertTrue(all(c["polish"] for c in polish))
        self.assertFalse(set(names) & {c["name"] for c in to_run})
        self.assertEqual(context.polish_checks(available, cfg, {"only": ["bugs"]}, reviewed, to_run, [], True), [])
        self.assertNotIn("style", [c["name"] for c in context.polish_checks(
            available, cfg, {"skip": ["style"]}, reviewed, to_run, [], True)])


class LocalChangesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        git(self.root, "init", "-q", "-b", "main")
        write(self.root, "app/orders.py", "def total(items):\n    return sum(items)\n")
        write(self.root, ".gitignore", "secrets.env\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "base")
        git(self.root, "checkout", "-q", "-b", "feature")
        write(self.root, "app/orders.py", "def total(items):\n    return sum(i.price for i in items)\n")
        write(self.root, "app/refunds.py", "def refund(order):\n    return order.charge.amount\n")
        write(self.root, "secrets.env", "API_KEY=x\n")
        write(self.root, "logo.png", b"\x89PNG\x00\x00binary")

    def tearDown(self):
        self.tmp.cleanup()

    def test_untracked_files_are_reviewed(self):
        patch, included, left_out = context.untracked_patch(self.root)
        self.assertEqual(included, ["app/refunds.py"])
        self.assertEqual(left_out, ["logo.png"])
        parsed = diff.parse(patch)
        self.assertEqual(parsed["app/refunds.py"]["status"], "added")
        self.assertEqual(len(diff.added_lines(parsed["app/refunds.py"])), 2)

    def test_self_check_is_an_author_run_with_polish(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        cwd = os.getcwd()
        os.chdir(self.root)
        try:
            with mock.patch.dict(os.environ, {"SUKKAL_HOME": home.name}), \
                    mock.patch.object(gh, "current_repo", side_effect=gh.GhError("no remote")):
                ctx, _root = context.build(config.parse_flags(["--local", "--base", "main"]))
        finally:
            os.chdir(cwd)
        summary = context.summary(ctx)
        self.assertEqual(summary["role"], "author")
        self.assertEqual(summary["new_files"], 1)
        self.assertTrue(summary["fix_here"])
        self.assertIn("app/refunds.py", [f["path"] for f in ctx["files"]])
        self.assertIn("error-handling", summary["polish_checks"])
        self.assertTrue(any("logo.png" in w for w in summary["warnings"]))
        self.assertNotIn("secrets.env", [f["path"] for f in ctx["files"]])


class SaveGuardTests(unittest.TestCase):
    def test_self_checks_are_never_saved(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"SUKKAL_HOME": home}):
            bundle = os.path.join(home, "bundle")
            os.makedirs(bundle)
            with open(os.path.join(bundle, "context.json"), "w") as f:
                f.write('{"role": "author"}')
            findings = os.path.join(bundle, "findings.json")
            with open(findings, "w") as f:
                f.write('{"head_sha": "h1", "findings": []}')
            with self.assertRaises(SystemExit) as stop:
                main.main(["save", "7", "--repo", "o/r", "--file", findings])
            self.assertIn("nothing is saved", str(stop.exception.code))
            self.assertEqual(state.load_pr("o/r", 7)["runs"], [])
            self.assertTrue(main.self_check({"role": "author"}, None))
            self.assertFalse(main.self_check({"role": "reviewer"}, findings))


class PassGuardTests(unittest.TestCase):
    def test_no_pass_comment_on_your_own_pr(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"SUKKAL_HOME": home}):
            state.save_run("o/r", 7, {"head_sha": "h1", "findings": []})
            with mock.patch.object(post.gh, "run_json", return_value={"headRefOid": "h1",
                                                                      "author": {"login": "dev"}}), \
                    mock.patch.object(post.gh, "viewer", return_value="dev"), \
                    mock.patch.object(post, "update_marked") as update:
                with self.assertRaisesRegex(post.PostError, "you wrote this PR"):
                    post.post_pass("o/r", 7)
                update.assert_not_called()
                state.save_run("o/r", 7, {"head_sha": "h1", "findings": [], "role": "reviewer"})
                update.return_value = {"comment_url": "u", "updated": False}
                self.assertTrue(post.post_pass("o/r", 7)["passed"])   # --reviewer on your own PR

    def test_no_review_comments_on_your_own_pr(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"SUKKAL_HOME": home}):
            state.save_run("o/r", 7, {"head_sha": "h1", "findings": [
                {"check": "bugs", "severity": "major", "title": "t", "path": "a.py", "line": 1}]})
            with mock.patch.object(post.gh, "run_json", return_value={"headRefOid": "h1",
                                                                      "author": {"login": "dev"}}), \
                    mock.patch.object(post.gh, "viewer", return_value="dev"):
                with self.assertRaises(post.PostError) as err:
                    post.post("o/r", 7, "1")
                self.assertIn("won't post review comments", str(err.exception))
                self.assertNotIn("Code review passed", str(err.exception))


if __name__ == "__main__":
    unittest.main()
