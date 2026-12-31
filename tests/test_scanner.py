import unittest

from core.file_scanner import FileScanner

from .helpers import SAMPLE, TempCaseMixin


class ScannerTests(TempCaseMixin, unittest.TestCase):
    def test_inventory_and_entry(self):
        result = FileScanner().scan(SAMPLE)
        self.assertTrue(result["ok"])
        self.assertEqual(result["entry"], "index.html")
        self.assertGreaterEqual(result["summary"]["total_files"], 10)
        cats = result["summary"]["by_category"]
        for expected in ("html", "css", "js", "json", "image", "manifest", "service_worker"):
            self.assertIn(expected, cats, f"missing category {expected}")

    def test_nested_structure_and_unicode(self):
        result = FileScanner().scan(SAMPLE)
        rels = {f["rel"] for f in result["files"]}
        self.assertIn("css/style.css", rels)
        self.assertIn("js/app.js", rels)
        self.assertIn("backend/config.js", rels)
        self.assertIn("മലയാളം.html", rels)

    def test_missing_and_unused(self):
        result = FileScanner().scan(SAMPLE)
        missing = {m["target"] for m in result["missing"]}
        self.assertIn("images/hero.png", missing)
        self.assertIn("./data/api.json", missing)
        self.assertIn("images/unused.png", result["unused"])

    def test_scan_is_read_only(self):
        before = sorted(p.relative_to(SAMPLE).as_posix() for p in SAMPLE.rglob("*") if p.is_file())
        FileScanner().scan(SAMPLE)
        after = sorted(p.relative_to(SAMPLE).as_posix() for p in SAMPLE.rglob("*") if p.is_file())
        self.assertEqual(before, after)

    def test_skips_git_and_node_modules(self):
        root = self.tmp / "proj"
        (root / "node_modules" / "pkg").mkdir(parents=True)
        (root / "node_modules" / "pkg" / "index.js").write_text("x")
        (root / ".git").mkdir()
        (root / ".git" / "config").write_text("x")
        (root / "index.html").write_text("<html></html>")
        result = FileScanner().scan(root)
        rels = {f["rel"] for f in result["files"]}
        self.assertEqual(rels, {"index.html"})


if __name__ == "__main__":
    unittest.main()
