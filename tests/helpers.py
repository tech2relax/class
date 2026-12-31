"""Shared test helpers."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

SAMPLE = Path(__file__).resolve().parent / "sample_projects" / "sample_site"
SAMPLE_NEW = Path(__file__).resolve().parent / "sample_projects" / "sample_new"


class TempCaseMixin:
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="vpk_test_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def copy_sample(self, name="old", src=SAMPLE) -> Path:
        dest = self.tmp / name
        shutil.copytree(src, dest)
        return dest

    def write(self, root: Path, rel: str, text: str) -> Path:
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path
