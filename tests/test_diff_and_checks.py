import unittest

import helpers
from sukkal_cli import checks, config, diff, paths, risk


class GlobTests(unittest.TestCase):
    def test_matching(self):
        self.assertTrue(paths.matches("a/b/package-lock.json", "*.json"))
        self.assertTrue(paths.matches("db/migrations/001.sql", "**/migrations/**"))
        self.assertTrue(paths.matches("migrations/001.sql", "**/migrations/**"))
        self.assertTrue(paths.matches("src/gen/x.ts", "src/gen/**"))
        self.assertFalse(paths.matches("src/general.ts", "src/gen/**"))
        self.assertTrue(paths.matches(".github/workflows/ci.yml", ".github/workflows/**"))
        self.assertFalse(paths.matches("src/a.py", ""))
        self.assertTrue(paths.matches("setup.py", "/setup.py"))                 # leading / = repo root only
        self.assertFalse(paths.matches("plugins/cli/setup.py", "/setup.py"))
        self.assertTrue(paths.matches("plugins/cli/setup.py", "setup.py"))

    def test_test_files(self):
        self.assertTrue(paths.is_test_file("tests/test_pay.py"))
        self.assertTrue(paths.is_test_file("web/Button.spec.tsx"))
        self.assertFalse(paths.is_test_file("src/pay.py"))


