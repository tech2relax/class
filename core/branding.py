"""Branding Studio: non-destructive CSS/JS injections with unique markers.

Every generated artifact is idempotent: re-running the same branding pass will
not duplicate markup, styles or scripts.  Client-side PIN and copy restrictions
are convenience features only - they do NOT secure application data, and the
generated code says so.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .backup_manager import BackupManager
from .file_scanner import FileScanner
from .utils import atomic_write, now_iso, read_text_safe

CSS_START = "/* VPK-BRANDING-CSS-START"
CSS_END = "VPK-BRANDING-CSS-END */"
JS_START = "/* VPK-BRANDING-JS-START"
JS_END = "VPK-BRANDING-JS-END */"
HTML_CSS_START = "<!-- VPK-BRANDING-CSS-START -->"
HTML_CSS_END = "<!-- VPK-BRANDING-CSS-END -->"
HTML_JS_START = "<!-- VPK-BRANDING-JS-START -->"
HTML_JS_END = "<!-- VPK-BRANDING-JS-END -->"

PIN_DISCLAIMER = (
    "NOTE: this client-side PIN is a convenience lock only. It does not secure "
    "application data, credentials or server-side content."
)


def _esc(value: str) -> str:
    return (value or "").replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ")


class BrandingStudio:
    def __init__(self, data_dir=None):
        self.data_dir = Path(data_dir) if data_dir else None

    # -- icons ------------------------------------------------------------
    def generate_icons(self, source_image, root) -> dict:
        from PIL import Image

        root_p = Path(root).resolve()
        out_dir = root_p / "assets" / "branding"
        out_dir.mkdir(parents=True, exist_ok=True)
        with Image.open(source_image) as img:
            img = img.convert("RGBA")
            sizes = {"logo-192.png": 192, "logo-512.png": 512, "favicon-32.png": 32, "apple-touch-icon.png": 180}
            created = {}
            for name, size in sizes.items():
                img.resize((size, size), Image.LANCZOS).save(out_dir / name, "PNG")
                created[name] = f"assets/branding/{name}"
        return {"ok": True, "icons": created}

    # -- css / js ---------------------------------------------------------
    def build_css(self, config) -> str:
        lines = [CSS_START]
        lines.append(":root {")
        if config.get("primary_color"):
            lines.append(f"  --vpk-primary: {config['primary_color']} !important;")
        if config.get("secondary_color"):
            lines.append(f"  --vpk-secondary: {config['secondary_color']} !important;")
        if config.get("accent_color"):
            lines.append(f"  --vpk-accent: {config['accent_color']} !important;")
        if config.get("font_family"):
            lines.append(f"  --vpk-font: {_esc(config['font_family'])} !important;")
        lines.append("}")
        if config.get("font_family"):
            lines.append("body, button, input, select, textarea { font-family: var(--vpk-font); }")
        if config.get("primary_color"):
            lines.append(
                "a, .button, button, .btn, header, .header, nav, .nav { "
                "color: var(--vpk-primary); }"
            )
        if config.get("safe_area"):
            lines.append(
                "@supports (padding: env(safe-area-inset-top)) {"
                "body { padding-top: env(safe-area-inset-top); "
                "padding-bottom: env(safe-area-inset-bottom); } }"
            )
        lines.append(CSS_END)
        return "\n".join(lines) + "\n"

    def build_js(self, config) -> str:
        parts = [JS_START, "(function () {", "  'use strict';"]
        parts.append(f"  var DISCLAIMER = '{_esc(PIN_DISCLAIMER)}';")
        if config.get("announcement_enabled") and config.get("announcement_text"):
            parts.append(
                "  var bar = document.createElement('div');"
                "bar.id = 'vpk-announcement';"
                "bar.setAttribute('data-vpk-branding','announcement');"
                "bar.textContent = '%s';"
                "bar.style.cssText = 'background:#111;color:#fff;text-align:center;"
                "padding:8px 12px;font:14px/1.4 system-ui;z-index:999999;position:relative;';"
                "document.body.insertBefore(bar, document.body.firstChild);" % _esc(config["announcement_text"])
            )
        if config.get("whatsapp_enabled") and config.get("whatsapp_number"):
            parts.append(
                "  var wa = document.createElement('a');wa.id='vpk-whatsapp';"
                "wa.href='https://wa.me/%s';wa.target='_blank';wa.rel='noopener';"
                "wa.textContent='WhatsApp';wa.style.cssText='position:fixed;right:16px;bottom:88px;"
                "z-index:999999;background:#25D366;color:#fff;border-radius:24px;padding:10px 14px;"
                "text-decoration:none;font:600 14px system-ui;';document.body.appendChild(wa);" % _esc(config["whatsapp_number"])
            )
        if config.get("phone_enabled") and config.get("phone_number"):
            parts.append(
                "  var ph = document.createElement('a');ph.id='vpk-phone';"
                "ph.href='tel:%s';ph.textContent='Call';ph.style.cssText='position:fixed;right:16px;"
                "bottom:32px;z-index:999999;background:#0a7;color:#fff;border-radius:24px;padding:10px 14px;"
                "text-decoration:none;font:600 14px system-ui;';document.body.appendChild(ph);" % _esc(config["phone_number"])
            )
        if config.get("pin_enabled") and config.get("pin_code"):
            code = _esc(config["pin_code"])
            parts.append(
                "  if (!sessionStorage.getItem('vpk-pin-ok')) {"
                "    var overlay = document.createElement('div');overlay.id='vpk-pin-overlay';"
                "    overlay.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.92);z-index:1000000;"
                "display:flex;align-items:center;justify-content:center;flex-direction:column;color:#fff;"
                "font:16px system-ui;';"
                "    overlay.innerHTML='<p>PIN required</p><input type=\\'password\\' id=\\'vpk-pin-input\\' "
                "placeholder=\\'PIN\\'><button id=\\'vpk-pin-go\\'>Unlock</button>';"
                "    document.body.appendChild(overlay);"
                "    document.getElementById('vpk-pin-go').onclick = function () {"
                "      if (document.getElementById('vpk-pin-input').value === '%s') {"
                "        sessionStorage.setItem('vpk-pin-ok','1');overlay.remove();"
                "      } else { alert('Wrong PIN'); } };"
                "  }" % code
            )
        parts.append("  console.info(DISCLAIMER);")
        parts.append("})();")
        parts.append(JS_END)
        return "\n".join(parts) + "\n"

    # -- injection --------------------------------------------------------
    def inject(self, root, config, approved=False) -> dict:
        if not approved:
            return {"ok": False, "error": "branding injection requires explicit approval"}
        root_p = Path(root).resolve()
        brand_dir = root_p / "vpk-branding"
        brand_dir.mkdir(parents=True, exist_ok=True)
        css_rel = "vpk-branding/branding.css"
        js_rel = "vpk-branding/branding.js"
        atomic_write(root_p / css_rel, self.build_css(config))
        atomic_write(root_p / js_rel, self.build_js(config))

        html_files = [f["rel"] for f in FileScanner().scan(root_p)["files"] if f["category"] == "html"]
        injected = []
        for rel in html_files:
            path = root_p / rel
            text = read_text_safe(path)
            original = text
            if HTML_CSS_START not in text:
                link = f'{HTML_CSS_START}\n<link rel="stylesheet" href="{css_rel}">\n{HTML_CSS_END}'
                if "</head>" in text:
                    text = text.replace("</head>", link + "\n</head>", 1)
                else:
                    text = link + "\n" + text
            if HTML_JS_START not in text:
                script = f'{HTML_JS_START}\n<script src="{js_rel}" defer></script>\n{HTML_JS_END}'
                if "</body>" in text:
                    text = text.replace("</body>", script + "\n</body>", 1)
                else:
                    text = text + "\n" + script
            if text != original:
                atomic_write(path, text)
            injected.append(rel)
        return {
            "ok": True,
            "css": css_rel,
            "js": js_rel,
            "injected": injected,
            "idempotent": True,
            "disclaimer": PIN_DISCLAIMER,
        }

    # -- batch text replacement ------------------------------------------
    def batch_replace(self, root, replacements, approved=False) -> dict:
        """Exact, case-sensitive replacements.  Creates a backup first."""
        if not approved:
            return {"ok": False, "error": "batch replacement requires explicit approval"}
        if not replacements:
            return {"ok": False, "error": "no replacements supplied"}
        root_p = Path(root).resolve()
        backup = None
        if self.data_dir:
            backup = BackupManager(self.data_dir).create_backup(root_p, label="branding-batch")
        results = []
        for item in replacements:
            old = item.get("old", "")
            new = item.get("new", "")
            if not old:
                continue
            for f in FileScanner().scan(root_p)["files"]:
                if f["binary"]:
                    continue
                path = root_p / f["rel"]
                text = read_text_safe(path)
                count = text.count(old)
                if count:
                    atomic_write(path, text.replace(old, new))
                    results.append({"file": f["rel"], "count": count})
        return {"ok": True, "replacements": results, "backup": backup}

    # -- live preview html ------------------------------------------------
    def preview_html(self, config) -> str:
        return (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<title>VPK Branding Preview</title></head><body>"
            + self.build_css(config).replace("\n", "<br>")
            + "<p>Branding preview (CSS + JS injection markers are shown in the applied project).</p>"
            + "</body></html>"
        )
