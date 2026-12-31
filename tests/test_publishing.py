import subprocess
import unittest

from core.publishing import Publishing
from core.utils import verify_zip

from .helpers import SAMPLE, TempCaseMixin


class PublishingTests(TempCaseMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.pub = Publishing(self.tmp / "data")

    def test_export_zip_integrity(self):
        out = self.tmp / "site.zip"
        result = self.pub.export_zip(SAMPLE, out)
        self.assertTrue(result["ok"])
        self.assertGreater(result["files"], 0)
        check = verify_zip(out)
        self.assertTrue(check["ok"])
        self.assertTrue(check["checksum_ok"] >= result["files"])

    def test_save_file_with_backup(self):
        root = self.copy_sample("pub")
        result = self.pub.save_file(root, "index.html", "<html>changed</html>", create_backup=True)
        self.assertTrue(result["ok"])
        self.assertTrue(result["verified"])
        self.assertTrue(result["backup"])
        self.assertEqual((root / "index.html").read_text(encoding="utf-8"), "<html>changed</html>")

    def test_save_files_requires_confirmation(self):
        root = self.copy_sample("pub")
        result = self.pub.save_files(root, [{"rel": "x.html", "content": "x"}], confirmed=False)
        self.assertFalse(result["ok"])
        confirmed = self.pub.save_files(root, [{"rel": "x.html", "content": "x"}], confirmed=True)
        self.assertTrue(confirmed["ok"])
        self.assertTrue((root / "x.html").exists())

    def test_publish_summary(self):
        summary = self.pub.publish_summary(SAMPLE)
        self.assertTrue(summary["ok"])
        self.assertEqual(summary["entry"], "index.html")
        self.assertGreater(summary["summary"]["total_files"], 0)

    def test_git_status_and_push_guard(self):
        root = self.tmp / "repo"
        root.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "T"], cwd=root, check=True)
        (root / "index.html").write_text("<html>v1</html>")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=root, check=True)
        status = self.pub.git_status(root)
        self.assertTrue(status["ok"])
        self.assertTrue(status["is_repo"])
        self.assertFalse(status["dirty"])
        (root / "index.html").write_text("<html>v2</html>")
        self.assertTrue(self.pub.git_status(root)["dirty"])
        guarded = self.pub.git_push(root, "update", confirmed=False)
        self.assertFalse(guarded["ok"])
        self.assertIn("confirmation", guarded["error"])


if __name__ == "__main__":
    unittest.main()
