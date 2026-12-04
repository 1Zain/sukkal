import io
import os
import subprocess
import tarfile
import tempfile
import unittest
from unittest import mock

import helpers  # noqa: F401  (sets sys.path)
from sukkal_cli import diff, impact

PATCH = '''diff --git a/services/payments.py b/services/payments.py
--- a/services/payments.py
+++ b/services/payments.py
@@ -16,7 +16,8 @@ def charge(order, amount_cents, idempotency_key):
     return PaymentRepo.record_charge(order.id, amount_cents)


-def refund_charge(order, amount_cents, idempotency_key):
+def refund_charge(order, amount_cents, idempotency_key, reason):
+    log.info("refund %s", reason)
     existing = PaymentRepo.by_idempotency_key(idempotency_key)
     if existing:
         return existing
diff --git a/utils/money.py b/utils/money.py
--- a/utils/money.py
+++ b/utils/money.py
@@ -1,5 +1,5 @@
 """Money helpers."""


-def format_cents(cents, currency="USD"):
+def format_money(cents, currency="USD"):
     sign = "-" if cents < 0 else ""
@@ -10,6 +10,7 @@ def format_cents(cents, currency="USD"):
 def to_cents(amount_text):
     """Parse '12.34' into 1234."""
     text = amount_text.strip()
+    text = text.replace(",", "")
     negative = text.startswith("-")
diff --git a/services/totals.py b/services/totals.py
new file mode 100644
--- /dev/null
+++ b/services/totals.py
@@ -0,0 +1,2 @@
+def order_total_cents(order):
+    return 0
diff --git a/services/pricing.py b/services/pricing.py
--- a/services/pricing.py
+++ b/services/pricing.py
@@ -1,4 +1,1 @@
 """Prices."""
-def order_total_cents(order):
-    return 0
-
diff --git a/tests/test_money.py b/tests/test_money.py
--- a/tests/test_money.py
+++ b/tests/test_money.py
@@ -1,2 +1,2 @@
-def test_format_cents():
+def test_format_money():
     pass
diff --git a/web/Cart.tsx b/web/Cart.tsx
--- a/web/Cart.tsx
+++ b/web/Cart.tsx
@@ -3,3 +3,3 @@ export class Cart {
   render() {
-    return total;
+    return <Total />;
   }
'''


class FakeSearch:
    def __init__(self, hits, fail_on=None):
        self.hits, self.fail_on, self.asked = hits, fail_on, []

    def uses(self, name):
        self.asked.append(name)
        if name == self.fail_on:
            raise impact.SearchError("search is down")
        return [h for h in self.hits if impact.word(name).search(h[2])]


class DefinitionTests(unittest.TestCase):
    def test_names_across_languages(self):
        cases = {
            "def refund_charge(order):": "refund_charge",
            "    async def go(self):": "go",
            "export async function fetchOrders(page: number): Promise<Order[]> {": "fetchOrders",
            "export const load = async ({ params }) => {": "load",
            "func (s *Server) Handle(w http.ResponseWriter) {": "Handle",
            "pub fn spawn_task(x: u8) -> u8 {": "spawn_task",
            "public static void processOrder(Order o) {": "processOrder",
            "fun calculate(x: Int): Int {": "calculate",
            "    public function charge($amount) {": "charge",
            "  async fetchAll(page: number): Promise<void> {": "fetchAll",
            "class OrderRepo:": "OrderRepo",
            "type Server struct {": "Server",
        }
        for line, name in cases.items():
            self.assertEqual(impact.definition_name(line), name, line)
        for line in ("  if (x) {", '    describe("x", () => {', "total = charge(order)", "    return foo(x) {"):
            self.assertIsNone(impact.definition_name(line), line)


class ChangedSymbolTests(unittest.TestCase):
    def test_removed_moved_signature_and_body_changes(self):
        symbols = {s["name"]: s for s in impact.changed_symbols(diff.parse(PATCH))}
        self.assertEqual(list(symbols), ["format_cents", "order_total_cents", "refund_charge", "to_cents"])
        self.assertEqual(symbols["format_cents"]["change"], "removed")
        self.assertEqual((symbols["order_total_cents"]["change"], symbols["order_total_cents"]["to"]),
                         ("moved", "services/totals.py"))
        sig = symbols["refund_charge"]
        self.assertEqual((sig["change"], sig["line"]), ("signature", 19))
        self.assertIn("reason", sig["now"])
        self.assertEqual((symbols["to_cents"]["change"], symbols["to_cents"]["line"]), ("body", 13))
        # test files, generic names (render) and whole classes (Cart) aren't traced

    def test_caps_the_number_of_names(self):
        removed = "".join(f"-def helper_{i}(x):\n" for i in range(20))
        patch = f"diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,20 +1,0 @@\n{removed}"
        self.assertEqual(len(impact.changed_symbols(diff.parse(patch))), impact.MAX_SYMBOLS)


