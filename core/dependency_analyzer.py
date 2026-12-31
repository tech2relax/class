"""Project-wide dependency graph, link validation and user-controlled repair.

Everything runs locally.  No repository content ever leaves the machine.

Reference classes:
    html, css, js, image, font, json, manifest, service_worker, api_external,
    internal_url, dynamic
"""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup

from .file_scanner import FileScanner, _category, _extract_refs
from .utils import (
    atomic_write,
    looks_dynamic,
    looks_external,
    read_text_safe,
    unquote_ref,
)


def _line_of(text: str, needle: str) -> int:
    idx = text.find(needle)
    if idx == -1:
        return 1
    return text.count("\n", 0, idx) + 1


def _resolve(root: Path, file_rel: str, target: str, base_path: str) -> dict:
    """Resolve one reference.  Returns status + resolved rel path."""
    if not target or target.startswith("#"):
        return {"status": "special", "resolved": None}
    if looks_external(target):
        return {"status": "external", "resolved": None}
    path = unquote_ref(target)
    if not path:
        return {"status": "special", "resolved": None}
    if looks_dynamic(target):
        return {"status": "dynamic", "resolved": None}
    # Normalise Windows separators so references are understood on every host.
    path = path.replace("\\", "/")

    root_rel = None
    if path.startswith("/"):
        # Root-relative reference.  On GitHub Pages a project site lives under
        # a subpath, so honour the configured base path.
        stripped = path.lstrip("/")
        if base_path:
            bp = base_path.rstrip("/")
            if path == bp or path.startswith(bp + "/"):
                stripped = path[len(bp) :].lstrip("/")
                root_rel = stripped
            else:
                # Root-relative but not prefixed with the repository base:
                # this is a likely GitHub Pages breakage.
                return {
                    "status": "subpath_warning",
                    "resolved": None,
                    "suggested": bp + path if not path.startswith(bp) else path,
                }
        root_rel = stripped
        candidate = root / root_rel
    else:
        candidate = (root / file_rel).parent / path
        try:
            root_rel = candidate.resolve().relative_to(root.resolve()).as_posix()
        except (ValueError, OSError):
            return {"status": "missing", "resolved": None}

    if candidate.exists():
        return {"status": "ok", "resolved": root_rel}
    return {"status": "missing", "resolved": None}


class DependencyAnalyzer:
    def __init__(self, base_path: str = ""):
        self.base_path = (base_path or "").strip()

    def analyze(self, root) -> dict:
        root_p = Path(root).resolve()
        if not root_p.is_dir():
            return {"ok": False, "error": f"not a folder: {root}"}
        scan = FileScanner().scan(root_p)
        if not scan.get("ok"):
            return scan

        nodes = [
            {
                "rel": f["rel"],
                "category": f["category"],
                "size": f["size"],
                "sha256": f["sha256"],
                "binary": f["binary"],
            }
            for f in scan["files"]
        ]
        edges = []
        for f in scan["files"]:
            path = root_p / f["rel"]
            text = "" if f["binary"] else read_text_safe(path)
            for ref in _extract_refs(path, f["category"]):
                target = ref["target"]
                info = _resolve(root_p, f["rel"], target, self.base_path)
                kind = ref["kind"]
                if info["status"] == "external":
                    kind = "api_external" if "api" in target.lower() or kind == "other" else kind
                edges.append(
                    {
                        "from": f["rel"],
                        "to": target,
                        "resolved": info.get("resolved"),
                        "type": kind,
                        "status": info["status"],
                        "line": _line_of(text, target) if text else 1,
                        "suggested": info.get("suggested"),
                        "definite": info["status"] == "missing",
                    }
                )

        errors = [e for e in edges if e["status"] == "missing"]
        warnings = [e for e in edges if e["status"] in ("dynamic", "subpath_warning")]
        external = sorted({e["to"] for e in edges if e["status"] == "external"})
        internal = sorted({e["resolved"] for e in edges if e["status"] == "ok"})

        return {
            "ok": True,
            "root": str(root_p),
            "base_path": self.base_path,
            "nodes": nodes,
            "edges": edges,
            "errors": errors,
            "warnings": warnings,
            "external": external,
            "internal": internal,
            "summary": {
                "files": len(nodes),
                "references": len(edges),
                "errors": len(errors),
                "warnings": len(warnings),
                "external": len(external),
            },
        }

    # -- user-controlled repair ------------------------------------------
    def repair(self, root, from_rel: str, old_target: str, new_target: str) -> dict:
        """Replace one exact reference string in one file, atomically."""
        root_p = Path(root).resolve()
        path = root_p / from_rel
        if not path.exists():
            return {"ok": False, "error": "file not found"}
        text = read_text_safe(path)
        count = text.count(old_target)
        if count == 0:
            return {"ok": False, "error": "reference not found in file"}
        updated = text.replace(old_target, new_target)
        atomic_write(path, updated)
        return {
            "ok": True,
            "file": from_rel,
            "replacements": count,
            "old": old_target,
            "new": new_target,
        }

    def check_url(self, root, from_rel, target) -> dict:
        root_p = Path(root).resolve()
        return _resolve(root_p, from_rel, target, self.base_path)
