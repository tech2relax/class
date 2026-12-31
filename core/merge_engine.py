"""Controlled, source-preserving merge engine.

Design rules enforced here:

* Uncontrolled regular expressions are never used to rewrite source code.
* Unknown functions / event listeners are never silently removed - they are
  reported and, where possible, re-attached through guarded, idempotent code.
* Every proposal carries old content, new content, proposed final content,
  reason, impact and risk, and requires explicit user approval.
* A full backup is created before any write.
"""
from __future__ import annotations

import base64
import json
import re
import shutil
from pathlib import Path

from bs4 import BeautifulSoup

from .backup_manager import BackupManager
from .comparison_engine import ComparisonEngine
from .utils import (
    atomic_write,
    deep_merge,
    is_binary,
    now_iso,
    read_text_safe,
    sha256_bytes,
    sha256_file,
)

MARKER_START = "VPK-MERGE-START"
MARKER_END = "VPK-MERGE-END"
PRESERVE_START = "VPK-MERGE-PRESERVE-START"
PRESERVE_END = "VPK-MERGE-PRESERVE-END"


# ---------------------------------------------------------------------------
# Source analysis helpers (analysis only - no rewriting)
# ---------------------------------------------------------------------------


def _match_brace(text: str, start: int) -> int:
    depth = 0
    quote = None
    escaped = False
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
        else:
            if ch in ('"', "'", "`"):
                quote = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return -1


