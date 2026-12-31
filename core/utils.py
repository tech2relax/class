"""Shared, dependency-free helpers used by every core service.

Nothing in this module touches the network.  All file writes are atomic where
it matters (temporary file in the destination directory + os.replace).
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------


def resource_path(rel: str = "") -> Path:
    """Resolve a bundled resource for both source and PyInstaller onefile."""
    import sys

    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / rel
    return Path(__file__).resolve().parent.parent / rel


def safe_join(base, rel) -> Path:
    """Join *rel* onto *base* and refuse path traversal outside *base*."""
    base_p = Path(base).resolve()
    target = (base_p / rel).resolve()
    try:
        target.relative_to(base_p)
    except ValueError as exc:  # pragma: no cover - defensive
        raise ValueError(f"unsafe path: {rel!r}") from exc
    return target


def rel_path(path, base) -> str:
    return Path(path).resolve().relative_to(Path(base).resolve()).as_posix()


def ensure_dir(path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------------------
# Hashing / reading
# ---------------------------------------------------------------------------


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def is_binary(path, sample: int = 8192) -> bool:
    try:
        with open(path, "rb") as fh:
            block = fh.read(sample)
    except OSError:
        return True
    if b"\x00" in block:
        return True
    # Heuristic: a high proportion of non-text bytes means binary.
    if not block:
        return False
    textish = sum(1 for b in block if 9 <= b <= 13 or 32 <= b <= 126 or b >= 160)
    return textish / len(block) < 0.72


def read_text_safe(path, encodings=("utf-8", "utf-8-sig", "latin-1")) -> str:
    data = Path(path).read_bytes()
    for enc in encodings:
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def atomic_write(path, data) -> None:
    """Write *data* (str or bytes) to *path* atomically."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode("utf-8")
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".vpk_tmp_")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def atomic_write_bytes(path, data: bytes) -> None:
    atomic_write(path, data)


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------


def human_size(n: int) -> str:
    step = 1024.0
    value = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < step:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= step
    return f"{value:.1f} PB"


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def timestamp_slug() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def split_ref(target: str):
    """Split a reference into (path_part, query, fragment)."""
    parts = urlsplit(target)
    path = unquote(parts.path)
    return path, parts.query, parts.fragment


def unquote_ref(target: str) -> str:
    path, _query, _frag = split_ref(target)
    return path


def looks_external(target: str) -> bool:
    return target.startswith(("http://", "https://", "//", "mailto:", "tel:", "data:", "javascript:"))


def looks_dynamic(target: str) -> bool:
    return any(ch in target for ch in ("{", "}", "*", "$", "<", ">", ":", "{{"))


def safe_name(text: str) -> str:
    keep = [c if (c.isalnum() or c in "-_.") else "_" for c in str(text)]
    name = "".join(keep).strip("._")
    return name or "project"


def deep_merge(old, new):
    """Recursively merge *new* into *old*; new scalar values win."""
    if isinstance(old, dict) and isinstance(new, dict):
        result = dict(old)
        for key, value in new.items():
            result[key] = deep_merge(old[key], value) if key in old else value
        return result
    if isinstance(old, list) and isinstance(new, list):
        return old + [item for item in new if item not in old]
    return new


def json_load_safe(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {} if default is None else default


# ---------------------------------------------------------------------------
# ZIP
# ---------------------------------------------------------------------------


def zip_directory(src, dest, manifest=None) -> list:
    """Zip *src* into *dest* and return the entry manifest.

    A ``VPK_MANIFEST.json`` member is added when *manifest* is supplied.  The
    manifest is data only; it never contains credentials.
    """
    src_p = Path(src).resolve()
    dest_p = Path(dest)
    dest_p.parent.mkdir(parents=True, exist_ok=True)
    entries = []
    with zipfile.ZipFile(dest_p, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(src_p.rglob("*")):
            if f.is_file():
                rel = f.relative_to(src_p).as_posix()
                zf.write(f, rel)
                entries.append(
                    {"path": rel, "size": f.stat().st_size, "sha256": sha256_file(f)}
                )
        if manifest is not None:
            payload = dict(manifest)
            payload["files"] = entries
            zf.writestr(
                "VPK_MANIFEST.json",
                json.dumps(payload, indent=2, ensure_ascii=False),
            )
    return entries


def verify_zip(zip_path) -> dict:
    """Verify ZIP integrity and, when present, its VPK manifest checksums."""
    zip_p = Path(zip_path)
    result = {"ok": False, "error": None, "entries": 0, "checksum_ok": None}
    if not zip_p.exists():
        result["error"] = "zip not found"
        return result
    try:
        with zipfile.ZipFile(zip_p) as zf:
            bad = zf.testzip()
            if bad:
                result["error"] = f"corrupt member: {bad}"
                return result
            names = zf.namelist()
            result["entries"] = len(names)
            if "VPK_MANIFEST.json" in names:
                manifest = json.loads(zf.read("VPK_MANIFEST.json").decode("utf-8"))
                root = zip_p.parent
                checked = 0
                for item in manifest.get("files", []):
                    member = item.get("path")
                    if member in names:
                        data = zf.read(member)
                        if sha256_bytes(data) != item.get("sha256"):
                            result["error"] = f"checksum mismatch: {member}"
                            return result
                        checked += 1
                result["checksum_ok"] = checked
    except Exception as exc:  # pragma: no cover - defensive
        result["error"] = str(exc)
        return result
    result["ok"] = True
    return result
