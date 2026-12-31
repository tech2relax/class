import tempfile
import unittest

import app

from .helpers import SAMPLE, SAMPLE_NEW


class AppTests(unittest.TestCase):
    def test_version_and_resource_path(self):
        self.assertTrue(app.APP_VERSION)
        self.assertTrue(app.resource_path("ui").exists())

    def test_webview2_check_off_windows(self):
        result = app.check_webview2()
        self.assertIn("installed", result)

    def test_api_info(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = app.StudioAPI(tmp)
            info = api.app_info()
            self.assertTrue(info["ok"])
            self.assertEqual(info["name"], app.APP_NAME)
            projects = api.projects_list()
            self.assertTrue(projects["ok"])
            self.assertEqual(projects["projects"], [])

    def test_api_scan_compare_side_by_side(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = app.StudioAPI(tmp)
            scan = api.scan(str(SAMPLE))
            self.assertTrue(scan["ok"])
            self.assertEqual(scan["entry"], "index.html")
            compared = api.compare(str(SAMPLE), str(SAMPLE_NEW))
            self.assertTrue(compared["ok"])
            self.assertGreater(compared["summary"]["modified"], 0)
            side = api.side_by_side(str(SAMPLE), "index.html", str(SAMPLE_NEW), "index.html")
            self.assertTrue(side["ok"])
            self.assertGreater(len(side["diff"]), 0)

    def test_api_security_and_pwa(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = app.StudioAPI(tmp)
            sec = api.security_inspect(str(SAMPLE))
            self.assertTrue(sec["ok"])
            self.assertGreater(sec["summary"]["secrets"], 0)
            pwa = api.pwa_inspect(str(SAMPLE))
            self.assertTrue(pwa["ok"])
            self.assertEqual(pwa["manifest"], "manifest.json")

    def test_api_merge_and_backup(self):
        import pathlib
        import shutil

        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = pathlib.Path(tmp)
            api = app.StudioAPI(tmp_p / "data")
            old = tmp_p / "old"
            new = tmp_p / "new"
            shutil.copytree(SAMPLE, old)
            shutil.copytree(SAMPLE_NEW, new)
            proposals = api.merge_proposals(str(old), str(new))
            self.assertTrue(proposals["ok"])
            index = next(p for p in proposals["proposals"] if p["rel"] == "index.html")
            backup = api.backup_create(str(old), "api-test")
            self.assertTrue(backup["ok"])
            result = api.merge_apply(str(old), str(new), [index["id"]], None, True, "api-test")
            self.assertTrue(result["ok"])
            self.assertTrue(result["verified"])
            self.assertIn("Sample Site New", (old / "index.html").read_text(encoding="utf-8"))
            self.assertFalse((old / "blog.html").exists())


if __name__ == "__main__":
    unittest.main()
