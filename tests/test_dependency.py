import unittest

from core.dependency_analyzer import DependencyAnalyzer

from .helpers import SAMPLE, TempCaseMixin


class DependencyTests(TempCaseMixin, unittest.TestCase):
    def test_definite_errors(self):
        result = DependencyAnalyzer().analyze(SAMPLE)
        self.assertTrue(result["ok"])
        errors = {e["to"] for e in result["errors"]}
        self.assertIn("images/hero.png", errors)
        self.assertIn("./data/api.json", errors)
        self.assertGreaterEqual(result["summary"]["errors"], 2)

    def test_external_separated(self):
        result = DependencyAnalyzer().analyze(SAMPLE)
        self.assertIn("https://example.com/page", result["external"])
        self.assertIn("https://example.com/api/contact", result["external"])

    def test_base_path_subpath_handling(self):
        root = self.tmp / "sub"
        root.mkdir()
        (root / "index.html").write_text('<a href="/repo/about.html">x</a>')
        (root / "about.html").write_text("<html></html>")
        with_base = DependencyAnalyzer(base_path="/repo").analyze(root)
        edge = next(e for e in with_base["edges"] if e["to"] == "/repo/about.html")
        self.assertEqual(edge["status"], "ok")
        without_base = DependencyAnalyzer().analyze(root)
        edge = next(e for e in without_base["edges"] if e["to"] == "/repo/about.html")
        self.assertEqual(edge["status"], "missing")
        other_base = DependencyAnalyzer(base_path="/other").analyze(root)
        edge = next(e for e in other_base["edges"] if e["to"] == "/repo/about.html")
        self.assertEqual(edge["status"], "subpath_warning")

    def test_url_encoding_and_fragment(self):
        root = self.tmp / "enc"
        root.mkdir()
        (root / "my page.html").write_text("<html></html>")
        (root / "index.html").write_text(
            '<a href="my%20page.html">space</a><a href="my%20page.html#team">frag</a>'
        )
        result = DependencyAnalyzer().analyze(root)
        for edge in result["edges"]:
            if edge["to"].startswith("my%20page.html"):
                self.assertEqual(edge["status"], "ok")
                self.assertEqual(edge["resolved"], "my page.html")

    def test_dynamic_reference_is_warning_not_error(self):
        root = self.tmp / "dyn"
        root.mkdir()
        (root / "index.html").write_text('<a href="/api/{id}.html">x</a>')
        result = DependencyAnalyzer().analyze(root)
        edge = next(e for e in result["edges"] if e["to"] == "/api/{id}.html")
        self.assertEqual(edge["status"], "dynamic")
        self.assertTrue(edge["definite"] is False)
        self.assertEqual(len(result["errors"]), 0)
        self.assertEqual(len(result["warnings"]), 1)

    def test_user_controlled_repair(self):
        root = self.tmp / "rep"
        root.mkdir()
        (root / "about.html").write_text("<html></html>")
        (root / "index.html").write_text('<a href="abut.html">x</a>')
        analyzer = DependencyAnalyzer()
        before = analyzer.analyze(root)
        self.assertEqual(len(before["errors"]), 1)
        repaired = analyzer.repair(root, "index.html", "abut.html", "about.html")
        self.assertTrue(repaired["ok"])
        self.assertEqual(repaired["replacements"], 1)
        after = analyzer.analyze(root)
        self.assertEqual(len(after["errors"]), 0)

    def test_github_pages_relative_links_ok(self):
        root = self.tmp / "gh"
        (root / "css").mkdir(parents=True)
        (root / "index.html").write_text('<link rel="stylesheet" href="css/site.css">')
        (root / "css" / "site.css").write_text("body{}")
        result = DependencyAnalyzer(base_path="/myrepo").analyze(root)
        self.assertEqual(result["summary"]["errors"], 0)


if __name__ == "__main__":
    unittest.main()
