import subprocess
import unittest
from unittest import mock

import helpers  # noqa: F401  (sets sys.path)
from sukkal_cli import gh


def done(code, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


class RetryTests(unittest.TestCase):
    def setUp(self):
        sleep = mock.patch.object(gh.time, "sleep")
        sleep.start()
        self.addCleanup(sleep.stop)

    def calls(self, *results):
        return mock.patch.object(gh.subprocess, "run", side_effect=list(results))

    def test_a_refused_connection_is_retried_even_for_a_write(self):
        refused = done(1, err='Post "https://api.github.com/graphql": dial tcp 1.2.3.4:443: connect: connection refused')
        with self.calls(refused, refused, done(0, "ok")) as run:
            self.assertEqual(gh.run(["api", "repos/o/r/pulls/1/reviews", "-X", "POST"]), "ok")
        self.assertEqual(run.call_count, 3)

    def test_a_server_error_is_retried_only_for_reads(self):
        bad = done(1, err="gh: Server Error (HTTP 502)")
        with self.calls(bad, done(0, "[]")):
            self.assertEqual(gh.run(["api", "repos/o/r/pulls/1/files", "-X", "GET"]), "[]")
        with self.calls(bad, done(0, "{}")) as run, self.assertRaises(gh.GhError):
            gh.run(["api", "repos/o/r/issues/1/comments", "-X", "POST"])
        self.assertEqual(run.call_count, 1)
        with self.calls(bad, done(0, "x")) as run, self.assertRaises(gh.GhError):
            gh.run(["pr", "create", "-R", "o/r"])
        self.assertEqual(run.call_count, 1)

    def test_real_errors_are_not_retried_and_retries_stop(self):
        with self.calls(done(1, err="HTTP 404: Not Found")) as run, self.assertRaises(gh.GhError):
            gh.run(["api", "repos/o/r"])
        self.assertEqual(run.call_count, 1)
        refused = done(1, err="connect: connection refused")
        with self.calls(*[refused] * (gh.RETRIES + 1)) as run, self.assertRaises(gh.GhError):
            gh.run(["pr", "view", "1"])
        self.assertEqual(run.call_count, gh.RETRIES + 1)

    def test_what_counts_as_a_read(self):
        self.assertTrue(gh.is_read(["api", "graphql", "-f", "query=query($o:String!){repository(owner:$o){id}}"]))
        self.assertFalse(gh.is_read(["api", "graphql", "-f", "query=mutation { resolveReviewThread }"]))
        self.assertTrue(gh.is_read(["api", "user", "--jq", ".login"]))
        self.assertTrue(gh.is_read(["api", "repos/o/r", "-H", "Accept: application/vnd.github.raw"]))
        # gh sends POST when fields or a body are given without a method, so those are writes.
        self.assertFalse(gh.is_read(["api", "repos/o/r/issues/1/comments", "-f", "body=hi"]))
        self.assertFalse(gh.is_read(["api", "repos/o/r/pulls/1/reviews", "--input", "-"]))
        self.assertFalse(gh.is_read(["api", "repos/o/r/pulls/1", "--method", "PATCH"]))
        self.assertFalse(gh.is_read(["api", "repos/o/r/pulls/1", "--method=DELETE"]))
        self.assertFalse(gh.is_read(["api", "repos/o/r/pulls/1", "-X"]))
        self.assertTrue(gh.is_read(["api", "repos/o/r/pulls/1/files", "-X", "GET", "--paginate"]))
        self.assertTrue(gh.is_read(["pr", "diff", "1"]))
        self.assertFalse(gh.is_read(["pr", "merge", "1"]))


if __name__ == "__main__":
    unittest.main()