class DiffTests(unittest.TestCase):
    def setUp(self):
        self.parsed = diff.parse(helpers.PATCH)

    def test_files_and_status(self):
        self.assertEqual(list(self.parsed), ["src/pay.py", "package-lock.json", "tests/test_pay.py"])
        self.assertEqual(self.parsed["tests/test_pay.py"]["status"], "added")
        self.assertEqual(self.parsed["src/pay.py"]["status"], "modified")

    def test_commentable_lines(self):
        lines = diff.commentable_lines(self.parsed["src/pay.py"])
        self.assertEqual(sorted(lines), [1, 2, 3, 4, 5, 21, 22])
        self.assertNotEqual(lines[2], lines[22])  # different hunks
        self.assertEqual(diff.added_lines(self.parsed["src/pay.py"]), {2, 3, 4, 22})

    def test_lines_starting_with_dashes_or_pluses_are_kept(self):
        patch = """diff --git a/db/schema.sql b/db/schema.sql
--- a/db/schema.sql
+++ b/db/schema.sql
@@ -1,4 +1,5 @@
 CREATE TABLE users (
--- old note about emails
+++ counter
+  email TEXT NOT NULL,
 );
diff --git a/notes.md b/notes.md
--- a/notes.md
+++ b/notes.md
@@ -1,2 +1,2 @@
----
++++
 title
"""
        parsed = diff.parse(patch)
        self.assertEqual(list(parsed), ["db/schema.sql", "notes.md"])
        lines = parsed["db/schema.sql"]["hunks"][0]["lines"]
        self.assertEqual(lines, [(" ", 1, 1, "CREATE TABLE users ("), ("-", 2, None, "-- old note about emails"),
                                 ("+", None, 2, "++ counter"), ("+", None, 3, "  email TEXT NOT NULL,"),
                                 (" ", 3, 4, ");")])
        self.assertEqual(diff.stats(parsed), {"files": 2, "additions": 3, "deletions": 2})
        self.assertEqual(parsed["notes.md"]["status"], "modified")
        self.assertIn("    2       + │ ++ counter", diff.annotate(patch))

    def test_stats_and_filter(self):
        self.assertEqual(diff.stats(self.parsed), {"files": 3, "additions": 7, "deletions": 2})
        kept = diff.filter_patch(helpers.PATCH, lambda p: p != "package-lock.json")
        self.assertEqual(list(diff.parse(kept)), ["src/pay.py", "tests/test_pay.py"])

    def test_detect_moves(self):
        moved = """diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -1,5 +1,1 @@
 x = 1
-def helper():
-    one()
-    two()
-    three()
diff --git a/b.py b/b.py
--- a/b.py
+++ b/b.py
@@ -1,1 +1,5 @@
 y = 2
+    def helper():
+        one()
+        two()
+        three()
"""
        self.assertEqual(diff.detect_moves(diff.parse(moved)), [{"from": "a.py:2", "to": "b.py:2", "lines": 4}])

    def test_detect_moves_inside_a_bigger_new_file(self):
        moved = """diff --git a/pricing.py b/pricing.py
--- a/pricing.py
+++ b/pricing.py
@@ -1,8 +1,2 @@
 x = 1
-
-def total(order):
-    subtotal = sum(order.items)
-    discount = min(order.discount, subtotal)
-    return subtotal - discount
-
 y = 2
diff --git a/totals.py b/totals.py
new file mode 100644
--- /dev/null
+++ b/totals.py
@@ -0,0 +1,8 @@
+\"\"\"Totals.\"\"\"
+from pricing import x
+
+
+def total(order):
+    subtotal = sum(order.items)
+    discount = min(order.discount, subtotal)
+    return subtotal - discount
"""
        self.assertEqual(diff.detect_moves(diff.parse(moved)), [{"from": "pricing.py:3", "to": "totals.py:5", "lines": 4}])

    def test_annotate_prints_real_line_numbers(self):
        text = diff.annotate(helpers.PATCH)
        self.assertIn("### src/pay.py  (modified)", text)
        self.assertIn('    3       + │         raise ValueError("negative")', text)
        self.assertIn("   22       + │     log(user.email)", text)
        self.assertIn("          2 - │     return amount", text)

    def test_relocate_fixes_a_wrong_line_from_the_quoted_code(self):
        parsed = diff.parse(helpers.PATCH)
        wrong = {"path": "src/pay.py", "line": 2, "end_line": 3, "code": "log(user.email)"}
        fixed, changed = diff.relocate(wrong, parsed)
        self.assertTrue(changed)
        self.assertEqual((fixed["line"], fixed["end_line"], fixed["line_reported"]), (22, 23, 2))
        right = {"path": "src/pay.py", "line": 22, "code": "log(user.email)"}
        self.assertEqual(diff.relocate(right, parsed), (right, False))
        unknown = {"path": "src/pay.py", "line": 2, "code": "not in the diff at all"}
        self.assertEqual(diff.relocate(unknown, parsed), (unknown, False))

    def test_quoted_unicode_paths(self):
        patch = ('diff --git "a/docs/gu\\303\\255a de estilo.md" "b/docs/gu\\303\\255a de estilo.md"\n'
                 "new file mode 100644\n--- /dev/null\n"
                 '+++ "b/docs/gu\\303\\255a de estilo.md"\n@@ -0,0 +1 @@\n+hola\n'
                 "diff --git a/plain name.txt b/plain name.txt\n--- a/plain name.txt\n+++ b/plain name.txt\n"
                 "@@ -1 +1 @@\n-a\n+b\n")
        self.assertEqual(list(diff.parse(patch)), ["docs/guía de estilo.md", "plain name.txt"])
        self.assertEqual(diff.unquote('"tab\\there \\"q\\""'), 'tab\there "q"')


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.available = checks.builtin()
        self.changed = ["src/pay.py", "tests/test_pay.py", "db/migrations/002.sql"]

    def test_builtin_checks_parse(self):
        self.assertGreaterEqual(len(self.available), 21)
        for name, check in self.available.items():
            self.assertTrue(check["description"], name)
            self.assertIn(check["severity"], config.SEVERITY_ORDER, name)

    def test_defaults_and_paths(self):
        cfg = config.resolve()
        run, skipped = checks.plan(self.available, cfg, {}, self.changed)
        names = [c["name"] for c in run]
        self.assertEqual(names[:4], ["bugs", "security", "tests", "performance"])
        self.assertIn("migrations", names)
        self.assertNotIn("style", names)              # off by default
        self.assertNotIn("infra", names)              # no matching files
        self.assertIn({"name": "task-fit", "reason": "no linked task found"}, skipped)
        self.assertIn({"name": "project-rules", "reason": "no CLAUDE.md or AGENTS.md in this repo"}, skipped)
        migrations = next(c for c in run if c["name"] == "migrations")
        self.assertEqual(migrations["files"], ["db/migrations/002.sql"])

    def test_project_rules_runs_when_the_repo_has_rule_files(self):
        cfg = config.resolve()
        run, skipped = checks.plan(self.available, cfg, {}, self.changed, has_rules=True)
        names = [c["name"] for c in run]
        self.assertEqual(names[:4], ["bugs", "security", "tests", "project-rules"])
        self.assertFalse(any(s["name"] == "project-rules" for s in skipped))
        rules = next(c for c in run if c["name"] == "project-rules")
        self.assertEqual(rules["files"], self.changed)  # applies to every changed file

    def test_i18n_covers_stylesheets(self):
        cfg = config.resolve()
        run, _ = checks.plan(self.available, cfg, {"only": ["i18n"]}, ["web/checkout.css", "api/x.py"])
        self.assertEqual(run, [{"name": "i18n", "files": ["web/checkout.css"]}])

    def test_only_skip_and_muted(self):
        cfg = config.resolve()
        run, _ = checks.plan(self.available, cfg, {"only": ["style", "bugs"]}, self.changed, muted=["bugs"])
        self.assertEqual([c["name"] for c in run], ["bugs", "style"])  # --only beats off and muted
        run, skipped = checks.plan(self.available, cfg, {"skip": ["bugs"]}, self.changed, muted=["tests"])
        names = [c["name"] for c in run]
        self.assertNotIn("bugs", names)
        self.assertNotIn("tests", names)
        self.assertTrue(any(s["name"] == "tests" and s["reason"].startswith("muted") for s in skipped))

    def test_grouping(self):
        run = [{"name": n, "files": []} for n in "abcdefg"]
        self.assertEqual(checks.group(run, "single"), [list("abcdefg")])
        self.assertEqual(checks.group(run, "per-check"), [[n] for n in "abcdefg"])
        self.assertEqual(checks.group(run, "grouped"), [list("abc"), list("def"), ["g"]])

    def test_auto_runners_use_one_subagent_for_small_diffs(self):
        run = [{"name": n, "files": []} for n in "abcdefg"]
        self.assertEqual(checks.group(run, "auto", 120), [list("abcdefg")])
        self.assertEqual(checks.group(run, "auto", checks.SINGLE_RUNNER_LINES + 1),
                         [list("abc"), list("def"), ["g"]])
        self.assertEqual(checks.group([], "auto", 10), [])


