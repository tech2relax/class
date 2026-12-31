# VPK WebApp Studio & Batch Publisher

Windows 10 / 11 (64-bit) portable desktop application for safely modifying and
publishing HTML web applications and static sites (GitHub Pages and other
static hosts) without losing original functionality, links, dependencies,
backend configuration or assets.

Bilingual **Malayalam / English** UI with dark and light themes.

> Portable executable: `VPK_WebApp_Studio_Portable.exe`
> The `.exe` is produced on a Windows runner (see
> `.github/workflows/build-windows-exe.yml`). No release is published by this
> repository until that workflow completes successfully.

---

## Quick start (end user)

1. Download `VPK_WebApp_Studio_Portable.exe` from the workflow artifact / release.
2. Put it in any writable folder (no admin rights needed).
3. Run it. First run is **unsigned**, so SmartScreen may show a warning.
4. If Microsoft Edge WebView2 Runtime is missing, the app tells you and links
   to the Evergreen Runtime installer (recommended).

All user data (project profiles, backups) lives in `VPK_Studio_Data` next to the
executable. See `README_ML.txt` for the full Malayalam guide.

---

## Source layout

```
VPK_WebApp_Studio_Project/
├── app.py                       # entry point, WebView2 check, desktop API bridge
├── requirements.txt             # pinned dependencies
├── build_portable_exe.bat       # one-command Windows portable build
├── README.md / README_ML.txt
├── ui/
│   └── studio.html              # complete bilingual desktop UI (HTML/CSS/JS)
├── core/
│   ├── project_manager.py       # project profiles + persistence
│   ├── file_scanner.py          # read-only recursive inventory
│   ├── comparison_engine.py     # old vs new comparison, rename detection
│   ├── merge_engine.py          # controlled, source-preserving merge
│   ├── dependency_analyzer.py   # dependency graph + link validation/repair
│   ├── security_inspector.py    # Supabase/Firebase/GAS/API secret inspection
│   ├── backup_manager.py        # timestamped ZIP + SHA-256 + restore
│   ├── pwa_manager.py           # manifest / service worker / icons / .nojekyll
│   ├── publishing.py            # save, ZIP export, optional Git push
│   ├── local_server.py          # 127.0.0.1 preview server + QR
│   ├── branding.py              # idempotent CSS/JS branding injections
│   └── utils.py                 # hashing, atomic writes, ZIP, path safety
├── assets/                      # logo / icon
├── tests/                       # unittest/pytest suite + sample projects
│   ├── sample_projects/
│   │   ├── sample_site/         # OLD project
│   │   └── sample_new/          # NEW (AI-generated replacement)
│   └── test_*.py
└── .github/workflows/build-windows-exe.yml
```

## Safety model

* Scanning is read-only; source files are never deleted.
* Every modification is preceded by a timestamped ZIP backup with checksums.
* Merge proposals show old / new / proposed content, reason, impact and risk,
  and require explicit approval. Unmatched old files stay untouched.
* Secret keys are masked in reports; nothing is uploaded to external servers.
* GitHub credentials are never read or stored; push is optional and confirmed.
* LAN preview requires an explicit warning + permission.
* Client-side PIN / copy restriction is labelled as a convenience lock only.

## Build the portable executable

On Windows (from the project folder):

```bat
build_portable_exe.bat
```

Output: `dist\VPK_WebApp_Studio_Portable.exe` (single-file, unsigned).

Or let GitHub Actions build it: push a `v*` tag (or run the workflow manually).
The workflow installs pinned dependencies, runs the tests, builds the EXE,
uploads it as an artifact, and creates a release for version tags.

## Run from source

```bat
pip install -r requirements.txt
python app.py
```

## Tests

```bat
python -m pytest tests -q
```

Current result: **66 passed** (see `docs/TEST_REPORT.md`).

## Known limitations

See `docs/LIMITATIONS.md`. Windows deployment steps are in
`docs/DEPLOYMENT.md`.

---

*No claim is made that a release exists until the GitHub Actions workflow has
actually completed and uploaded the artifact.*
