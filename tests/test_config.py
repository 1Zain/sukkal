import unittest

import helpers  # noqa: F401  (sets sys.path)
from sukkal_cli import config, yamlish


class YamlTests(unittest.TestCase):
    def test_nested_maps_lists_and_scalars(self):
        data = yamlish.loads("""
profile: deep        # comment
language:
  report: ar
checks:
  bugs: on
  style: off
skip_paths:
  - "*.lock"
  - 'src/gen/**'
applies: ["a/**", b]
count: 3
rate: 0.3
empty:
url: https://example.com/x#frag
""")
        self.assertEqual(data["profile"], "deep")
        self.assertEqual(data["language"], {"report": "ar"})
        self.assertEqual(data["checks"], {"bugs": True, "style": False})
        self.assertEqual(data["skip_paths"], ["*.lock", "src/gen/**"])
        self.assertEqual(data["applies"], ["a/**", "b"])
        self.assertEqual((data["count"], data["rate"], data["empty"]), (3, 0.3, None))
        self.assertEqual(data["url"], "https://example.com/x#frag")

    def test_list_at_same_indent_as_key(self):
        self.assertEqual(yamlish.loads("items:\n- a\n- b\n"), {"items": ["a", "b"]})

    def test_hash_inside_quotes_is_kept(self):
        self.assertEqual(yamlish.loads('pattern: "#[0-9]+"  # issue ids'), {"pattern": "#[0-9]+"})

    def test_errors(self):
        with self.assertRaises(yamlish.YamlError):
            yamlish.loads("a:\n\tb: 1")
        with self.assertRaises(yamlish.YamlError):
            yamlish.loads("not a mapping line")

    def test_frontmatter(self):
        meta, body = yamlish.split_frontmatter("---\nname: x\napplies_to: [\"*.sql\"]\n---\nBody text\n")
        self.assertEqual(meta, {"name": "x", "applies_to": ["*.sql"]})
        self.assertEqual(body, "Body text\n")


class ResolveTests(unittest.TestCase):
    def test_profile_fills_only_unset_values(self):
        cfg = config.resolve(repo={"max_comments": 7}, flags={"config": {"profile": "deep"}})
        self.assertEqual(cfg["profile"], "deep")
        self.assertEqual(cfg["max_comments"], 7)          # explicit setting wins
        self.assertEqual(cfg["confidence"], "low")        # from the deep profile

    def test_layers_override_in_order(self):
        cfg = config.resolve(org={"language": {"report": "fr"}}, repo={"language": {"report": "ar"}},
                             personal={"language": {"comments": "de"}})
        self.assertEqual(cfg["language"], {"report": "ar", "comments": "de"})

    def test_unknown_profile(self):
        with self.assertRaises(config.FlagError):
            config.resolve(repo={"profile": "turbo"})

    def test_on_pass_off_is_not_read_as_a_switch(self):
        self.assertEqual(config.resolve()["on_pass"], "comment")
        for text, mode in (("on_pass: off", "off"), ("on_pass: no", "off"), ("on_pass: false", "off"),
                           ("on_pass: ask", "ask"), ("on_pass: Comment", "comment"), ("on_pass: on", "comment"),
                           ("on_pass: comments", "ask")):                     # a typo asks, never posts
            self.assertEqual(config.resolve(repo=yamlish.loads(text))["on_pass"], mode, text)


    def test_checks_run_on_a_lighter_model_except_in_deep(self):
        self.assertEqual(config.resolve()["models"], {"checks": "sonnet", "verifier": "inherit"})
        self.assertEqual(config.resolve()["runners"], "auto")
        deep = config.resolve(flags={"config": {"profile": "deep"}})
        self.assertEqual(deep["models"], {"checks": "inherit", "verifier": "inherit"})
        mine = config.resolve(repo=yamlish.loads("models:\n  checks: Opus\n  verifier: haiku"),
                              flags={"config": {"profile": "deep"}})
        self.assertEqual(mine["models"], {"checks": "opus", "verifier": "haiku"})     # explicit setting wins
        odd = config.resolve(repo={"models": {"checks": "claude-sonnet-9 --x"}, "runners": "lots"})
        self.assertEqual((odd["models"]["checks"], odd["runners"]), ("inherit", "auto"))


class FlagTests(unittest.TestCase):
    def test_parse_review_flags(self):
        flags = config.parse_flags(["owner/repo#12", "--deep", "--only", "security,bugs", "--skip=style",
                                    "--lang", "ar", "--max", "3", "--task", "CU-1", "--full"])
        self.assertEqual((flags["repo"], flags["pr"]), ("owner/repo", 12))
        self.assertEqual(flags["only"], ["security", "bugs"])
        self.assertEqual(flags["skip"], ["style"])
        self.assertEqual(flags["config"], {"profile": "deep", "language": {"report": "ar"}, "max_comments": 3})
        self.assertEqual(flags["task"], "CU-1")
        self.assertTrue(flags["full"])

    def test_pr_refs(self):
        self.assertEqual(config.parse_pr_ref("https://github.com/a/b/pull/9/files"), ("a/b", 9))
        self.assertEqual(config.parse_pr_ref("#5"), (None, 5))
        with self.assertRaises(config.FlagError):
            config.parse_pr_ref("main")

    def test_bad_flags(self):
        for tokens in (["--nope"], ["1", "2"], ["--max", "x"], ["--only"]):
            with self.assertRaises(config.FlagError):
                config.parse_flags(tokens)


if __name__ == "__main__":
    unittest.main()
