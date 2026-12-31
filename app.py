#!/usr/bin/env python3
"""VPK WebApp Studio & Batch Publisher - Windows portable desktop entry point.

Run from source:
    python app.py

Build the portable executable with build_portable_exe.bat (Windows) or the
GitHub Actions workflow in .github/workflows/build-windows-exe.yml.
"""
from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from pathlib import Path

APP_NAME = "VPK WebApp Studio & Batch Publisher"
APP_VERSION = "1.0.0"


# ---------------------------------------------------------------------------
# Resource + data paths (PyInstaller-safe)
# ---------------------------------------------------------------------------
def resource_path(rel: str = "") -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / rel
    return Path(__file__).resolve().parent / rel


def get_data_dir() -> Path:
    """Writable VPK_Studio_Data folder beside the executable, then fallbacks."""
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "VPK_Studio_Data")
    candidates.append(Path(__file__).resolve().parent / "VPK_Studio_Data")
    candidates.append(Path.home() / "VPK_Studio_Data")
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write_test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return candidate
        except Exception:
            continue
    raise RuntimeError("Could not find a writable VPK_Studio_Data folder")


# ---------------------------------------------------------------------------
# WebView2 runtime check
# ---------------------------------------------------------------------------
WEBVIEW2_CLIENT_KEY = r"{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def check_webview2() -> dict:
    if platform.system() != "Windows":
        return {
            "installed": None,
            "supported": False,
            "note": "WebView2 check applies to Windows only.",
        }
    try:
        import winreg
    except ImportError:
        return {"installed": None, "supported": False, "note": "winreg unavailable"}
    hives = [
        winreg.HKEY_LOCAL_MACHINE,
        winreg.HKEY_CURRENT_USER,
    ]
    subpaths = [
        rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_CLIENT_KEY}",
        rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_CLIENT_KEY}",
    ]
    for hive in hives:
        for sub in subpaths:
            try:
                with winreg.OpenKey(hive, sub) as key:
                    value, _ = winreg.QueryValueEx(key, "pv")
                    if value:
                        return {
                            "installed": True,
                            "version": str(value),
                            "evergreen": True,
                            "note": "Evergreen Runtime detected.",
                        }
            except FileNotFoundError:
                continue
            except Exception:
                continue
    return {
        "installed": False,
        "evergreen": True,
        "note": (
            "Microsoft Edge WebView2 Runtime was not found. Install the Evergreen "
            "Runtime (recommended). A Fixed Version deployment is only needed for "
            "locked-down machines without internet access."
        ),
        "download": "https://developer.microsoft.com/microsoft-edge/webview2/",
    }


