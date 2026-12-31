# Test Report — VPK WebApp Studio & Batch Publisher

**Date:** 2026-12-31
**Product version:** 1.0.0
**Test host:** Linux sandbox (Python 3.13.18, pytest 9.0.3, BeautifulSoup
4.15.0, Pillow 13.0.0, qrcode 8.3.1, git 2.47.3)
**Scope:** automated test-suite in `tests/`, plus syntax/static validation.

## Result

```
$ python -m pytest tests -q
..................................................................       [100%]
66 passed in 2.91s
```

**Status: PASS — 66 / 66 tests.**

## Tests actually executed

| Module | Tests | Area |
|---|---:|---|
| test_scanner.py | 5 | recursive inventory, entry point, missing/unused, read-only, skip dirs |
| test_comparison.py | 5 | modified/new/missing/renamed/unchanged, side-by-side, 60-file support |
| test_merge.py | 9 | proposal fields, HTML preservation, CSS override, JSON deep merge, approval gate, selective apply, rename, idempotence |
| test_dependency.py | 7 | definite errors, external refs, GitHub Pages subpath, URL encoding/fragments, dynamic warnings, repair |
| test_security.py | 6 | Supabase legacy + modern keys, Firebase, GAS, API endpoints, masking, approval-gated change |
| test_backup.py | 5 | create/verify/list, restore, pre-restore backup, overwrite guard, export |
| test_pwa.py | 5 | inspect, keep-worker plan, replace-worker approval, approval gate, icon generation |
| test_publishing.py | 5 | ZIP integrity, backup-on-save, confirmation gate, summary, git status/push guard |
| test_unicode_paths.py | 5 | Malayalam filenames, ZIP/backup preservation, unicode links, Windows separators |
| test_local_server.py | 4 | port check, serve/stop, LAN flag, QR generation |
| test_branding.py | 4 | approval gate, idempotent injection, batch replace + backup, icon generation |
| test_app.py | 6 | entry point, resource path, WebView2 check, API info, API bridge wiring for scan/compare/diff/security/PWA/merge/backup |
| **Total** | **66** | |

## Static validations performed

* `python -m compileall core app.py tests` — OK.
* UI JavaScript extracted and parsed with `node --check` — OK.
* Cross-check of all 41 `api("...", ...)` call sites in `ui/studio.html`
  against `StudioAPI` method names and argument arity — OK, zero mismatches.
* End-to-end `StudioAPI` headless smoke run (scan, compare, side-by-side,
  merge proposals, selective merge apply, dependency analysis, security
  inspection, backup create/list, PWA inspect/plan, local server start/QR/stop,
  security approval guard) — OK.
* GitHub Actions workflow parsed with `yaml.safe_load` — OK (`jobs: [build]`).
* `python app.py --version` → `1.0.0`.

## Not covered / honest gaps

* The **Windows portable `.exe` was not built in this Linux sandbox**. It is
  produced by `build_portable_exe.bat` or the GitHub Actions Windows workflow.
  No artifact or release is claimed until that run succeeds.
* Real iOS Safari / Android device testing is impossible here; the app labels
  its device-size previews as simulations.
* Actual GitHub push and code-signing require real credentials/certificates and
  were only tested up to the confirmation guard.
* Network reachability of external URLs is intentionally not checked (offline
  safety); external references are listed, not fetched.
