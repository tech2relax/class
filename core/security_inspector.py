"""Backend configuration security inspector.

Runs entirely offline.  Repository contents are never uploaded.  Detected
values are masked before they are written to any report.

Supported configuration families:
    * Supabase (legacy JWT keys and modern sb_publishable_ / sb_secret_ keys)
    * Firebase client configuration
    * Google Apps Script web-app endpoints
    * Custom API endpoints and generic secret assignments
"""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

from .utils import atomic_write, read_text_safe

JWT_RE = re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")
MODERN_PUBLISHABLE_RE = re.compile(r"sb_publishable_[A-Za-z0-9_\-]{10,}")
MODERN_SECRET_RE = re.compile(r"sb_secret_[A-Za-z0-9_\-]{10,}")
SUPABASE_URL_RE = re.compile(r"https://[a-z0-9]{5,}\.supabase\.co")
SUPABASE_ANON_RE = re.compile(
    r"(SUPABASE_ANON_KEY|SUPABASE_PUBLIC_KEY|VITE_SUPABASE_ANON_KEY|NEXT_PUBLIC_SUPABASE_ANON_KEY)"
    r"\s*[:=]\s*['\"]?([^'\"\s,;]+)"
)
SUPABASE_SERVICE_RE = re.compile(
    r"(SUPABASE_SERVICE_ROLE_KEY|SUPABASE_SECRET_KEY|SUPABASE_SERVICE_KEY|service_role)"
    r"\s*[:=]\s*['\"]?([^'\"\s,;]+)"
)
FIREBASE_CFG_RE = re.compile(r"firebaseConfig|firebaseConfig\s*=\s*\{")
FIREBASE_KEY_RE = re.compile(r"(apiKey|authDomain|projectId|appId|senderId|messagingSenderId)\s*:\s*['\"]([^'\"]+)['\"]")
GAS_RE = re.compile(r"https://script\.google\.com/macros/s/[A-Za-z0-9_\-]+/exec")
API_URL_RE = re.compile(r"https?://[^\s'\"`<>]+/api/[^\s'\"`<>]*")
PRIVATE_KEY_RE = re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")
AWS_RE = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
GENERIC_SECRET_RE = re.compile(
    r"(?i)(secret|token|password|api[_-]?key|client[_-]?secret)\s*[:=]\s*['\"]([^'\"]{8,})['\"]"
)
ENV_FILE_RE = re.compile(r"(?i)^\.env(\.\w+)?$")


def _b64url_json(segment: str):
    try:
        padding = "=" * (-len(segment) % 4)
        return json.loads(base64.urlsafe_b64decode(segment + padding))
    except Exception:
        return None


def _jwt_role(token: str) -> str:
    parts = token.split(".")
    if len(parts) != 3:
        return "unknown"
    payload = _b64url_json(parts[1])
    if isinstance(payload, dict):
        return str(payload.get("role", "unknown"))
    return "unknown"


def _mask(value: str, sensitivity: str) -> str:
    if not value:
        return ""
    if sensitivity == "secret":
        if len(value) <= 8:
            return "•" * len(value)
        return "•" * (len(value) - 4) + value[-4:]
    # public / unknown: show enough to identify, never the whole secret-ish value
    if len(value) <= 12:
        return value[:2] + "…" + value[-2:]
    return value[:12] + "…" + value[-4:]


