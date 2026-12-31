"""Project profiles and persistence.

Profiles are stored as JSON in the writable VPK_Studio_Data folder.  Removing
a profile never deletes the source project on disk.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from .file_scanner import FileScanner
from .utils import atomic_write, now_iso


class ProjectManager:
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.store = self.data_dir / "projects.json"
        self.projects = self._load()

    # -- persistence ------------------------------------------------------
    def _load(self) -> list:
        if not self.store.exists():
            return []
        try:
            data = json.loads(self.store.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save(self) -> None:
        atomic_write(
            self.store,
            json.dumps(self.projects, indent=2, ensure_ascii=False),
        )

    # -- CRUD -------------------------------------------------------------
    def list_projects(self) -> list:
        return sorted(self.projects, key=lambda p: p.get("updated", ""), reverse=True)

    def get(self, project_id):
        return next((p for p in self.projects if p.get("id") == project_id), None)

    def add_project(self, path, name=None):
        p = Path(path)
        if not p.is_dir():
            return {"ok": False, "error": f"not a folder: {path}"}
        scan = FileScanner().scan(str(p))
        if not scan.get("ok"):
            return scan
        resolved = str(p.resolve())
        record = {
            "id": uuid.uuid4().hex[:12],
            "name": (name or p.name).strip() or p.name,
            "path": resolved,
            "entry": scan.get("entry"),
            "file_count": scan["summary"]["total_files"],
            "created": now_iso(),
            "updated": now_iso(),
            "settings": {
                "base_path": "",
                "language": "ml",
                "theme": "dark",
                "lan_default": False,
            },
        }
        self.projects = [x for x in self.projects if x.get("path") != resolved]
        self.projects.append(record)
        self._save()
        return {"ok": True, "project": record, "scan": scan}

    def update_project(self, project_id, changes):
        record = self.get(project_id)
        if not record:
            return {"ok": False, "error": "project not found"}
        protected = {"id", "path", "created"}
        for key, value in changes.items():
            if key in protected:
                continue
            if key == "settings" and isinstance(value, dict):
                record.setdefault("settings", {}).update(value)
            else:
                record[key] = value
        record["updated"] = now_iso()
        self._save()
        return {"ok": True, "project": record}

    def remove_project(self, project_id):
        before = len(self.projects)
        self.projects = [p for p in self.projects if p.get("id") != project_id]
        self._save()
        return {"ok": len(self.projects) < before, "removed": before - len(self.projects)}

    def refresh(self, project_id):
        record = self.get(project_id)
        if not record:
            return {"ok": False, "error": "project not found"}
        scan = FileScanner().scan(record["path"])
        if scan.get("ok"):
            record["entry"] = scan.get("entry")
            record["file_count"] = scan["summary"]["total_files"]
            record["updated"] = now_iso()
            self._save()
        return {"ok": scan.get("ok", False), "scan": scan}