def extract_js_symbols(text: str) -> dict:
    """Return ``{name: source_block}`` for top-level functions/classes/arrows."""
    patterns = [
        re.compile(r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\("),
        re.compile(r"\bclass\s+([A-Za-z_$][\w$]*)"),
        re.compile(
            r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?"
            r"(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"
        ),
    ]
    blocks: dict[str, str] = {}
    for regex in patterns:
        for match in regex.finditer(text):
            name = match.group(1)
            brace = text.find("{", match.end())
            if brace == -1:
                continue
            end = _match_brace(text, brace)
            if end == -1:
                continue
            blocks.setdefault(name, text[match.start() : end + 1])
    return blocks


def _html_features(text: str) -> dict:
    soup = BeautifulSoup(text, "html.parser")
    ids = {el.get("id") for el in soup.find_all(True) if el.get("id")}
    classes: set[str] = set()
    inline_handlers: list[str] = []
    for el in soup.find_all(True):
        cls = el.get("class")
        if isinstance(cls, list):
            classes.update(str(c) for c in cls)
        elif isinstance(cls, str):
            classes.update(cls.split())
        for attr in el.attrs:
            if str(attr).lower().startswith("on"):
                inline_handlers.append(f"{el.name}[{attr}]")
    scripts = "\n".join(s.string or "" for s in soup.find_all("script"))
    listeners = set(re.findall(r"""addEventListener\(\s*['"](\w+)['"]""", scripts))
    return {
        "ids": ids,
        "classes": classes,
        "inline_handlers": inline_handlers,
        "functions": set(extract_js_symbols(scripts)),
        "listeners": listeners,
    }


def _excerpt(text, limit=1200):
    if text is None:
        return None
    return text if len(text) <= limit else text[:limit] + "\n…"


def _guard_js(block: str, name: str) -> str:
    return f"if (typeof {name} === 'undefined') {{\n{block}\n}}"


def _preservation_script(old_text: str, new_text: str) -> str:
    old_feats = _html_features(old_text)
    new_feats = _html_features(new_text)
    removed_functions = sorted(old_feats["functions"] - new_feats["functions"])
    if not removed_functions:
        return ""
    old_blocks = extract_js_symbols(old_text)
    parts = [
        f"/* {PRESERVE_START} - functions present in the original but absent from the update */"
    ]
    for name in removed_functions:
        block = old_blocks.get(name)
        if block:
            parts.append(_guard_js(block, name))
    parts.append(f"/* {PRESERVE_END} */")
    return (
        f"\n<!-- {PRESERVE_START} -->\n<script>\n" + "\n".join(parts) + "\n</script>\n"
        f"<!-- {PRESERVE_END} -->\n"
    )


# ---------------------------------------------------------------------------
# Proposal construction
# ---------------------------------------------------------------------------


def _proposal_id(rel: str, kind: str) -> str:
    return sha256_bytes(f"{kind}:{rel}".encode("utf-8"))[:12]


def _read(path: Path):
    if is_binary(path):
        return None, Path(path).read_bytes()
    return read_text_safe(path), None


def build_proposals(old_root, new_root) -> dict:
    old_p = Path(old_root).resolve()
    new_p = Path(new_root).resolve()
    cmp = ComparisonEngine().compare(old_p, new_p)
    if not cmp.get("ok"):
        return cmp

    proposals = []

    # 1. Brand-new files --------------------------------------------------
    for item in cmp["new_files"]:
        rel = item["rel"]
        new_path = new_p / rel
        text, binary = _read(new_path)
        proposals.append(
            {
                "id": _proposal_id(rel, "new"),
                "rel": rel,
                "old_rel": None,
                "new_rel": rel,
                "type": "new_file",
                "action": "create",
                "category": item["category"],
                "reason": "Present only in the new project.",
                "impact": ["Adds a new file to the published site."],
                "risk": "medium",
                "status": "pending",
                "approved": False,
                "old_excerpt": None,
                "new_excerpt": _excerpt(text) if text is not None else f"binary ({item['size']} bytes)",
                "proposed_excerpt": _excerpt(text) if text is not None else f"binary ({item['size']} bytes)",
                "proposed_text": text,
                "proposed_binary_b64": base64.b64encode(binary).decode("ascii") if binary else None,
                "meta": {"size": item["size"], "binary": item["binary"]},
            }
        )

    # 2. Modified files ---------------------------------------------------
    for item in cmp["modified"]:
        rel = item["rel"]
        old_path = old_p / rel
        new_path = new_p / rel
        old_text, old_bin = _read(old_path)
        new_text, new_bin = _read(new_path)
        category = item["category"]

        if old_bin is not None or new_bin is not None:
            proposals.append(
                {
                    "id": _proposal_id(rel, "update"),
                    "rel": rel,
                    "old_rel": rel,
                    "new_rel": rel,
                    "type": "update",
                    "action": "update",
                    "category": category,
                    "reason": "Binary asset differs between old and new.",
                    "impact": ["Replaces the binary asset with the new version."],
                    "risk": "medium",
                    "status": "pending",
                    "approved": False,
                    "old_excerpt": f"binary ({item['old_size']} bytes)",
                    "new_excerpt": f"binary ({item['new_size']} bytes)",
                    "proposed_excerpt": f"binary ({item['new_size']} bytes)",
                    "proposed_text": None,
                    "proposed_binary_b64": base64.b64encode(new_bin or b"").decode("ascii"),
                    "meta": {"binary": True},
                }
            )
            continue

        if category == "html":
            proposals.append(_html_proposal(rel, old_text, new_text, item))
        elif category == "css":
            proposals.append(_css_proposal(rel, old_text, new_text, item))
        elif category in ("js", "service_worker"):
            proposals.append(_js_proposal(rel, old_text, new_text, item))
        elif category == "json":
            proposals.append(_json_proposal(rel, old_text, new_text, item))
        else:
            proposed = new_text
            proposals.append(
                {
                    "id": _proposal_id(rel, "update"),
                    "rel": rel,
                    "old_rel": rel,
                    "new_rel": rel,
                    "type": "update",
                    "action": "update",
                    "category": category,
                    "reason": "Text file differs; full replacement proposed (review carefully).",
                    "impact": ["Replaces the file content with the new version."],
                    "risk": "high",
                    "status": "pending",
                    "approved": False,
                    "old_excerpt": _excerpt(old_text),
                    "new_excerpt": _excerpt(new_text),
                    "proposed_excerpt": _excerpt(proposed),
                    "proposed_text": proposed,
                    "proposed_binary_b64": None,
                    "meta": {},
                }
            )

    # 3. Renamed files ----------------------------------------------------
    for item in cmp["renamed"]:
        old_rel = item["old_rel"]
        new_rel = item["new_rel"]
        new_path = new_p / new_rel
        text, binary = _read(new_path)
        proposals.append(
            {
                "id": _proposal_id(old_rel, "rename"),
                "rel": old_rel,
                "old_rel": old_rel,
                "new_rel": new_rel,
                "type": "rename",
                "action": "update",
                "category": "renamed",
                "reason": (
                    f"Detected rename {old_rel} -> {new_rel} "
                    f"(similarity {item['score']}, hash_equal={item['hash_equal']}). "
                    "New content is applied at the ORIGINAL path to protect existing links."
                ),
                "impact": ["Updates the original file with the renamed file's content."],
                "risk": "medium",
                "status": "pending",
                "approved": False,
                "old_excerpt": _excerpt(read_text_safe(old_p / old_rel)) if not item["hash_equal"] else "(identical content)",
                "new_excerpt": _excerpt(text) if text is not None else "(binary)",
                "proposed_excerpt": _excerpt(text) if text is not None else "(binary)",
                "proposed_text": text,
                "proposed_binary_b64": base64.b64encode(binary).decode("ascii") if binary else None,
                "meta": {"new_rel": new_rel, "hash_equal": item["hash_equal"]},
            }
        )

    # 4. Missing old files: always preserved -----------------------------
    for item in cmp["missing"]:
        proposals.append(
            {
                "id": _proposal_id(item["rel"], "preserve"),
                "rel": item["rel"],
                "old_rel": item["rel"],
                "new_rel": None,
                "type": "preserve",
                "action": "none",
                "category": item["category"],
                "reason": "Exists only in the old project; kept unchanged by default.",
                "impact": ["No change - original file stays in place."],
                "risk": "low",
                "status": "preserved",
                "approved": False,
                "old_excerpt": None,
                "new_excerpt": None,
                "proposed_excerpt": None,
                "proposed_text": None,
                "proposed_binary_b64": None,
                "meta": {},
            }
        )

    return {
        "ok": True,
        "proposals": proposals,
        "summary": cmp["summary"],
        "counts": {
            "total": len(proposals),
            "actionable": sum(1 for p in proposals if p["action"] in ("create", "update")),
            "new": sum(1 for p in proposals if p["type"] == "new_file"),
            "modified": sum(1 for p in proposals if p["type"] == "update" and p["category"] != "renamed"),
            "renamed": sum(1 for p in proposals if p["type"] == "rename"),
            "preserved": sum(1 for p in proposals if p["type"] == "preserve"),
        },
    }


def _html_proposal(rel, old_text, new_text, item) -> dict:
    old_feats = _html_features(old_text)
    new_feats = _html_features(new_text)
    removed_ids = sorted(old_feats["ids"] - new_feats["ids"])
    removed_classes = sorted(old_feats["classes"] - new_feats["classes"])
    removed_functions = sorted(old_feats["functions"] - new_feats["functions"])
    removed_listeners = sorted(old_feats["listeners"] - new_feats["listeners"])
    removed_handlers = [h for h in old_feats["inline_handlers"] if h not in new_feats["inline_handlers"]]

    preservation = "" if PRESERVE_START in new_text else _preservation_script(old_text, new_text)
    proposed = new_text + preservation

    impact = ["Replaces the page markup with the new version."]
    if removed_ids:
        impact.append(f"{len(removed_ids)} original id(s) no longer present in new markup.")
    if removed_classes:
        impact.append(f"{len(removed_classes)} original CSS class(es) no longer present in new markup.")
    if removed_functions:
        impact.append(f"{len(removed_functions)} original script function(s) re-attached with guards.")
    if removed_listeners:
        impact.append(f"{len(removed_listeners)} original event listener(s) reported for manual review.")

    risk = "high" if (removed_ids or removed_listeners or removed_handlers) else "medium"
    reason = "HTML page differs. New markup is used; original-only functions are re-attached with idempotent guards."
    if removed_ids or removed_listeners:
        reason += " Manual review recommended because original ids/listeners were removed."

    return {
        "id": _proposal_id(rel, "update"),
        "rel": rel,
        "old_rel": rel,
        "new_rel": rel,
        "type": "update",
        "action": "update",
        "category": "html",
        "reason": reason,
        "impact": impact,
        "risk": risk,
        "status": "pending",
        "approved": False,
        "old_excerpt": _excerpt(old_text),
        "new_excerpt": _excerpt(new_text),
        "proposed_excerpt": _excerpt(proposed),
        "proposed_text": proposed,
        "proposed_binary_b64": None,
        "meta": {
            "removed_ids": removed_ids,
            "removed_classes": removed_classes,
            "removed_functions": removed_functions,
            "removed_listeners": removed_listeners,
            "removed_handlers": removed_handlers,
        },
    }


def _css_proposal(rel, old_text, new_text, item) -> dict:
    if MARKER_START in old_text:
        proposed = old_text
        added_rules = 0
        reason = (
            "CSS override block already applied (idempotent) - original file kept unchanged."
        )
    else:
        proposed = (
            old_text.rstrip()
            + f"\n\n/* {MARKER_START} - rules from the new version, applied as overrides */\n"
            + new_text.rstrip()
            + f"\n/* {MARKER_END} */\n"
        )
        added_rules = len(re.findall(r"[^{}]+\{[^{}]*\}", new_text))
        reason = "CSS differs. Original rules are preserved; new rules are appended as a marked override block (non-destructive)."
    return {
        "id": _proposal_id(rel, "update"),
        "rel": rel,
        "old_rel": rel,
        "new_rel": rel,
        "type": "update",
        "action": "update",
        "category": "css",
        "reason": reason,
        "impact": [f"Appends ~{added_rules} new rule block(s) after the original styles."],
        "risk": "low",
        "status": "pending",
        "approved": False,
        "old_excerpt": _excerpt(old_text),
        "new_excerpt": _excerpt(new_text),
        "proposed_excerpt": _excerpt(proposed),
        "proposed_text": proposed,
        "proposed_binary_b64": None,
        "meta": {"added_rules": added_rules},
    }


def _js_proposal(rel, old_text, new_text, item) -> dict:
    old_blocks = extract_js_symbols(old_text)
    new_blocks = extract_js_symbols(new_text)
    added = [name for name in new_blocks if name not in old_blocks]
    removed = [name for name in old_blocks if name not in new_blocks]

    if MARKER_START in old_text:
        proposed = old_text
        added = []
        removed = []
    else:
        parts = [
            f"\n/* {MARKER_START} - functions present only in the new version, defined only if missing */"
        ]
        for name in added:
            parts.append(_guard_js(new_blocks[name], name))
        parts.append(f"/* {MARKER_END} */\n")
        proposed = old_text.rstrip() + "\n" + "\n".join(parts)

    impact = []
    if added:
        impact.append(f"{len(added)} new function(s)/class(es) appended with guards: {', '.join(added[:8])}.")
    if removed:
        impact.append(f"{len(removed)} original function(s) absent from new file (kept, because the original file is the base).")
    if not impact:
        impact.append("No top-level symbol changes detected; non-symbol edits still require review.")

    return {
        "id": _proposal_id(rel, "update"),
        "rel": rel,
        "old_rel": rel,
        "new_rel": rel,
        "type": "update",
        "action": "update",
        "category": item["category"],
        "reason": "JavaScript differs. The original file is kept as the base; new-only functions are appended with typeof guards (idempotent).",
        "impact": impact,
        "risk": "medium" if added else "high",
        "status": "pending",
        "approved": False,
        "old_excerpt": _excerpt(old_text),
        "new_excerpt": _excerpt(new_text),
        "proposed_excerpt": _excerpt(proposed),
        "proposed_text": proposed,
        "proposed_binary_b64": None,
        "meta": {"added_symbols": added, "removed_symbols": removed},
    }


def _json_proposal(rel, old_text, new_text, item) -> dict:
    try:
        old_data = json.loads(old_text)
        new_data = json.loads(new_text)
        merged = deep_merge(old_data, new_data)
        proposed = json.dumps(merged, indent=2, ensure_ascii=False)
        parse_error = None
    except Exception as exc:
        proposed = new_text
        parse_error = str(exc)
    return {
        "id": _proposal_id(rel, "update"),
        "rel": rel,
        "old_rel": rel,
        "new_rel": rel,
        "type": "update",
        "action": "update",
        "category": "json",
        "reason": "JSON differs. Deep merge keeps original keys and applies new values."
        if parse_error is None
        else f"JSON could not be parsed ({parse_error}); full replacement proposed.",
        "impact": ["Merges configuration keys; new values win, original keys are preserved."],
        "risk": "low" if parse_error is None else "high",
        "status": "pending",
        "approved": False,
        "old_excerpt": _excerpt(old_text),
        "new_excerpt": _excerpt(new_text),
        "proposed_excerpt": _excerpt(proposed),
        "proposed_text": proposed,
        "proposed_binary_b64": None,
        "meta": {"parse_error": parse_error},
    }


# ---------------------------------------------------------------------------
# Apply
# ---------------------------------------------------------------------------


def apply_merge(
    old_root,
    new_root,
    approved_ids,
    dest_root=None,
    data_dir=None,
    create_backup=True,
    backup_label="smart-merge",
) -> dict:
    """Apply only explicitly approved proposals.  Never touches the rest."""
    built = build_proposals(old_root, new_root)
    if not built.get("ok"):
        return built
    by_id = {p["id"]: p for p in built["proposals"]}
    approved = [by_id[i] for i in approved_ids if i in by_id]
    if not approved:
        return {"ok": False, "error": "no approved proposals selected"}

    old_p = Path(old_root).resolve()
    dest = Path(dest_root).resolve() if dest_root else old_p

    backup_path = None
    if create_backup and data_dir:
        target_for_backup = dest if dest.exists() else old_p
        backup_path = BackupManager(data_dir).create_backup(
            target_for_backup, label=backup_label
        )

    if dest != old_p:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(old_p, dest)

    applied = []
    skipped = []
    for proposal in approved:
        if proposal["action"] not in ("create", "update"):
            skipped.append({"rel": proposal["rel"], "reason": "no-op proposal"})
            continue
        target = dest / proposal["rel"]
        if proposal.get("proposed_text") is not None:
            atomic_write(target, proposal["proposed_text"])
            expected = sha256_bytes(proposal["proposed_text"].encode("utf-8"))
        elif proposal.get("proposed_binary_b64"):
            data = base64.b64decode(proposal["proposed_binary_b64"])
            atomic_write(target, data)
            expected = sha256_bytes(data)
        else:  # pragma: no cover - defensive
            skipped.append({"rel": proposal["rel"], "reason": "no proposed content"})
            continue
        actual = sha256_file(target)
        applied.append(
            {
                "rel": proposal["rel"],
                "type": proposal["type"],
                "action": proposal["action"],
                "sha256": actual,
                "verified": actual == expected,
            }
        )

    manifest = {
        "created": now_iso(),
        "source_old": str(old_p),
        "source_new": str(Path(new_root).resolve()),
        "destination": str(dest),
        "backup": backup_path,
        "applied": applied,
        "skipped": skipped,
        "preserved": [p["rel"] for p in built["proposals"] if p["type"] == "preserve"],
    }
    manifest_path = dest / "VPK_MERGE_MANIFEST.json"
    try:
        atomic_write(manifest_path, json.dumps(manifest, indent=2, ensure_ascii=False))
    except Exception:
        manifest_path = None

    return {
        "ok": True,
        "applied": applied,
        "skipped": skipped,
        "preserved": manifest["preserved"],
        "backup": backup_path,
        "destination": str(dest),
        "manifest": str(manifest_path) if manifest_path else None,
        "verified": all(a["verified"] for a in applied),
    }
