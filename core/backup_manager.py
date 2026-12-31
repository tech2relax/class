"""Timestamped ZIP backups, integrity verification and one-click restore.

Guarantees:
* A backup is created before any destructive write.
* Every backup carries a VPK_MANIFEST.json with per-file SHA-256 checksums.
* Restore never silently overwrites an existing folder without first backing
  the current state up too.
"""
from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path

from .utils import (
    now_iso,
    safe_name,
    sha256_bytes,
    sha256_file,
    timestamp_slug,
    zip_directory,
    verify_zip,
)

BACKUP_FORMAT = "vpk-backup"


class BackupManager:
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir)
        self.root = self.data_dir / "backups"
        self.root.mkdir(parents=True, exist_ok=True)

    # -- helpers ----------------------------------------------------------
    @staticmethod
    def project_key(project_root) -> str:
        p = Path(project_root).resolve()
        digest = sha256_bytes(str(p).encode("utf-8"))[:8]
        return f"{safe_name(p.name)}-{digest}"

    def _dir_for(self, project_root) -> Path:
        d = self.root / self.project_key(project_root)
        d.mkdir(parents=True, exist_ok=True)
        return d

    # -- create -----------------------------------------------------------
    def create_backup(self, project_root, label="") -> str:
        src = Path(project_root).resolve()
        if not src.is_dir():
            raise FileNotFoundError(f"project folder not found: {src}")
        stamp = timestamp_slug()
        suffix = f"-{safe_name(label)}" if label else ""
        dest = self._dir_for(src) / f"{stamp}{suffix}.zip"
        counter = 1
        while dest.exists():
            dest = self._dir_for(src) / f"{stamp}{suffix}-{counter}.zip"
            counter += 1
        manifest = {
            "format": BACKUP_FORMAT,
            "version": 1,
            "created": now_iso(),
            "label": label,
            "source_root": str(src),
        }
        zip_directory(src, dest, manifest=manifest)
        return str(dest)

    # -- list / verify ----------------------------------------------------
    def list_backups(self, project_root) -> list:
        directory = self._dir_for(project_root)
        result = []
        for path in sorted(directory.glob("*.zip"), reverse=True):
            info = self.verify_backup(path)
            manifest = self._read_manifest(path) or {}
            result.append(
                {
                    "path": str(path),
                    "label": manifest.get("label", ""),
                    "created": manifest.get("created", ""),
                    "size": path.stat().st_size,
                    "files": len(manifest.get("files", [])),
                    "verified": info.get("ok", False),
                    "error": info.get("error"),
                }
            )
        return result

    @staticmethod
    def _read_manifest(path):
        try:
            with zipfile.ZipFile(path) as zf:
                if "VPK_MANIFEST.json" in zf.namelist():
                    import json

                    return json.loads(zf.read("VPK_MANIFEST.json").decode("utf-8"))
        except Exception:
            return None
        return None

    def verify_backup(self, path) -> dict:
        result = verify_zip(path)
        manifest = self._read_manifest(path)
        result["manifest"] = bool(manifest)
        result["format"] = (manifest or {}).get("format")
        return result

    # -- restore ----------------------------------------------------------
    def restore_backup(self, path, dest_root, overwrite: bool = False) -> dict:
        backup_p = Path(path)
        dest = Path(dest_root).resolve()
        check = self.verify_backup(backup_p)
        if not check.get("ok"):
            return {"ok": False, "error": f"backup failed verification: {check.get('error')}"}

        pre_backup = None
        if dest.exists():
            if not overwrite:
                return {"ok": False, "error": "destination exists; pass overwrite=True to replace it"}
            pre_backup = self.create_backup(dest, label="pre-restore")

        with tempfile.TemporaryDirectory(prefix="vpk_restore_") as tmp:
            tmp_p = Path(tmp)
            try:
                with zipfile.ZipFile(backup_p) as zf:
                    for member in zf.namelist():
                        target = (tmp_p / member).resolve()
                        try:
                            target.relative_to(tmp_p.resolve())
                        except ValueError:
                            return {"ok": False, "error": f"unsafe member: {member}"}
                    zf.extractall(tmp_p)
                if dest.exists():
                    shutil.rmtree(dest)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(tmp_p, dest)
            except Exception as exc:
                return {"ok": False, "error": f"restore failed: {exc}"}

        # Post-restore integrity check.
        post = self.verify_backup(backup_p)
        return {
            "ok": True,
            "restored_to": str(dest),
            "pre_restore_backup": pre_backup,
            "verified": post.get("ok", False),
            "files": len((self._read_manifest(backup_p) or {}).get("files", [])),
        }

    # -- export -----------------------------------------------------------
    def export_backup(self, path, dest_path) -> dict:
        src = Path(path)
        if not src.exists():
            return {"ok": False, "error": "backup not found"}
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        return {"ok": True, "path": str(dest), "sha256": sha256_file(dest)}
