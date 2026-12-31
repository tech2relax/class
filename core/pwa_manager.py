"""PWA and static-hosting manager.

Existing PWA logic is respected: the service worker is NEVER replaced unless
the user explicitly approves a separate service-worker action after seeing a
comparison.  Manifest edits are deep merges that preserve unknown keys.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .utils import atomic_write, deep_merge, read_text_safe

MANIFEST_NAMES = ["manifest.json", "site.webmanifest", "manifest.webmanifest"]
SW_NAMES = ["sw.js", "service-worker.js", "serviceworker.js", "service_worker.js"]

STRATEGIES = {
    "cache-first": "Precache shell, then serve cache first.",
    "network-first": "Try network, fall back to cache.",
    "stale-while-revalidate": "Serve cache, refresh in background.",
    "network-only": "Always network; cache only for offline diagnostics.",
}

SW_TEMPLATE = """/* VPK-PWA-START - generated service worker (approved replacement) */
const VPK_CACHE = '{cache_name}';
const VPK_ASSETS = {assets};
self.addEventListener('install', (event) => {{
  event.waitUntil(caches.open(VPK_CACHE).then((cache) => cache.addAll(VPK_ASSETS)));
  self.skipWaiting();
}});
self.addEventListener('activate', (event) => {{
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((key) => key !== VPK_CACHE).map((key) => caches.delete(key))
    ))
  );
  self.clients.claim();
}});
self.addEventListener('fetch', (event) => {{
  if (event.request.method !== 'GET') return;
  event.respondWith(fetch(event.request).catch(() => caches.match(event.request)));
}});
/* VPK-PWA-END */
"""


class PWAManager:
    def inspect(self, root) -> dict:
        root_p = Path(root).resolve()
        if not root_p.is_dir():
            return {"ok": False, "error": f"not a folder: {root}"}
        manifest_rel = next((n for n in MANIFEST_NAMES if (root_p / n).exists()), None)
        sw_rel = next((n for n in SW_NAMES if (root_p / n).exists()), None)
        manifest = {}
        if manifest_rel:
            try:
                manifest = json.loads(read_text_safe(root_p / manifest_rel))
            except Exception as exc:
                manifest = {"_parse_error": str(exc)}
        icons = []
        for icon in manifest.get("icons", []) if isinstance(manifest.get("icons"), list) else []:
            if isinstance(icon, dict):
                icons.append(
                    {
                        "src": icon.get("src"),
                        "sizes": icon.get("sizes"),
                        "exists": bool(icon.get("src")) and (root_p / str(icon.get("src"))).exists(),
                    }
                )
        html_files = sorted(root_p.rglob("*.html"))
        apple_touch = False
        theme_color = None
        for html in html_files:
            text = read_text_safe(html)
            if 'apple-touch-icon' in text:
                apple_touch = True
            if theme_color is None:
                match = re.search(r'<meta[^>]+name=["\']theme-color["\'][^>]+content=["\']([^"\']+)', text, re.I)
                if match:
                    theme_color = match.group(1)
        sw_text = read_text_safe(root_p / sw_rel) if sw_rel else ""
        cache_versions = re.findall(r"CACHE[A-Z_]*\s*=\s*['\"]([^'\"]+)['\"]", sw_text)
        return {
            "ok": True,
            "root": str(root_p),
            "manifest": manifest_rel,
            "manifest_data": manifest,
            "service_worker": sw_rel,
            "icons": icons,
            "apple_touch_icon": apple_touch,
            "theme_color": theme_color,
            "cache_versions": cache_versions,
            "nojekyll": (root_p / ".nojekyll").exists(),
            "netlify": (root_p / "_redirects").exists() or (root_p / "netlify.toml").exists(),
            "strategy_options": STRATEGIES,
        }

    def build_plan(self, root, options=None) -> dict:
        options = options or {}
        root_p = Path(root).resolve()
        current = self.inspect(root_p)
        if not current.get("ok"):
            return current
        manifest = current.get("manifest_data", {}) if isinstance(current.get("manifest_data"), dict) else {}
        proposals = []

        desired = {
            "name": options.get("name") or manifest.get("name"),
            "short_name": options.get("short_name") or manifest.get("short_name"),
            "start_url": options.get("start_url") or manifest.get("start_url") or ".",
            "scope": options.get("scope") or manifest.get("scope") or ".",
            "display": options.get("display") or manifest.get("display") or "standalone",
            "theme_color": options.get("theme_color") or manifest.get("theme_color"),
            "background_color": options.get("background_color") or manifest.get("background_color"),
        }
        base_path = (options.get("base_path") or "").strip()
        if base_path:
            for key in ("start_url", "scope"):
                value = desired.get(key)
                if value and not value.startswith(base_path):
                    desired[key] = base_path.rstrip("/") + "/" + value.lstrip("./")
        merged = deep_merge(manifest, {k: v for k, v in desired.items() if v not in (None, "")})

        proposals.append(
            {
                "key": "manifest",
                "title": "Update manifest (deep merge)",
                "description": "Preserve unknown keys and merge the selected fields.",
                "risk": "low",
                "approved": False,
                "data": merged,
            }
        )
        if options.get("generate_icons") and options.get("icon_source"):
            proposals.append(
                {
                    "key": "icons",
                    "title": "Generate PWA icons",
                    "description": "Create 192/512/180 px PNG icons from the selected image.",
                    "risk": "medium",
                    "approved": False,
                }
            )
        proposals.append(
            {
                "key": "nojekyll",
                "title": "Ensure .nojekyll",
                "description": "Required so GitHub Pages serves files that start with an underscore.",
                "risk": "low",
                "approved": False,
            }
        )
        if options.get("netlify_redirects"):
            proposals.append(
                {
                    "key": "netlify",
                    "title": "Create Netlify _redirects",
                    "description": "Optional SPA fallback: /*  /index.html  200",
                    "risk": "low",
                    "approved": False,
                }
            )
        sw_mode = options.get("sw_mode", "keep")
        if sw_mode == "replace":
            cache_name = f"vpk-cache-{options.get('cache_version') or 'v1'}"
            assets = options.get("precache_assets") or ["./", "index.html"]
            proposals.append(
                {
                    "key": "service_worker",
                    "title": "Replace service worker (requires separate approval)",
                    "description": "A new cache-first worker is generated. Existing worker logic is NOT analysed.",
                    "risk": "high",
                    "approved": False,
                    "content": SW_TEMPLATE.format(cache_name=cache_name, assets=json.dumps(assets)),
                }
            )
        else:
            proposals.append(
                {
                    "key": "service_worker_keep",
                    "title": "Keep existing service worker",
                    "description": "No change. The existing worker is respected.",
                    "risk": "low",
                    "approved": True,
                }
            )
        return {
            "ok": True,
            "current": current,
            "proposals": proposals,
            "strategy": options.get("strategy") or "cache-first",
        }

    def apply(self, root, plan, approved: bool, approved_sw: bool = False) -> dict:
        if not approved:
            return {"ok": False, "error": "PWA changes require explicit approval"}
        root_p = Path(root).resolve()
        applied = []
        for proposal in plan.get("proposals", []):
            if not proposal.get("approved"):
                continue
            key = proposal["key"]
            if key == "manifest":
                dest = next(
                    (root_p / n for n in MANIFEST_NAMES if (root_p / n).exists()),
                    root_p / "manifest.json",
                )
                atomic_write(dest, json.dumps(proposal["data"], indent=2, ensure_ascii=False))
                applied.append({"key": key, "file": dest.name})
            elif key == "nojekyll":
                (root_p / ".nojekyll").touch()
                applied.append({"key": key, "file": ".nojekyll"})
            elif key == "netlify":
                (root_p / "_redirects").write_text("/*  /index.html  200\n", encoding="utf-8")
                applied.append({"key": key, "file": "_redirects"})
            elif key == "service_worker":
                if not approved_sw:
                    continue
                dest = next(
                    (root_p / n for n in SW_NAMES if (root_p / n).exists()),
                    root_p / "sw.js",
                )
                atomic_write(dest, proposal["content"])
                applied.append({"key": key, "file": dest.name})
        return {"ok": True, "applied": applied}

    def generate_icons(self, source_image, root, options=None) -> dict:
        """Generate PNG icons with Pillow.  Returns the created paths."""
        options = options or {}
        from PIL import Image

        root_p = Path(root).resolve()
        out_dir = root_p / (options.get("icon_dir") or "assets/icons")
        out_dir.mkdir(parents=True, exist_ok=True)
        with Image.open(source_image) as img:
            img = img.convert("RGBA")
            sizes = {"icon-192.png": 192, "icon-512.png": 512, "apple-touch-icon.png": 180, "favicon-32.png": 32}
            created = {}
            for name, size in sizes.items():
                resized = img.resize((size, size), Image.LANCZOS)
                path = out_dir / name
                resized.save(path, "PNG")
                created[name] = str(path)
            try:
                favicon = out_dir / "favicon.ico"
                img.resize((32, 32), Image.LANCZOS).save(favicon, format="ICO", sizes=[(32, 32)])
                created["favicon.ico"] = str(favicon)
            except Exception:
                pass
        return {"ok": True, "icons": created, "dir": str(out_dir)}
