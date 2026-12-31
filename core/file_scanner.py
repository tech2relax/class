"""Recursive, read-only project inventory.

The scanner never deletes, moves or rewrites anything.  It records the full
relative structure, detects the entry point and produces a first-pass list of
missing / unused resources.
"""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup

from .utils import is_binary, read_text_safe, sha256_file

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "VPK_Studio_Data",
    ".idea",
    ".vscode",
}

CATEGORY_BY_EXT = {
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".js": "js",
    ".mjs": "js",
    ".json": "json",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".gif": "image",
    ".svg": "image",
    ".webp": "image",
    ".ico": "image",
    ".bmp": "image",
    ".avif": "image",
    ".woff": "font",
    ".woff2": "font",
    ".ttf": "font",
    ".otf": "font",
    ".eot": "font",
    ".webmanifest": "manifest",
}

MANIFEST_NAMES = {"manifest.json", "site.webmanifest", "manifest.webmanifest", "appmanifest.json"}
SERVICE_WORKER_NAMES = {
    "sw.js",
    "service-worker.js",
    "serviceworker.js",
    "service_worker.js",
    "workbox.js",
}
ENTRY_NAMES = ["index.html", "index.htm", "home.html", "main.html", "default.html"]

_REF_ATTRS = ("href", "src", "data-src", "poster", "action", "data-url", "data-href")
_CSS_URL_RE = re.compile(r"""url\(\s*['"]?([^'")]+)['"]?\s*\)""", re.I)
_CSS_IMPORT_RE = re.compile(r"""@import\s+(?:url\(\s*)?['"]([^'"]+)['"]""", re.I)
_JS_IMPORT_RE = re.compile(r"""(?:import|export)[^'"]*from\s*['"]([^'"]+)['"]""")
_JS_REQUIRE_RE = re.compile(r"""require\(\s*['"]([^'"]+)['"]\s*\)""")
_JS_FETCH_RE = re.compile(r"""(?:fetch|axios\.(?:get|post|put|delete|patch)|navigator\.serviceWorker\.register)\(\s*['"`]([^'"`]+)['"`]""")
_JS_CONST_URL_RE = re.compile(r"""(?:const|let|var)\s+[A-Za-z0-9_$]+\s*=\s*['"`](https?://[^'"`]+)['"`]""")


def _category(path: Path) -> str:
    name = path.name.lower()
    if name in MANIFEST_NAMES:
        return "manifest"
    if name in SERVICE_WORKER_NAMES or name.startswith("workbox-") or "sw." in name and name.endswith(".js"):
        if name in SERVICE_WORKER_NAMES or name.startswith("workbox-"):
            return "service_worker"
    return CATEGORY_BY_EXT.get(path.suffix.lower(), "other")


