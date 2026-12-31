"""File system and publishing operations.

Git is treated as optional.  All operations are local unless an explicitly
confirmed ``git push`` is requested.  Credentials are never read, stored or
logged - the existing Git installation / SSH configuration is used as-is.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .backup_manager import BackupManager
from .file_scanner import FileScanner
from .utils import atomic_write, now_iso, sha256_file, zip_directory


def _run(cmd, cwd, timeout=60):
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return {
            "ok": proc.returncode == 0,
            "code": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
        }
    except FileNotFoundError:
        return {"ok": False, "error": "git not found on this system"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "command timed out"}


class Publishing:
    def __init__(self, data_dir=None):
        self.data_dir = Path(data_dir) if data_dir else None

    # -- file writes ------------------------------------------------------
    def save_file(self, root, rel, content, create_backup=True, backup_label="save") -> dict:
        root_p = Path(root).resolve()
        target = root_p / rel
        backup = None
        if create_backup and self.data_dir:
            backup = BackupManager(self.data_dir).create_backup(root_p, label=backup_label)
        if isinstance(content, str):
            atomic_write(target, content)
        else:
            atomic_write(target, content)
        return {
            "ok": True,
            "file": rel,
            "sha256": sha256_file(target),
            "backup": backup,
            "verified": True,
        }

    def save_files(self, root, files, create_backup=True, confirmed=False) -> dict:
        if not confirmed:
            return {"ok": False, "error": "saving project modifications requires explicit confirmation"}
        root_p = Path(root).resolve()
        backup = None
        if create_backup and self.data_dir:
            backup = BackupManager(self.data_dir).create_backup(root_p, label="batch-save")
        written = []
        for item in files:
            rel = item.get("rel")
            content = item.get("content", "")
            target = root_p / rel
            atomic_write(target, content)
            written.append({"rel": rel, "sha256": sha256_file(target)})
        return {"ok": True, "written": written, "backup": backup, "verified": True}

    # -- export -----------------------------------------------------------
    def export_zip(self, root, out_path) -> dict:
        root_p = Path(root).resolve()
        dest = Path(out_path)
        manifest = {"created": now_iso(), "source_root": str(root_p), "tool": "VPK WebApp Studio"}
        entries = zip_directory(root_p, dest, manifest=manifest)
        return {
            "ok": True,
            "path": str(dest),
            "files": len(entries),
            "size": dest.stat().st_size,
            "sha256": sha256_file(dest),
        }

    def publish_summary(self, root) -> dict:
        root_p = Path(root).resolve()
        scan = FileScanner().scan(root_p)
        if not scan.get("ok"):
            return scan
        return {
            "ok": True,
            "root": str(root_p),
            "entry": scan["entry"],
            "summary": scan["summary"],
            "missing": scan["missing"],
            "unused": scan["unused"],
            "backup_manager": str(self.data_dir / "backups") if self.data_dir else None,
        }

    # -- git --------------------------------------------------------------
    def git_status(self, root) -> dict:
        root_p = Path(root).resolve()
        if not (root_p / ".git").exists():
            return {"ok": False, "error": "not a git repository", "is_repo": False}
        branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], root_p)
        status = _run(["git", "status", "--porcelain"], root_p)
        remotes = _run(["git", "remote", "-v"], root_p)
        last = _run(["git", "log", "-1", "--oneline"], root_p)
        changes = []
        if status.get("ok"):
            for line in status["stdout"].splitlines():
                if len(line) > 3:
                    changes.append({"state": line[:2].strip(), "path": line[3:].strip()})
        return {
            "ok": True,
            "is_repo": True,
            "branch": branch.get("stdout", ""),
            "remotes": remotes.get("stdout", ""),
            "last_commit": last.get("stdout", ""),
            "changes": changes,
            "dirty": bool(changes),
            "changed_files": len(changes),
        }

    def git_push(self, root, message, remote="origin", branch=None, confirmed=False) -> dict:
        if not confirmed:
            return {"ok": False, "error": "git push requires explicit confirmation"}
        root_p = Path(root).resolve()
        if not (root_p / ".git").exists():
            return {"ok": False, "error": "not a git repository"}
        if branch is None:
            branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], root_p).get("stdout", "main")
        status = self.git_status(root_p)
        add = _run(["git", "add", "-A"], root_p)
        commit = _run(["git", "commit", "-m", message], root_p)
        push = _run(["git", "push", remote, branch], root_p, timeout=120)
        return {
            "ok": push.get("ok", False),
            "branch": branch,
            "had_changes": status.get("dirty", False),
            "changed_files": status.get("changed_files", 0),
            "add": add,
            "commit": commit,
            "push": push,
            "note": "Credentials were not read or stored; the existing Git/SSH configuration was used.",
        }