class RiskTests(unittest.TestCase):
    def test_small_change_is_low(self):
        result = risk.assess(["src/a.py", "tests/test_a.py"], 20, 5)
        self.assertEqual(result["level"], "low")
        self.assertEqual(result["effort_minutes"], 10)

    def test_only_the_root_setup_py_is_a_dependency_manifest(self):
        self.assertIn("changes dependencies", risk.assess(["setup.py"], 5, 1)["reasons"])
        self.assertNotIn("changes dependencies", risk.assess(["plugins/cli/setup.py"], 5, 1)["reasons"])

    def test_sensitive_large_untested_change_is_high(self):
        result = risk.assess(["src/payments/charge.py", "db/migrations/1.sql"], 500, 100)
        self.assertEqual(result["level"], "high")
        self.assertTrue(result["large"])
        self.assertTrue(any("sensitive" in r for r in result["reasons"]))
        self.assertTrue(any("without any test" in r for r in result["reasons"]))

    def test_ci_summary(self):
        summary = risk.ci_summary([{"name": "lint", "conclusion": "SUCCESS"},
                                   {"name": "test", "conclusion": "FAILURE"},
                                   {"context": "deploy", "state": "PENDING"}])
        self.assertEqual(summary, {"failing": ["test"], "pending": 1, "passing": 1, "state": "failing"})

    def test_detect_task(self):
        self.assertEqual(risk.detect_task("CU-[a-z0-9]+", "feature/CU-86ab12-refunds", "title"), "CU-86ab12")
        self.assertEqual(risk.detect_task("[A-Z][A-Z0-9]+-[0-9]+", "main", "PAY-142: refunds"), "PAY-142")
        self.assertIsNone(risk.detect_task("", "CU-1"))
        self.assertIsNone(risk.detect_task("([", "x"))


if __name__ == "__main__":
    unittest.main()
