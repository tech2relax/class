import unittest

from core.branding import BrandingStudio

from .helpers import SAMPLE, TempCaseMixin


class BrandingTests(TempCaseMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.studio = BrandingStudio(self.tmp / "data")

    def config(self):
        return {
            "primary_color": "#123456",
            "secondary_color": "#000000",
            "accent_color": "#ffaa00",
            "font_family": "Poppins, sans-serif",
            "site_name": "Brand",
            "announcement_enabled": True,
            "announcement_text": "Sale today",
            "whatsapp_enabled": True,
            "whatsapp_number": "919876543210",
            "phone_enabled": True,
            "phone_number": "+919876543210",
            "safe_area": True,
            "pin_enabled": True,
            "pin_code": "1234",
        }

    def test_inject_requires_approval(self):
        root = self.copy_sample("brand")
        result = self.studio.inject(root, self.config(), approved=False)
        self.assertFalse(result["ok"])

    def test_injection_is_idempotent(self):
        root = self.copy_sample("brand")
        first = self.studio.inject(root, self.config(), approved=True)
        self.assertTrue(first["ok"])
        index = (root / "index.html").read_text(encoding="utf-8")
        self.assertEqual(index.count("VPK-BRANDING-CSS-START"), 1)
        self.assertEqual(index.count("VPK-BRANDING-JS-START"), 1)
        second = self.studio.inject(root, self.config(), approved=True)
        self.assertTrue(second["ok"])
        index2 = (root / "index.html").read_text(encoding="utf-8")
        self.assertEqual(index2.count("VPK-BRANDING-CSS-START"), 1)
        self.assertEqual(index2.count("VPK-BRANDING-JS-START"), 1)
        self.assertTrue((root / "vpk-branding" / "branding.css").exists())
        self.assertTrue((root / "vpk-branding" / "branding.js").exists())
        js = (root / "vpk-branding" / "branding.js").read_text(encoding="utf-8")
        self.assertIn("convenience lock", js)

    def test_batch_replace_requires_approval_and_backs_up(self):
        root = self.copy_sample("brand")
        blocked = self.studio.batch_replace(root, [{"old": "Sample Site", "new": "New"}], approved=False)
        self.assertFalse(blocked["ok"])
        result = self.studio.batch_replace(root, [{"old": "Sample Site", "new": "New Name"}], approved=True)
        self.assertTrue(result["ok"])
        self.assertTrue(result["backup"])
        self.assertIn("New Name", (root / "index.html").read_text(encoding="utf-8"))

    def test_icon_generation(self):
        root = self.copy_sample("brand")
        result = self.studio.generate_icons(root / "images" / "banner.png", root)
        self.assertTrue(result["ok"])
        for name in ("logo-192.png", "logo-512.png", "favicon-32.png", "apple-touch-icon.png"):
            self.assertTrue((root / "assets" / "branding" / name).exists())


if __name__ == "__main__":
    unittest.main()
