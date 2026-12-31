import json
import unittest

from core.merge_engine import (
    MARKER_END,
    MARKER_START,
    PRESERVE_END,
    PRESERVE_START,
    apply_merge,
    build_proposals,
)

from .helpers import SAMPLE, SAMPLE_NEW, TempCaseMixin


class MergeProposalTests(TempCaseMixin, unittest.TestCase):
    def test_proposal_counts(self):
        result = build_proposals(SAMPLE, SAMPLE_NEW)
        self.assertTrue(result["ok"])
        self.assertGreater(result["counts"]["modified"], 0)
        self.assertGreater(result["counts"]["new"], 0)
        self.assertGreater(result["counts"]["preserved"], 0)
        self.assertEqual(
            result["counts"]["total"], len(result["proposals"])
        )

    def test_every_proposal_has_required_fields(self):
        result = build_proposals(SAMPLE, SAMPLE_NEW)
        for p in result["proposals"]:
            for field in ("id", "rel", "type", "action", "reason", "impact", "risk", "status"):
                self.assertIn(field, p)
            self.assertIn(p["risk"], ("low", "medium", "high"))

    def test_html_preserves_removed_function(self):
        old = self.tmp / "old"; new = self.tmp / "new"
        old.mkdir(); new.mkdir()
        (old / "index.html").write_text(
            "<html><body><h1>Old</h1><script>function oldOnly(){return 1}</script></body></html>"
        )
        (new / "index.html").write_text("<html><body><h1>New</h1></body></html>")
        result = build_proposals(old, new)
        html = next(p for p in result["proposals"] if p["rel"] == "index.html")
        self.assertIn("oldOnly", html["meta"]["removed_functions"])
        self.assertIn(PRESERVE_START, html["proposed_text"])
        self.assertIn(PRESERVE_END, html["proposed_text"])
        self.assertIn("oldOnly", html["proposed_text"])

    def test_css_override_is_non_destructive(self):
        old = self.tmp / "old"; new = self.tmp / "new"
        old.mkdir(); new.mkdir()
        (old / "style.css").write_text(".a{color:red}")
        (new / "style.css").write_text(".a{color:blue}\n.b{color:green}")
        result = build_proposals(old, new)
        css = next(p for p in result["proposals"] if p["rel"] == "style.css")
        self.assertTrue(css["proposed_text"].startswith(".a{color:red}"))
        self.assertIn(MARKER_START, css["proposed_text"])
        self.assertIn(MARKER_END, css["proposed_text"])
        self.assertIn(".b{color:green}", css["proposed_text"])

    def test_json_deep_merge(self):
        old = self.tmp / "old"; new = self.tmp / "new"
        old.mkdir(); new.mkdir()
        (old / "config.json").write_text(json.dumps({"a": 1, "b": {"c": 2}}))
        (new / "config.json").write_text(json.dumps({"b": {"d": 3}, "e": 4}))
        result = build_proposals(old, new)
        proposal = next(p for p in result["proposals"] if p["rel"] == "config.json")
        merged = json.loads(proposal["proposed_text"])
        self.assertEqual(merged, {"a": 1, "b": {"c": 2, "d": 3}, "e": 4})


class MergeApplyTests(TempCaseMixin, unittest.TestCase):
    def test_requires_approval(self):
        old = self.copy_sample("old")
        new = self.copy_sample("new", SAMPLE_NEW)
        result = apply_merge(old, new, [], data_dir=self.tmp / "data")
        self.assertFalse(result["ok"])

    def test_apply_only_approved_and_preserve_rest(self):
        old = self.copy_sample("old")
        new = self.copy_sample("new", SAMPLE_NEW)
        built = build_proposals(old, new)
        index_proposal = next(p for p in built["proposals"] if p["rel"] == "index.html")
        data_dir = self.tmp / "data"
        result = apply_merge(old, new, [index_proposal["id"]], data_dir=data_dir)
        self.assertTrue(result["ok"])
        self.assertTrue(result["verified"])
        self.assertTrue(result["backup"])
        # approved file changed
        self.assertIn("Sample Site New", (old / "index.html").read_text(encoding="utf-8"))
        # unapproved new file not created
        self.assertFalse((old / "blog.html").exists())
        # old-only file preserved
        self.assertTrue((old / "images" / "unused.png").exists())
        # manifest written
        manifest = json.loads((old / "VPK_MERGE_MANIFEST.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["applied"]), 1)

    def test_rename_applied_at_original_path(self):
        old = self.copy_sample("old")
        new = self.copy_sample("new", SAMPLE_NEW)
        built = build_proposals(old, new)
        rename = next(p for p in built["proposals"] if p["type"] == "rename")
        result = apply_merge(old, new, [rename["id"]], data_dir=self.tmp / "data")
        self.assertTrue(result["ok"])
        self.assertTrue((old / "images" / "banner.png").exists())
        self.assertFalse((old / "images" / "hero-banner.png").exists())

    def test_apply_is_idempotent_for_same_proposal(self):
        old = self.copy_sample("old")
        new = self.copy_sample("new", SAMPLE_NEW)
        built = build_proposals(old, new)
        css = next(p for p in built["proposals"] if p["rel"] == "css/style.css")
        data_dir = self.tmp / "data"
        first = apply_merge(old, new, [css["id"]], data_dir=data_dir)
        content_after_first = (old / "css" / "style.css").read_text(encoding="utf-8")
        second = apply_merge(old, new, [css["id"]], data_dir=data_dir)
        content_after_second = (old / "css" / "style.css").read_text(encoding="utf-8")
        self.assertTrue(first["ok"] and second["ok"])
        self.assertEqual(content_after_first.count(MARKER_START), 1)
        self.assertEqual(content_after_second.count(MARKER_START), 1)


if __name__ == "__main__":
    unittest.main()
