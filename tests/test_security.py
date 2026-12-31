import json
import unittest

from core.security_inspector import SecurityInspector

from .helpers import SAMPLE, TempCaseMixin


class SecurityTests(TempCaseMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.inspector = SecurityInspector()

    def test_detects_families(self):
        report = self.inspector.inspect(SAMPLE)
        self.assertTrue(report["ok"])
        kinds = {f["kind"] for f in report["findings"]}
        for expected in (
            "supabase_url",
            "supabase_anon",
            "supabase_service",
            "supabase_jwt",
            "supabase_publishable",
            "supabase_secret",
            "firebase",
            "gas",
            "custom_api",
        ):
            self.assertIn(expected, kinds)
        self.assertGreaterEqual(report["summary"]["secrets"], 3)
        self.assertGreaterEqual(report["summary"]["public"], 3)

    def test_modern_and_legacy_supabase_keys(self):
        report = self.inspector.inspect(SAMPLE)
        labels = {(f["kind"], f["label"]) for f in report["findings"]}
        self.assertIn(("supabase_secret", "Supabase secret key (sb_secret_)"), labels)
        self.assertIn(("supabase_publishable", "Supabase publishable key (sb_publishable_)"), labels)
        jwt_roles = {
            f["label"] for f in report["findings"] if f["kind"] == "supabase_jwt"
        }
        self.assertIn("Supabase JWT (anon)", jwt_roles)
        self.assertIn("Supabase JWT (service_role)", jwt_roles)

    def test_values_are_masked(self):
        report = self.inspector.inspect(SAMPLE)
        blob = json.dumps(report)
        service = next(f for f in report["findings"] if f["kind"] == "supabase_service")
        secret = next(f for f in report["findings"] if f["kind"] == "supabase_secret")
        self.assertNotIn("service_role", service["value_masked"])
        self.assertNotIn("sb_secret_ZYXWVUTSRQPONMLKJIHGFEDCBA", blob)
        self.assertIn("service", service["label"].lower())
        self.assertTrue(secret["value_masked"].startswith("•"))

    def test_change_requires_approval(self):
        root = self.copy_sample("sec")
        result = self.inspector.apply_change(
            root, "backend/config.js", "https://abcdefgh.supabase.co", "https://other.supabase.co", approved=False
        )
        self.assertFalse(result["ok"])
        self.assertIn("approval", result["error"])

    def test_approved_change_is_written(self):
        root = self.copy_sample("sec")
        result = self.inspector.apply_change(
            root, "backend/config.js", "https://abcdefgh.supabase.co", "https://other.supabase.co", approved=True
        )
        self.assertTrue(result["ok"])
        self.assertIn("https://other.supabase.co", (root / "backend" / "config.js").read_text(encoding="utf-8"))

    def test_export_report_is_local(self):
        out = self.tmp / "report.json"
        result = self.inspector.export_report(SAMPLE, out)
        self.assertTrue(result["ok"])
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertTrue(data["ok"])
        self.assertIn("Offline scan only", data["offline_note"])


if __name__ == "__main__":
    unittest.main()
