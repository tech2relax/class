import unittest

from core.comparison_engine import ComparisonEngine

from .helpers import SAMPLE, SAMPLE_NEW, TempCaseMixin


class ComparisonTests(TempCaseMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.engine = ComparisonEngine()

    def test_classification(self):
        result = self.engine.compare(SAMPLE, SAMPLE_NEW)
        self.assertTrue(result["ok"])
        modified = {m["rel"] for m in result["modified"]}
        self.assertIn("index.html", modified)
        self.assertIn("css/style.css", modified)
        self.assertIn("js/app.js", modified)
        self.assertIn("manifest.json", modified)
        self.assertIn("data/config.json", modified)

        new_files = {m["rel"] for m in result["new_files"]}
        self.assertIn("blog.html", new_files)
        self.assertIn("data/extra.json", new_files)

        renamed = {(r["old_rel"], r["new_rel"]) for r in result["renamed"]}
        self.assertIn(("images/banner.png", "images/hero-banner.png"), renamed)

        missing = {m["rel"] for m in result["missing"]}
        self.assertIn("images/unused.png", missing)

        unchanged = {m["rel"] for m in result["unchanged"]}
        self.assertIn("about.html", unchanged)
        self.assertIn("contact.html", unchanged)

    def test_summary_counts(self):
        s = self.engine.compare(SAMPLE, SAMPLE_NEW)["summary"]
        self.assertEqual(s["total_old"], s["matched"] + s["missing"] + s["renamed"])
        self.assertEqual(s["total_new"], s["matched"] + s["new_files"] + s["renamed"])

    def test_side_by_side_text_and_binary(self):
        text = self.engine.side_by_side(SAMPLE, "index.html", SAMPLE_NEW, "index.html")
        self.assertTrue(text["ok"])
        self.assertFalse(text["binary"])
        self.assertTrue(any(line.startswith("+") for line in text["diff"]))
        binary = self.engine.side_by_side(SAMPLE, "images/banner.png", SAMPLE_NEW, "images/banner.png")
        self.assertTrue(binary["binary"])

    def test_more_than_fifty_files_supported(self):
        old = self.tmp / "old60"
        new = self.tmp / "new60"
        old.mkdir(); new.mkdir()
        for i in range(60):
            (old / f"page{i}.html").write_text(f"<html>{i}</html>")
            (new / f"page{i}.html").write_text(f"<html>{i}</html>")
        result = self.engine.compare(old, new)
        self.assertEqual(result["summary"]["total_old"], 60)
        self.assertEqual(len(result["unchanged"]), 60)

    def test_rename_detection_requires_similarity(self):
        old = self.tmp / "r_old"; new = self.tmp / "r_new"
        old.mkdir(); new.mkdir()
        (old / "styles.css").write_text("body{color:red}")
        (new / "styles-renamed.css").write_text("body{color:red}")
        result = self.engine.compare(old, new)
        self.assertEqual(len(result["renamed"]), 1)
        self.assertTrue(result["renamed"][0]["hash_equal"])


if __name__ == "__main__":
    unittest.main()
