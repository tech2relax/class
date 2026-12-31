import unittest

from core.backup_manager import BackupManager
from core.dependency_analyzer import DependencyAnalyzer
from core.file_scanner import FileScanner
from core.publishing import Publishing
from core.utils import verify_zip

from .helpers import SAMPLE, TempCaseMixin


class UnicodePathTests(TempCaseMixin, unittest.TestCase):
    def test_scanner_handles_malayalam_filename(self):
        result = FileScanner().scan(SAMPLE)
        rels = {f["rel"] for f in result["files"]}
        self.assertIn("മലയാളം.html", rels)

    def test_zip_preserves_unicode(self):
        out = self.tmp / "unicode.zip"
        result = Publishing(self.tmp / "data").export_zip(SAMPLE, out)
        self.assertTrue(result["ok"])
        import zipfile

        with zipfile.ZipFile(out) as zf:
            names = zf.namelist()
        self.assertIn("മലയാളം.html", names)
        self.assertTrue(verify_zip(out)["ok"])

    def test_backup_restore_preserves_unicode(self):
        manager = BackupManager(self.tmp / "data")
        path = manager.create_backup(SAMPLE, label="unicode")
        dest = self.tmp / "restored"
        result = manager.restore_backup(path, dest)
        self.assertTrue(result["ok"])
        self.assertTrue((dest / "മലയാളം.html").exists())

    def test_dependency_resolves_unicode_link(self):
        root = self.copy_sample("uni")
        (root / "index.html").write_text(
            '<a href="മലയാളം.html">ml</a>', encoding="utf-8"
        )
        result = DependencyAnalyzer().analyze(root)
        edge = next(e for e in result["edges"] if e["to"] == "മലയാളം.html")
        self.assertEqual(edge["status"], "ok")
        self.assertEqual(edge["resolved"], "മലയാളം.html")

    def test_windows_style_separators_in_refs(self):
        root = self.copy_sample("win")
        (root / "index.html").write_text(
            '<a href=".\\about.html">x</a>', encoding="utf-8"
        )
        result = DependencyAnalyzer().analyze(root)
        edge = next(e for e in result["edges"] if "about.html" in e["to"])
        self.assertEqual(edge["status"], "ok")


if __name__ == "__main__":
    unittest.main()
