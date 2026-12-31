"""Build the bundled sample projects used by the test-suite.

Run directly to regenerate:
    python tests/make_sample.py

Creates:
    tests/sample_projects/sample_site   (OLD project)
    tests/sample_projects/sample_new    (NEW / AI-generated replacement)
"""
from __future__ import annotations

import base64
import json
import shutil
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE / "sample_projects"
OLD = ROOT / "sample_site"
NEW = ROOT / "sample_new"


def _jwt(payload: dict) -> str:
    def b64(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    return f'{b64({"alg": "HS256", "typ": "JWT"})}.{b64(payload)}.abcdefghij'


ANON = _jwt({"role": "anon", "iss": "supabase"})
SERVICE = _jwt({"role": "service_role", "iss": "supabase"})


def _png(path: Path, size, color) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, "PNG")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_old() -> None:
    if OLD.exists():
        shutil.rmtree(OLD)
    _write(
        OLD / "index.html",
        """<!doctype html>
<html lang="ml">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Sample Site</title>
  <link rel="manifest" href="manifest.json">
  <link rel="stylesheet" href="css/style.css">
  <link rel="apple-touch-icon" href="assets/icons/apple-touch-icon.png">
</head>
<body>
  <header id="site-header">
    <a href="index.html">Home</a>
    <a href="about.html">About</a>
    <a href="contact.html">Contact</a>
  </header>
  <main>
    <img src="images/logo.svg" alt="logo">
    <h1 id="main-title">Sample Site</h1>
    <p class="hero">Welcome</p>
    <a href="images/hero.png">Missing hero</a>
    <a href="https://example.com/page">External</a>
  </main>
  <script src="js/app.js"></script>
</body>
</html>
""",
    )
    _write(
        OLD / "about.html",
        """<!doctype html>
<html lang="ml"><head><meta charset="utf-8"><title>About</title>
<link rel="stylesheet" href="css/style.css"></head>
<body><h1>About</h1><a href="index.html">Home</a></body></html>
""",
    )
    _write(
        OLD / "മലയാളം.html",
        """<!doctype html>
<html lang="ml"><head><meta charset="utf-8"><title>മലയാളം</title>
<link rel="stylesheet" href="css/theme.css"></head>
<body><h1>മലയാളം പേജ്</h1></body></html>
""",
    )
    _write(
        OLD / "contact.html",
        """<!doctype html>
<html lang="ml"><head><meta charset="utf-8"><title>Contact</title></head>
<body>
  <form action="https://example.com/api/contact" method="post">
    <input name="name" required>
    <button type="submit">Send</button>
  </form>
  <a href="tel:+919876543210">Call us</a>
</body></html>
""",
    )
    _write(
        OLD / "css" / "style.css",
        '@import url("theme.css");\nbody { background: url("../images/banner.png") no-repeat; font-family: sans-serif; }\n.hero { color: red; }\n',
    )
    _write(OLD / "css" / "theme.css", ".hero { color: blue; }\n.muted { color: #666; }\n")
    _write(
        OLD / "js" / "app.js",
        'import { track } from "./analytics.js";\nconst API = "https://example.com/api/data";\n'
        'function init() { console.log("init"); }\n'
        'document.addEventListener("DOMContentLoaded", init);\n'
        "fetch(API).then((r) => r.json());\n",
    )
    _write(OLD / "js" / "analytics.js", 'export function track(x) { return x; }\n')
    _write(OLD / "data" / "config.json", '{"site":"Sample","api":"./data/api.json","version":1}\n')
    _write(OLD / "manifest.json", json.dumps({
        "name": "Sample Site",
        "short_name": "Sample",
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "theme_color": "#2f6fed",
        "background_color": "#ffffff",
        "icons": [
            {"src": "assets/icons/icon-192.png", "sizes": "192x192"},
            {"src": "assets/icons/icon-512.png", "sizes": "512x512"},
        ],
    }, indent=2))
    _write(
        OLD / "sw.js",
        'const CACHE = "sample-v1";\nconst ASSETS = ["./","index.html","about.html","css/style.css","js/app.js"];\n'
        'self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll(ASSETS))));\n'
        'self.addEventListener("fetch", (e) => e.respondWith(fetch(e.request).catch(() => caches.match(e.request))));\n',
    )
    _write(
        OLD / "backend" / "config.js",
        f"""// Backend configuration (sample)
const SUPABASE_URL = "https://abcdefgh.supabase.co";
const SUPABASE_ANON_KEY = "{ANON}";
const SUPABASE_SERVICE_ROLE_KEY = "{SERVICE}";
const sb_publishable_key = "sb_publishable_ABCDEFGHIJKLMNOPQRSTUVWX";
const sb_secret_key = "sb_secret_ZYXWVUTSRQPONMLKJIHGFEDCBA";
const firebaseConfig = {{
  apiKey: "AIzaSyABCDEFGHIJKLMNOPQRSTUVWXYZ123456",
  authDomain: "sample.firebaseapp.com",
  projectId: "sample-project",
  messagingSenderId: "1234567890"
}};
const GAS_ENDPOINT = "https://script.google.com/macros/s/AKfycb1234567890/exec";
const API_BASE = "https://api.example.com/v1";
""",
    )
    _write(OLD / "images" / "logo.svg", '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><rect width="40" height="40" fill="#2f6fed"/></svg>\n')
    _png(OLD / "images" / "banner.png", (120, 40), (47, 140, 255))
    _png(OLD / "images" / "unused.png", (20, 20), (40, 200, 100))
    _write(OLD / "README.txt", "Sample project for VPK WebApp Studio tests.\n")