def _classify_target(target: str) -> str:
    low = target.lower()
    if low.startswith(("http://", "https://", "//", "mailto:", "tel:", "data:", "javascript:")):
        return "external"
    path = low.split("#")[0].split("?")[0]
    if path.endswith((".html", ".htm")):
        return "html"
    if path.endswith(".css"):
        return "css"
    if path.endswith((".js", ".mjs")):
        return "js"
    if path.endswith((".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".avif")):
        return "image"
    if path.endswith((".woff", ".woff2", ".ttf", ".otf", ".eot")):
        return "font"
    if path.endswith(".json") or path.endswith(".webmanifest"):
        return "json"
    return "other"


def _extract_refs(path: Path, category: str) -> list:
    refs = []
    text = ""
    try:
        text = read_text_safe(path)
    except Exception:
        return refs

    if category == "html":
        try:
            soup = BeautifulSoup(text, "html.parser")
            for tag in soup.find_all(True):
                for attr in _REF_ATTRS:
                    value = tag.get(attr)
                    if isinstance(value, str) and value.strip():
                        refs.append({"target": value.strip(), "kind": _classify_target(value)})
            for tag in soup.find_all("script"):
                if tag.string:
                    refs.extend(_js_refs(tag.string))
            for tag in soup.find_all("style"):
                if tag.string:
                    refs.extend(_css_refs(tag.string))
        except Exception:
            refs.extend(_regex_refs(text))
    elif category == "css":
        refs.extend(_css_refs(text))
    elif category == "js" or category == "service_worker":
        refs.extend(_js_refs(text))
    elif category == "manifest":
        refs.extend(_manifest_refs(text))
    elif category == "json":
        refs.extend(_json_refs(text))
    else:
        # Unknown text files: only catch obvious absolute/local asset paths.
        if not is_binary(path):
            refs.extend(_regex_refs(text))
    return refs


def _css_refs(text: str) -> list:
    refs = []
    for m in _CSS_URL_RE.finditer(text):
        refs.append({"target": m.group(1).strip(), "kind": _classify_target(m.group(1))})
    for m in _CSS_IMPORT_RE.finditer(text):
        refs.append({"target": m.group(1).strip(), "kind": _classify_target(m.group(1))})
    return refs


def _js_refs(text: str) -> list:
    refs = []
    for regex in (_JS_IMPORT_RE, _JS_REQUIRE_RE, _JS_FETCH_RE):
        for m in regex.finditer(text):
            refs.append({"target": m.group(1).strip(), "kind": _classify_target(m.group(1))})
    for m in _JS_CONST_URL_RE.finditer(text):
        refs.append({"target": m.group(1).strip(), "kind": "external"})
    return refs


def _manifest_refs(text: str) -> list:
    import json

    refs = []
    try:
        data = json.loads(text)
    except Exception:
        return refs
    for key in ("start_url", "scope"):
        value = data.get(key)
        if isinstance(value, str):
            refs.append({"target": value, "kind": "html" if key == "start_url" else "other"})
    icons = data.get("icons")
    if isinstance(icons, list):
        for icon in icons:
            if isinstance(icon, dict) and isinstance(icon.get("src"), str):
                refs.append({"target": icon["src"], "kind": "image"})
    return refs


def _json_refs(text: str) -> list:
    import json

    refs = []
    try:
        data = json.loads(text)
    except Exception:
        return refs

    def walk(node):
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
        elif isinstance(node, str):
            if node.startswith(("http://", "https://", "/", "./", "../")) and len(node) < 400:
                refs.append({"target": node, "kind": _classify_target(node)})

    walk(data)
    return refs


def _regex_refs(text: str) -> list:
    refs = []
    for m in re.finditer(r"""(?:src|href)\s*=\s*["']([^"']+)["']""", text, re.I):
        refs.append({"target": m.group(1).strip(), "kind": _classify_target(m.group(1))})
    return refs


def _resolve(root: Path, file_rel: str, target: str) -> dict:
    """Resolve *target* relative to *file_rel* inside *root*.

    Returns ``{status, resolved}`` where status is one of ok / missing /
    external / special / dynamic.
    """
    from .utils import looks_dynamic, looks_external, unquote_ref

    if not target or target.startswith("#"):
        return {"status": "special", "resolved": None}
    if looks_external(target):
        return {"status": "external", "resolved": None}
    path = unquote_ref(target)
    if not path:
        return {"status": "special", "resolved": None}
    if looks_dynamic(target):
        return {"status": "dynamic", "resolved": None}
    if path.startswith("/"):
        candidate = root / path.lstrip("/")
    else:
        candidate = (root / file_rel).parent / path
    try:
        resolved = candidate.resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return {"status": "missing", "resolved": None}
    if candidate.exists():
        return {"status": "ok", "resolved": resolved}
    return {"status": "missing", "resolved": None}


def _tree(files: list) -> dict:
    root = {}
    for item in files:
        parts = item["rel"].split("/")
        node = root
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = item
    return root


class FileScanner:
    """Read-only recursive inventory service."""

    def scan(self, root) -> dict:
        root_p = Path(root).resolve()
        if not root_p.is_dir():
            return {"ok": False, "error": f"not a folder: {root}"}

        files = []
        for path in sorted(root_p.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root_p).as_posix()
            top = rel.split("/")[0]
            if top in SKIP_DIRS:
                continue
            if any(part in SKIP_DIRS for part in rel.split("/")[:-1]):
                continue
            category = _category(path)
            try:
                size = path.stat().st_size
                digest = sha256_file(path)
            except OSError:
                continue
            files.append(
                {
                    "rel": rel,
                    "abs": str(path),
                    "size": size,
                    "sha256": digest,
                    "category": category,
                    "binary": is_binary(path),
                }
            )

        by_rel = {f["rel"]: f for f in files}
        entry = self._detect_entry(files)
        references = []
        for f in files:
            for ref in _extract_refs(Path(f["abs"]), f["category"]):
                info = _resolve(root_p, f["rel"], ref["target"])
                references.append(
                    {
                        "file": f["rel"],
                        "target": ref["target"],
                        "kind": ref["kind"],
                        "status": info["status"],
                        "resolved": info["resolved"],
                    }
                )

        referenced = {r["resolved"] for r in references if r["resolved"]}
        missing = [r for r in references if r["status"] == "missing"]
        unused = []
        for f in files:
            if f["rel"] == entry:
                continue
            if f["category"] in ("manifest", "service_worker", "html") and f["rel"] == entry:
                continue
            if f["rel"] not in referenced and f["category"] in (
                "image",
                "css",
                "js",
                "font",
                "json",
            ):
                unused.append(f["rel"])

        summary = {
            "total_files": len(files),
            "total_size": sum(f["size"] for f in files),
            "by_category": {
                cat: sum(1 for f in files if f["category"] == cat)
                for cat in sorted({f["category"] for f in files})
            },
        }
        return {
            "ok": True,
            "root": str(root_p),
            "entry": entry,
            "summary": summary,
            "files": files,
            "tree": _tree(files),
            "references": references,
            "missing": missing,
            "unused": unused,
        }

    @staticmethod
    def _detect_entry(files: list):
        rels = [f["rel"] for f in files]
        for name in ENTRY_NAMES:
            if name in rels:
                return name
        html_files = sorted(r for r in rels if r.lower().endswith((".html", ".htm")))
        return html_files[0] if html_files else None
