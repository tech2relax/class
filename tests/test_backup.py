import unittest

from core.backup_manager import BackupManager

from .helpers import SAMPLE, TempCaseMixin


class BackupTests(TempCaseMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.manager = BackupManager(self.tmp / "data")

    def test_create_verify_list(self):
        path = self.manager.create_backup(SAMPLE, label="test")
        self.assertTrue(path.endswith(".zip"))
        verify = self.manager.verify_backup(path)
        self.assertTrue(verify["ok"])
        self.assertTrue(verify["manifest"])
        backups = self.manager.list_backups(SAMPLE)
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0]["label"], "test")
        self.assertTrue(backups[0]["verified"])
        self.assertGreater(backups[0]["files"], 0)

    def test_restore_to_new_folder(self):
        path = self.manager.create_backup(SAMPLE, label="restore")
        dest = self.tmp / "restored"
        result = self.manager.restore_backup(path, dest)
        self.assertTrue(result["ok"])
        self.assertTrue(result["verified"])
        self.assertTrue((dest / "index.html").exists())
        self.assertEqual(
            (dest / "index.html").read_text(encoding="utf-8"),
            (SAMPLE / "index.html").read_text(encoding="utf-8"),
        )

    def test_restore_over_existing_creates_pre_backup(self):
        path = self.manager.create_backup(SAMPLE, label="rollback")
        dest = self.tmp / "existing"
        dest.mkdir()
        (dest / "keep.txt").write_text("current")
        result = self.manager.restore_backup(path, dest, overwrite=True)
        self.assertTrue(result["ok"])
        self.assertTrue(result["pre_restore_backup"])
        self.assertFalse((dest / "keep.txt").exists())
        self.assertTrue((dest / "index.html").exists())
        # the pre-restore backup is verifiable
        self.assertTrue(self.manager.verify_backup(result["pre_restore_backup"])["ok"])

    def test_restore_without_overwrite_fails(self):
        path = self.manager.create_backup(SAMPLE)
        dest = self.tmp / "exists"
        dest.mkdir()
        result = self.manager.restore_backup(path, dest, overwrite=False)
        self.assertFalse(result["ok"])

    def test_export_backup(self):
        path = self.manager.create_backup(SAMPLE, label="export")
        dest = self.tmp / "exported.zip"
        result = self.manager.export_backup(path, dest)
        self.assertTrue(result["ok"])
        self.assertTrue(dest.exists())
        self.assertTrue(self.manager.verify_backup(dest)["ok"])


if __name__ == "__main__":
    unittest.main()
