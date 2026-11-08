import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugins", "sukkal", "scripts"))

PATCH = """diff --git a/src/pay.py b/src/pay.py
index 111..222 100644
--- a/src/pay.py
+++ b/src/pay.py
@@ -1,4 +1,5 @@
 def refund(amount):
-    return amount
+    if amount < 0:
+        raise ValueError("negative")
+    return amount

@@ -20,2 +21,3 @@ def other():
     pass
+    log(user.email)
diff --git a/package-lock.json b/package-lock.json
index 1..2 100644
--- a/package-lock.json
+++ b/package-lock.json
@@ -1 +1 @@
-{}
+{"a": 1}
diff --git a/tests/test_pay.py b/tests/test_pay.py
new file mode 100644
--- /dev/null
+++ b/tests/test_pay.py
@@ -0,0 +1,2 @@
+def test_refund():
+    assert refund(1) == 1
"""
