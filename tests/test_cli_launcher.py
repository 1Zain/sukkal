"""The `sukkal` command starts with Python on every system and talks UTF-8 through pipes, which is how
Claude Code runs it. On Windows a pipe uses the ANSI code page unless Sukkal sets UTF-8 itself."""

import os
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT

BIN = os.path.join(ROOT, "plugins", "sukkal", "bin", "sukkal")


class LauncherTest(unittest.TestCase):
    def run_cli(self, *args):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, SUKKAL_HOME=home)
            for name in ("PYTHONUTF8", "PYTHONIOENCODING"):
                env.pop(name, None)
            return subprocess.run([sys.executable, BIN, *args], capture_output=True, env=env, timeout=60)

    def test_python_runs_the_launcher(self):
        result = self.run_cli("--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.decode("utf-8").startswith("sukkal "))

    def test_output_through_a_pipe_is_utf8(self):
        result = self.run_cli("checks")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("AI-written code — duplication", result.stdout.decode("utf-8"))

    def test_launcher_keeps_lf_line_endings(self):
        with open(BIN, "rb") as f:
            self.assertNotIn(b"\r", f.read())


if __name__ == "__main__":
    unittest.main()