class SecurityInspector:
    OFFLINE_NOTE = (
        "Offline scan only. No repository content was sent to any external server."
    )

    def inspect(self, root) -> dict:
        root_p = Path(root).resolve()
        if not root_p.is_dir():
            return {"ok": False, "error": f"not a folder: {root}"}
        findings = []
        scanned = 0
        for path in sorted(root_p.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root_p).as_posix()
            if any(part in (".git", "node_modules", "VPK_Studio_Data") for part in rel.split("/")[:-1]):
                continue
            if path.suffix.lower() not in (".js", ".mjs", ".json", ".html", ".htm", ".ts", ".env", ".txt", ".md", ".yml", ".yaml"):
                if not ENV_FILE_RE.match(path.name):
                    continue
            try:
                text = read_text_safe(path)
            except Exception:
                continue
            scanned += 1
            findings.extend(self._scan_text(text, rel, path.name))

        # Deduplicate identical findings.
        unique = {}
        for f in findings:
            key = (f["file"], f["line"], f["value_masked"], f["kind"])
            unique[key] = f
        findings = sorted(unique.values(), key=lambda f: (f["file"], f["line"], f["kind"]))

        secrets = [f for f in findings if f["sensitivity"] == "secret"]
        publics = [f for f in findings if f["sensitivity"] == "public"]
        unknown = [f for f in findings if f["sensitivity"] == "unknown"]
        return {
            "ok": True,
            "root": str(root_p),
            "offline_note": self.OFFLINE_NOTE,
            "findings": findings,
            "summary": {
                "files_scanned": scanned,
                "total": len(findings),
                "secrets": len(secrets),
                "public": len(publics),
                "unknown": len(unknown),
            },
        }

    # -- pattern scanning -------------------------------------------------
    def _scan_text(self, text: str, rel: str, name: str) -> list:
        out = []
        is_env = bool(ENV_FILE_RE.match(name))
        is_firebase_file = bool(FIREBASE_CFG_RE.search(text))
        seen_lines = set()

        def add(kind, label, sensitivity, value, line, recommendation):
            key = line
            finding = {
                "file": rel,
                "line": line,
                "kind": kind,
                "label": label,
                "sensitivity": sensitivity,
                "value_masked": _mask(value, sensitivity),
                "recommendation": recommendation,
            }
            out.append(finding)

        for match in PRIVATE_KEY_RE.finditer(text):
            add("private_key", "Private key block", "secret", match.group(0),
                text.count("\n", 0, match.start()) + 1,
                "Remove the private key from the repository immediately and rotate it.")
        for match in AWS_RE.finditer(text):
            add("aws_key", "AWS access key id", "secret", match.group(0),
                text.count("\n", 0, match.start()) + 1,
                "Rotate the AWS key and remove it from client-side files.")
        for match in SUPABASE_SERVICE_RE.finditer(text):
            add("supabase_service", "Supabase service-role credential", "secret", match.group(2),
                text.count("\n", 0, match.start()) + 1,
                "Service-role keys bypass Row Level Security. Never ship them to the browser.")
        for match in MODERN_SECRET_RE.finditer(text):
            add("supabase_secret", "Supabase secret key (sb_secret_)", "secret", match.group(0),
                text.count("\n", 0, match.start()) + 1,
                "Secret keys must stay on the server. Remove from client files.")
        for match in JWT_RE.finditer(text):
            role = _jwt_role(match.group(0))
            sensitivity = "secret" if role == "service_role" else ("public" if role == "anon" else "unknown")
            label = f"Supabase JWT ({role})"
            rec = (
                "Service-role JWT detected in a client file - remove it."
                if sensitivity == "secret"
                else "Anon JWT is public by design; confirm RLS policies are enabled."
            )
            add("supabase_jwt", label, sensitivity, match.group(0),
                text.count("\n", 0, match.start()) + 1, rec)
        for match in MODERN_PUBLISHABLE_RE.finditer(text):
            add("supabase_publishable", "Supabase publishable key (sb_publishable_)", "public", match.group(0),
                text.count("\n", 0, match.start()) + 1,
                "Publishable keys are safe in client code when RLS is enabled.")
        for match in SUPABASE_ANON_RE.finditer(text):
            add("supabase_anon", "Supabase anon/public key", "public", match.group(2),
                text.count("\n", 0, match.start()) + 1,
                "Public by design; verify Row Level Security before publishing.")
        for match in SUPABASE_URL_RE.finditer(text):
            add("supabase_url", "Supabase project URL", "public", match.group(0),
                text.count("\n", 0, match.start()) + 1,
                "Project URL is not secret; keep it out of shared screenshots.")
        if is_firebase_file:
            for match in FIREBASE_KEY_RE.finditer(text):
                add("firebase", f"Firebase {match.group(1)}", "public", match.group(2),
                    text.count("\n", 0, match.start()) + 1,
                    "Firebase client config is public; lock down Firestore/Realtime rules.")
        for match in GAS_RE.finditer(text):
            add("gas", "Google Apps Script endpoint", "unknown", match.group(0),
                text.count("\n", 0, match.start()) + 1,
                "Treat the deployment id as a capability URL; do not share unnecessarily.")
        for match in API_URL_RE.finditer(text):
            add("custom_api", "Custom API endpoint", "unknown", match.group(0),
                text.count("\n", 0, match.start()) + 1,
                "Confirm the endpoint is intended to be public and uses server-side auth.")
        for match in GENERIC_SECRET_RE.finditer(text):
            # Skip obvious non-secrets and already-reported supabase matches.
            value = match.group(2)
            if value.startswith("sb_") or value.startswith("eyJ"):
                continue
            if match.group(1).lower() in ("api_key", "apikey") and is_firebase_file:
                continue
            add("generic_secret", f"Possible secret ({match.group(1)})", "secret", value,
                text.count("\n", 0, match.start()) + 1,
                "Move this value to a server-side environment variable.")
        return out

    # -- approved changes -------------------------------------------------
    def apply_change(self, root, rel: str, old_value: str, new_value: str, approved: bool) -> dict:
        if not approved:
            return {"ok": False, "error": "credential/endpoint changes require explicit approval"}
        path = Path(root).resolve() / rel
        if not path.exists():
            return {"ok": False, "error": "file not found"}
        text = read_text_safe(path)
        if old_value not in text:
            return {"ok": False, "error": "old value not found"}
        atomic_write(path, text.replace(old_value, new_value, 1))
        return {"ok": True, "file": rel, "replacements": 1}

    def export_report(self, root, out_path) -> dict:
        """Write the report to a local file.  Never uploads it."""
        report = self.inspect(root)
        atomic_write(out_path, json.dumps(report, indent=2, ensure_ascii=False))
        return {"ok": True, "path": str(out_path), "summary": report.get("summary")}
