import json
import unittest

from core.pwa_manager import PWAManager

from .helpers import SAMPLE, TempCaseMixin


class PWATests(TempCaseMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.manager = PWAManager()

    def test_inspect(self):
        result = self.manager.inspect(SAMPLE)
        self.assertTrue(result["ok"])
        self.assertEqual(result["manifest"], "manifest.json")
        self.assertEqual(result["service_worker"], "sw.js")
        self.assertEqual(len(result["icons"]), 2)
        self.assertTrue(all(not icon["exists"] for icon in result["icons"]))
        self.assertFalse(result["nojekyll"])
        self.assertIn("sample-v1", result["cache_versions"])

    def test_keep_plan_does_not_touch_worker(self):
        root = self.copy_sample("pwa")
        plan = self.manager.build_plan(root, {"name": "Renamed", "sw_mode": "keep"})
        keys = {p["key"] for p in plan["proposals"]}
        self.assertIn("service_worker_keep", keys)
        for p in plan["proposals"]:
            p["approved"] = True
        result = self.manager.apply(root, plan, approved=True, approved_sw=False)
        self.assertTrue(result["ok"])
        self.assertTrue((root / ".nojekyll").exists())
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], "Renamed")
        self.assertIn("short_name", manifest)  # unknown/original keys preserved
        original_sw = (SAMPLE / "sw.js").read_text(encoding="utf-8")
        self.assertEqual((root / "sw.js").read_text(encoding="utf-8"), original_sw)

    def test_replace_worker_requires_separate_approval(self):
        root = self.copy_sample("pwa")
        plan = self.manager.build_plan(
            root, {"sw_mode": "replace", "cache_version": "v2", "precache_assets": ["./", "index.html"]}
        )
        for p in plan["proposals"]:
            p["approved"] = True
        blocked = self.manager.apply(root, plan, approved=True, approved_sw=False)
        self.assertTrue(blocked["ok"])
        self.assertNotIn("service_worker", [a["key"] for a in blocked["applied"]])
        allowed = self.manager.apply(root, plan, approved=True, approved_sw=True)
        self.assertIn("service_worker", [a["key"] for a in allowed["applied"]])
        sw = (root / "sw.js").read_text(encoding="utf-8")
        self.assertIn("VPK-PWA-START", sw)
        self.assertIn("vpk-cache-v2", sw)

    def test_apply_requires_approval(self):
        root = self.copy_sample("pwa")
        plan = self.manager.build_plan(root, {})
        result = self.manager.apply(root, plan, approved=False)
        self.assertFalse(result["ok"])

    def test_icon_generation(self):
        root = self.copy_sample("pwa")
        source = root / "images" / "banner.png"
        result = self.manager.generate_icons(source, root)
        self.assertTrue(result["ok"])
        for name in ("icon-192.png", "icon-512.png", "apple-touch-icon.png"):
            self.assertTrue((root / "assets" / "icons" / name).exists())


if __name__ == "__main__":
    unittest.main()
