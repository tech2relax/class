"""Old vs New comparison engine.

Supports well beyond 50 files (no low hard-coded limit), detects modified /
unchanged / new / missing / renamed files, compares binary assets by hash and
provides side-by-side text views.  Unmatched old files are always reported as
"keep unchanged" and are never deleted by the merge engine.
"""
from __future__ import annotations

import difflib
from pathlib import Path

from .file_scanner import SKIP_DIRS, _category
from .utils import human_size, is_binary, read_text_safe, sha256_file


def _index(root: Path) -> dict:
    index = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if any(part in SKIP_DIRS for part in rel.split("/")[:-1]):
            continue
        try:
            index[rel] = {
                "rel": rel,
                "size": path.stat().st_size,
                "sha256": sha256_file(path),
                "binary": is_binary(path),
                "category": _category(path),
            }
        except OSError:
            continue
    return index


def _similarity(a: str, b: str) -> float:
    a_name = Path(a).name.lower()
    b_name = Path(b).name.lower()
    base = difflib.SequenceMatcher(None, a_name, b_name).ratio()
    path = difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()
    return max(base, path * 0.9)


class ComparisonEngine:
    def compare(self, old_root, new_root, rename_threshold: float = 0.55) -> dict:
        old_p = Path(old_root).resolve()
        new_p = Path(new_root).resolve()
        if not old_p.is_dir() or not new_p.is_dir():
            return {"ok": False, "error": "both old and new must be folders"}

        old = _index(old_p)
        new = _index(new_p)
        old_rels = set(old)
        new_rels = set(new)

        matched = []
        for rel in sorted(old_rels & new_rels):
            o, n = old[rel], new[rel]
            status = "unchanged" if o["sha256"] == n["sha256"] else "modified"
            matched.append(
                {
                    "rel": rel,
                    "status": status,
                    "category": o["category"],
                    "old_size": o["size"],
                    "new_size": n["size"],
                    "old_sha256": o["sha256"],
                    "new_sha256": n["sha256"],
                    "binary": o["binary"] and n["binary"],
                }
            )

        new_only = sorted(new_rels - old_rels)
        old_only = sorted(old_rels - new_rels)

        # Rename detection: greedy best-match pairing among leftovers.
        renamed = []
        used_new = set()
        used_old = set()
        for o_rel in old_only:
            best = None
            best_score = 0.0
            for n_rel in new_only:
                if n_rel in used_new:
                    continue
                score = _similarity(o_rel, n_rel)
                if old[o_rel]["sha256"] == new[n_rel]["sha256"]:
                    score = max(score, 0.99)
                if score > best_score:
                    best_score = score
                    best = n_rel
            if best is not None and best_score >= rename_threshold:
                renamed.append(
                    {
                        "old_rel": o_rel,
                        "new_rel": best,
                        "score": round(best_score, 3),
                        "hash_equal": old[o_rel]["sha256"] == new[best]["sha256"],
                    }
                )
                used_old.add(o_rel)
                used_new.add(best)

        new_files = [
            {"rel": rel, "size": new[rel]["size"], "binary": new[rel]["binary"], "category": new[rel]["category"]}
            for rel in new_only
            if rel not in used_new
        ]
        missing = [
            {"rel": rel, "size": old[rel]["size"], "binary": old[rel]["binary"], "category": old[rel]["category"]}
            for rel in old_only
            if rel not in used_old
        ]

        modified = [m for m in matched if m["status"] == "modified"]
        unchanged = [m for m in matched if m["status"] == "unchanged"]

        summary = {
            "total_old": len(old),
            "total_new": len(new),
            "matched": len(matched),
            "modified": len(modified),
            "unchanged": len(unchanged),
            "new_files": len(new_files),
            "missing": len(missing),
            "renamed": len(renamed),
            "old_size": sum(v["size"] for v in old.values()),
            "new_size": sum(v["size"] for v in new.values()),
        }
        return {
            "ok": True,
            "old_root": str(old_p),
            "new_root": str(new_p),
            "summary": summary,
            "matched": matched,
            "modified": modified,
            "unchanged": unchanged,
            "new_files": new_files,
            "missing": missing,
            "renamed": renamed,
            "visual_summary": self._visual_summary(old, new),
        }

    @staticmethod
    def _visual_summary(old: dict, new: dict) -> dict:
        cats = sorted({v["category"] for v in list(old.values()) + list(new.values())})
        return {
            cat: {
                "old": sum(1 for v in old.values() if v["category"] == cat),
                "new": sum(1 for v in new.values() if v["category"] == cat),
            }
            for cat in cats
        }

    def side_by_side(self, old_root, old_rel, new_root, new_rel) -> dict:
        old_p = Path(old_root) / old_rel
        new_p = Path(new_root) / new_rel
        result = {
            "ok": True,
            "old_rel": old_rel,
            "new_rel": new_rel,
            "old_text": None,
            "new_text": None,
            "binary": False,
            "diff": [],
        }
        if not old_p.exists() and not new_p.exists():
            result["ok"] = False
            result["error"] = "file(s) missing"
            return result
        if (old_p.exists() and is_binary(old_p)) or (new_p.exists() and is_binary(new_p)):
            result["binary"] = True
            result["old_text"] = human_size(old_p.stat().st_size) if old_p.exists() else None
            result["new_text"] = human_size(new_p.stat().st_size) if new_p.exists() else None
            return result
        old_text = read_text_safe(old_p) if old_p.exists() else ""
        new_text = read_text_safe(new_p) if new_p.exists() else ""
        result["old_text"] = old_text
        result["new_text"] = new_text
        diff = list(
            difflib.unified_diff(
                old_text.splitlines(),
                new_text.splitlines(),
                fromfile=f"old/{old_rel}",
                tofile=f"new/{new_rel}",
                lineterm="",
            )
        )
        result["diff"] = diff
        return result
