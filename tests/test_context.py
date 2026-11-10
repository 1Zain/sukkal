import unittest
from unittest import mock

import helpers  # noqa: F401  (sets sys.path)
from sukkal_cli import context, diff, gh


class PrPatchTests(unittest.TestCase):
    def test_falls_back_to_per_file_patches_when_the_diff_is_too_large(self):
        files = [{"filename": "a.py", "status": "modified", "patch": "@@ -1 +1 @@\n-x\n+y"},
                 {"filename": "logo.png", "status": "added"},
                 {"filename": "new.py", "status": "added", "patch": "@@ -0,0 +1 @@\n+z"}]
        warnings = []
        too_large = gh.GhError("HTTP 406: Sorry, the diff exceeded the maximum number of files (300).")
        with mock.patch.object(gh, "run", side_effect=too_large), mock.patch.object(gh, "api", return_value=files):
            patch = context.pr_patch("o/r", 5, warnings)
        self.assertEqual(list(diff.parse(patch)), ["a.py", "new.py"])
        self.assertEqual(diff.parse(patch)["new.py"]["status"], "added")
        self.assertTrue(any("very large" in w for w in warnings))

    def test_other_errors_are_not_swallowed(self):
        with mock.patch.object(gh, "run", side_effect=gh.GhError("HTTP 404: Not Found")):
            with self.assertRaises(gh.GhError):
                context.pr_patch("o/r", 5, [])


class NoTaskWarningTests(unittest.TestCase):
    def test_warns_only_when_asked(self):
        tracker = {"tool": "github", "id_pattern": "#[0-9]+", "if_no_task": "warn"}
        self.assertEqual(len(context.no_task_warning(tracker, None)), 1)
        self.assertEqual(context.no_task_warning(tracker, {"id": "#1"}), [])
        self.assertEqual(context.no_task_warning(dict(tracker, if_no_task="skip"), None), [])
        self.assertEqual(context.no_task_warning(dict(tracker, tool="none"), None), [])


if __name__ == "__main__":
    unittest.main()