class TraceTests(unittest.TestCase):
    def test_uses_outside_the_changed_lines(self):
        hits = [("api/refunds.py", 4, "from services.payments import refund_charge"),
                ("api/refunds.py", 15, "refund = refund_charge(order, 5, idempotency_key=k)"),
                ("services/payments.py", 19, "def refund_charge(order, amount_cents, idempotency_key):"),
                ("services/payments.py", 40, "    return refund_charge(order, 1, key)"),
                ("docs/payments.md", 3, "Use `refund_charge` for refunds"),
                ("tests/test_refunds.py", 9, "refund_charge(order, 1, 'k')")]
        head = {"services/payments.py": "\n" * 18 + "def refund_charge(order, amount_cents, idempotency_key, reason):\n"
                + "\n" * 21 + "    return refund_charge(order, 1, key)\n"}
        result = impact.trace(diff.parse(PATCH), FakeSearch(hits), head_text=head.get)
        refund = next(s for s in result["symbols"] if s["name"] == "refund_charge")
        self.assertEqual([(u["path"], u["line"]) for u in refund["uses"]],
                         [("services/payments.py", 41), ("api/refunds.py", 4), ("api/refunds.py", 15),
                          ("tests/test_refunds.py", 9)])        # head line numbers; docs and the definition left out
        self.assertNotIn("format_cents", [s["name"] for s in result["symbols"]])   # no uses → not listed
        text = impact.render(result)
        self.assertIn("refund_charge — signature changed · services/payments.py:19", text)
        self.assertIn("now: def refund_charge(order, amount_cents, idempotency_key, reason):", text)
        self.assertEqual(impact.summary(result)["symbols"][0]["where"][0], "services/payments.py:41")

    def test_too_common_names_and_search_errors(self):
        hits = [("a/x%d.py" % i, 1, "to_cents(1)") for i in range(impact.TOO_COMMON + 1)]
        result = impact.trace(diff.parse(PATCH), FakeSearch(hits, fail_on="refund_charge"))
        self.assertIn("search is down. Not traced: refund_charge, to_cents", result["note"])
        result = impact.trace(diff.parse(PATCH), FakeSearch(hits))
        common = next(s for s in result["symbols"] if s["name"] == "to_cents")
        self.assertTrue(common["too_common"])
        self.assertIn("too common to list", impact.render(result))

    def test_secrets_in_uses_are_masked(self):
        hits = [("app/boot.py", 3, 'refund_charge(token="ghp_' + "a1B2" * 9 + '")')]
        result = impact.trace(diff.parse(PATCH), FakeSearch(hits))
        self.assertNotIn("a1B2a1B2", impact.render(result))


class LocalSearchTests(unittest.TestCase):
    def test_git_grep_at_a_commit_and_in_the_working_tree(self):
        with tempfile.TemporaryDirectory() as root:
            def git(*args):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root,
                               check=True, capture_output=True)
            git("init", "-q")
            os.makedirs(os.path.join(root, "api"))
            with open(os.path.join(root, "api", "orders.py"), "w") as f:
                f.write("from pricing import order_total\n\ntotal = order_total(o)\n")
            git("add", "-A")
            git("commit", "-q", "-m", "one")
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
            with open(os.path.join(root, "api", "orders.py"), "a") as f:
                f.write("again = order_total(p)\n")
            self.assertEqual(impact.LocalSearch(root, sha).uses("order_total"),
                             [("api/orders.py", 1, "from pricing import order_total"),
                              ("api/orders.py", 3, "total = order_total(o)")])
            self.assertEqual(len(impact.LocalSearch(root).uses("order_total")), 3)
            self.assertEqual(impact.LocalSearch(root).uses("order_totals"), [])


def tarball(files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for path, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(f"o-r-abc123/{path}")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class FakeProc:
    def __init__(self, data, code=0, err=b""):
        self.stdout, self.code, self.err, self.returncode = io.BytesIO(data), code, err, None

    def poll(self):
        return None

    def kill(self):
        pass

    def communicate(self):
        self.returncode = self.code
        return b"", self.err


class ArchiveSearchTests(unittest.TestCase):
    def test_reads_code_files_from_the_archive_in_memory(self):
        data = tarball({"api/orders.py": "x = order_total(o)\n", "README.md": "order_total", "web/a.ts": "y"})
        with mock.patch.object(subprocess, "Popen", return_value=FakeProc(data)) as popen:
            search = impact.ArchiveSearch("o/r", "abc123")
            self.assertEqual(search.uses("order_total"), [("api/orders.py", 1, "x = order_total(o)")])
            search.uses("other")
        self.assertEqual(popen.call_count, 1)                         # downloaded once
        self.assertEqual(popen.call_args[0][0], ["gh", "api", "repos/o/r/tarball/abc123"])

    def test_errors_and_size_cap(self):
        with mock.patch.object(subprocess, "Popen", return_value=FakeProc(b"", 1, b"HTTP 404: Not Found")):
            with self.assertRaisesRegex(impact.SearchError, "404"):
                impact.ArchiveSearch("o/r", "abc").uses("x")
        data = tarball({"a.py": "x = 1\n" * 50000})
        search = impact.ArchiveSearch("o/r", "abc")
        search.MAX_DOWNLOAD = 100
        with mock.patch.object(subprocess, "Popen", return_value=FakeProc(data)):
            with self.assertRaisesRegex(impact.SearchError, "too big"):
                search.uses("x")


if __name__ == "__main__":
    unittest.main()
