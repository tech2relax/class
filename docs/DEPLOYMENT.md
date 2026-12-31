# Windows Deployment Instructions

## Option A — pre-built portable executable (recommended for end users)

1. Get `VPK_WebApp_Studio_Portable.exe` from the GitHub Actions artifact or a
   version release.
2. Place it in a writable folder, e.g. `C:\Users\<you>\Desktop\VPK\`.
3. Run it. No installation, no Python, no administrator rights required.
4. On first run, Windows may show a SmartScreen warning because the build is
   unsigned. Choose **More info → Run anyway**.
5. If WebView2 Runtime is missing, install the **Evergreen** bootstrapper from
   <https://developer.microsoft.com/microsoft-edge/webview2/> and restart the app.

The application creates `VPK_Studio_Data` next to the executable for project
profiles and backups. Keep that folder with the executable.

## Option B — build it yourself on Windows

```bat
cd VPK_WebApp_Studio_Project
build_portable_exe.bat
```

The script:

1. creates an isolated `build_venv`,
2. installs pinned `requirements.txt`,
3. runs the test-suite (aborts on failure),
4. builds `dist\VPK_WebApp_Studio_Portable.exe` with PyInstaller (single file,
   windowed),
5. prints the output path and the optional `signtool` command.

### Optional code signing

```bat
set CERT_PATH=cert.pfx
set CERT_PASS=your-password
signtool sign /fd sha256 /f %CERT_PATH% /p %CERT_PASS% ^
  /tr http://timestamp.digicert.com /td sha256 ^
  dist\VPK_WebApp_Studio_Portable.exe
```

## Option C — GitHub Actions (CI build + release)

Push a version tag:

```bat
git tag v1.0.0
git push origin v1.0.0
```

`.github/workflows/build-windows-exe.yml` then:

* checks out the source on `windows-latest`,
* installs Python 3.11 and pinned dependencies,
* runs `pytest -q`,
* builds the EXE,
* uploads it as the `VPK_WebApp_Studio_Portable` artifact,
* creates a GitHub Release with the EXE when the ref is a `v*` tag.

A release is only considered to exist after the workflow finishes
successfully. Unsigned artifacts are clearly labelled; optional signing steps
are included but commented out.

## System requirements recap

| Item | Requirement |
|---|---|
| OS | Windows 10 / 11, 64-bit |
| Runtime | Microsoft Edge WebView2 Runtime (Evergreen recommended) |
| Python | Not required for the portable EXE |
| Admin rights | Not required |
| Disk | Project size + `VPK_Studio_Data` (backups) |

## Uninstall

Delete the folder containing the EXE and the `VPK_Studio_Data` folder. No
registry entries or system-wide components are installed.