def build_new() -> None:
    if NEW.exists():
        shutil.rmtree(NEW)
    # Start from the old project, then apply AI-style edits.
    shutil.copytree(OLD, NEW)
    _write(
        NEW / "index.html",
        """<!doctype html>
<html lang="ml">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Sample Site (New)</title>
  <link rel="manifest" href="manifest.json">
  <link rel="stylesheet" href="css/style.css">
</head>
<body>
  <header id="site-header">
    <a href="index.html">Home</a>
    <a href="blog.html">Blog</a>
  </header>
  <main>
    <img src="images/logo.svg" alt="logo">
    <h1 id="main-title">Sample Site New</h1>
    <p class="hero">Welcome back</p>
    <script src="js/app.js"></script>
  </main>
</body>
</html>
""",
    )
    _write(NEW / "blog.html", '<!doctype html><html lang="ml"><head><meta charset="utf-8"><title>Blog</title></head><body><h1>Blog</h1></body></html>\n')
    _write(NEW / "css" / "style.css", '@import url("theme.css");\nbody { background: #fafafa; font-family: sans-serif; }\n.hero { color: green; }\n')
    _write(
        NEW / "js" / "app.js",
        'import { track } from "./analytics.js";\nconst API = "https://api.example.com/v2/data";\n'
        'function init() { console.log("init-v2"); }\n'
        'function bonus() { return 42; }\n'
        'document.addEventListener("DOMContentLoaded", init);\n'
        "fetch(API).then((r) => r.json());\n",
    )
    _write(NEW / "data" / "config.json", '{"site":"Sample New","api":"./data/api.json","version":2,"theme":"dark"}\n')
    _write(NEW / "data" / "extra.json", '{"generated":true}\n')
    # rename banner -> hero-banner (identical bytes)
    (NEW / "images" / "hero-banner.png").write_bytes((NEW / "images" / "banner.png").read_bytes())
    (NEW / "images" / "banner.png").unlink()
    # old-only file
    (NEW / "images" / "unused.png").unlink()
    _write(NEW / "manifest.json", json.dumps({
        "name": "Sample Site New",
        "short_name": "SampleNew",
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "theme_color": "#111827",
        "background_color": "#ffffff",
        "icons": [{"src": "assets/icons/icon-192.png", "sizes": "192x192"}],
    }, indent=2))


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    build_old()
    build_new()
    print(f"sample projects written under {ROOT}")


if __name__ == "__main__":
    main()