# ---------------------------------------------------------------------------
# Desktop API exposed to the HTML UI
# ---------------------------------------------------------------------------
class StudioAPI:
    def __init__(self, data_dir):
        from core.project_manager import ProjectManager

        self.data_dir = Path(data_dir)
        self.projects = ProjectManager(self.data_dir)

    # -- helpers ----------------------------------------------------------
    @staticmethod
    def _guard(func, *args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as exc:  # never let a backend error crash the UI
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def _srv(self, module_name, class_name):
        module = __import__(f"core.{module_name}", fromlist=[class_name])
        return getattr(module, class_name)

    # -- app --------------------------------------------------------------
    def app_info(self):
        return {
            "ok": True,
            "name": APP_NAME,
            "version": APP_VERSION,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "data_dir": str(self.data_dir),
            "webview2": check_webview2(),
        }

    @staticmethod
    def _dialog_kind(webview, name):
        # pywebview 5 exposes FOLDER_DIALOG / OPEN_DIALOG; 6+ exposes FileDialog.
        return getattr(webview, name, None) or getattr(
            getattr(webview, "FileDialog", None), name.split("_")[0], None
        )

    def pick_folder(self):
        try:
            import webview

            if not webview.windows:
                return {"ok": False, "error": "no window available for the folder picker"}
            kind = self._dialog_kind(webview, "FOLDER_DIALOG")
            result = webview.windows[0].create_file_dialog(kind)
            if result and len(result):
                return {"ok": True, "path": result[0]}
            return {"ok": True, "path": None}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def pick_file(self):
        try:
            import webview

            if not webview.windows:
                return {"ok": False, "error": "no window available for the file picker"}
            kind = self._dialog_kind(webview, "OPEN_DIALOG")
            result = webview.windows[0].create_file_dialog(kind)
            if result and len(result):
                return {"ok": True, "path": result[0]}
            return {"ok": True, "path": None}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_path(self, path):
        try:
            if platform.system() == "Windows":
                os.startfile(str(path))  # noqa: S606 - standard Windows opener
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # -- projects ---------------------------------------------------------
    def projects_list(self):
        return {"ok": True, "projects": self.projects.list_projects()}

    def project_add(self, path, name=""):
        return self._guard(self.projects.add_project, path, name)

    def project_remove(self, project_id):
        return self._guard(self.projects.remove_project, project_id)

    def project_update(self, project_id, changes):
        return self._guard(self.projects.update_project, project_id, changes)

    def project_refresh(self, project_id):
        return self._guard(self.projects.refresh, project_id)

    # -- scanner ----------------------------------------------------------
    def scan(self, path):
        scanner = self._srv("file_scanner", "FileScanner")()
        return self._guard(scanner.scan, path)

    # -- comparison -------------------------------------------------------
    def compare(self, old_root, new_root):
        engine = self._srv("comparison_engine", "ComparisonEngine")()
        return self._guard(engine.compare, old_root, new_root)

    def side_by_side(self, old_root, old_rel, new_root, new_rel):
        engine = self._srv("comparison_engine", "ComparisonEngine")()
        return self._guard(engine.side_by_side, old_root, old_rel, new_root, new_rel)

    # -- merge ------------------------------------------------------------
    def merge_proposals(self, old_root, new_root):
        return self._guard(self._srv("merge_engine", "build_proposals"), old_root, new_root)

    def merge_apply(self, old_root, new_root, approved_ids, dest_root=None, backup=True, label="smart-merge"):
        return self._guard(
            self._srv("merge_engine", "apply_merge"),
            old_root,
            new_root,
            approved_ids or [],
            dest_root,
            str(self.data_dir),
            bool(backup),
            label or "smart-merge",
        )

    # -- dependencies / links --------------------------------------------
    def deps_analyze(self, path, base_path=""):
        analyzer = self._srv("dependency_analyzer", "DependencyAnalyzer")(base_path)
        return self._guard(analyzer.analyze, path)

    def deps_repair(self, path, from_rel, old_target, new_target):
        analyzer = self._srv("dependency_analyzer", "DependencyAnalyzer")()
        return self._guard(analyzer.repair, path, from_rel, old_target, new_target)

    # -- security ---------------------------------------------------------
    def security_inspect(self, path):
        inspector = self._srv("security_inspector", "SecurityInspector")()
        return self._guard(inspector.inspect, path)

    def security_change(self, path, rel, old_value, new_value, approved=False):
        inspector = self._srv("security_inspector", "SecurityInspector")()
        return self._guard(inspector.apply_change, path, rel, old_value, new_value, bool(approved))

    def security_report(self, path, out_path):
        inspector = self._srv("security_inspector", "SecurityInspector")()
        return self._guard(inspector.export_report, path, out_path)

    # -- backups ----------------------------------------------------------
    def backup_create(self, path, label=""):
        return self._guard(
            lambda: {"ok": True, "path": self._srv("backup_manager", "BackupManager")(self.data_dir).create_backup(path, label)}
        )

    def backup_list(self, path):
        manager = self._srv("backup_manager", "BackupManager")(self.data_dir)
        return self._guard(lambda: {"ok": True, "backups": manager.list_backups(path)})

    def backup_verify(self, path):
        manager = self._srv("backup_manager", "BackupManager")(self.data_dir)
        return self._guard(lambda: {"ok": True, **manager.verify_backup(path)})

    def backup_restore(self, path, dest, overwrite=False):
        manager = self._srv("backup_manager", "BackupManager")(self.data_dir)
        return self._guard(manager.restore_backup, path, dest, bool(overwrite))

    def backup_export(self, path, dest):
        manager = self._srv("backup_manager", "BackupManager")(self.data_dir)
        return self._guard(manager.export_backup, path, dest)

    # -- PWA --------------------------------------------------------------
    def pwa_inspect(self, path):
        manager = self._srv("pwa_manager", "PWAManager")()
        return self._guard(manager.inspect, path)

    def pwa_plan(self, path, options):
        manager = self._srv("pwa_manager", "PWAManager")()
        return self._guard(manager.build_plan, path, options or {})

    def pwa_apply(self, path, plan, approved=False, approved_sw=False):
        manager = self._srv("pwa_manager", "PWAManager")()
        return self._guard(manager.apply, path, plan, bool(approved), bool(approved_sw))

    def pwa_icons(self, source_image, root):
        manager = self._srv("pwa_manager", "PWAManager")()
        return self._guard(manager.generate_icons, source_image, root)

    # -- branding ---------------------------------------------------------
    def branding_inject(self, path, config, approved=False):
        studio = self._srv("branding", "BrandingStudio")(self.data_dir)
        return self._guard(studio.inject, path, config or {}, bool(approved))

    def branding_icons(self, source_image, root):
        studio = self._srv("branding", "BrandingStudio")(self.data_dir)
        return self._guard(studio.generate_icons, source_image, root)

    def branding_preview(self, config):
        studio = self._srv("branding", "BrandingStudio")()
        return {"ok": True, "html": studio.preview_html(config or {})}

    def branding_replace(self, path, replacements, approved=False):
        studio = self._srv("branding", "BrandingStudio")(self.data_dir)
        return self._guard(studio.batch_replace, path, replacements or [], bool(approved))

    # -- publishing -------------------------------------------------------
    def publish_summary(self, path):
        pub = self._srv("publishing", "Publishing")(self.data_dir)
        return self._guard(pub.publish_summary, path)

    def publish_save(self, path, rel, content, confirmed=False, backup=True):
        pub = self._srv("publishing", "Publishing")(self.data_dir)
        return self._guard(pub.save_file, path, rel, content, bool(backup))

    def publish_export(self, path, out_path):
        pub = self._srv("publishing", "Publishing")(self.data_dir)
        return self._guard(pub.export_zip, path, out_path)

    def publish_git_status(self, path):
        pub = self._srv("publishing", "Publishing")(self.data_dir)
        return self._guard(pub.git_status, path)

    def publish_git_push(self, path, message, remote="origin", branch=None, confirmed=False):
        pub = self._srv("publishing", "Publishing")(self.data_dir)
        return self._guard(pub.git_push, path, message, remote, branch, bool(confirmed))

    # -- local preview server --------------------------------------------
    def server_start(self, path, port=8765, lan=False):
        from core.local_server import server

        return self._guard(server.start, path, int(port or 8765), bool(lan))

    def server_stop(self):
        from core.local_server import server

        return self._guard(server.stop)

    def server_status(self):
        from core.local_server import server

        return {"ok": True, **server.status()}

    def server_qr(self, out_path, url=None):
        from core.local_server import server

        target = url or server.url()
        if not target:
            return {"ok": False, "error": "server is not running"}
        return self._guard(server.make_qr, target, out_path)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    args = sys.argv[1:]
    if "--version" in args:
        print(APP_VERSION)
        return 0
    data_dir = get_data_dir()
    api = StudioAPI(data_dir)
    ui_path = resource_path("ui") / "studio.html"
    if not ui_path.exists():
        print(f"UI not found: {ui_path}", file=sys.stderr)
        return 1
    import webview  # imported lazily so tests/headless use never need GUI libs

    webview.create_window(
        f"{APP_NAME} v{APP_VERSION}",
        str(ui_path),
        js_api=api,
        width=1440,
        height=900,
        min_size=(1120, 720),
    )
    webview.start(debug="--debug" in args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
