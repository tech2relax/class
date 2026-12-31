@echo off
setlocal
cd /d "%~dp0"
echo ============================================================
echo  VPK WebApp Studio ^& Batch Publisher - portable Windows build
echo ============================================================

if not exist "build_venv\" python -m venv build_venv
call build_venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt

echo ------------------------------------------------------------
echo Running the automated test-suite
echo ------------------------------------------------------------
pytest -q
if errorlevel 1 echo Tests failed - build aborted. & exit /b 1

echo ------------------------------------------------------------
echo Building the single-file portable executable
echo ------------------------------------------------------------
pyinstaller --noconfirm --clean --onefile --windowed --name VPK_WebApp_Studio_Portable --add-data "ui;ui" --add-data "assets;assets" --hidden-import core.utils --hidden-import core.project_manager --hidden-import core.file_scanner --hidden-import core.comparison_engine --hidden-import core.merge_engine --hidden-import core.dependency_analyzer --hidden-import core.security_inspector --hidden-import core.backup_manager --hidden-import core.pwa_manager --hidden-import core.publishing --hidden-import core.local_server --hidden-import core.branding --hidden-import bs4 --hidden-import qrcode --hidden-import PIL app.py
if errorlevel 1 echo PyInstaller failed. & exit /b 1

echo ------------------------------------------------------------
echo Build complete.
echo Output:  dist\VPK_WebApp_Studio_Portable.exe
echo This build is UNSIGNED. Windows SmartScreen may warn on first run.
echo ------------------------------------------------------------
echo Optional code signing (only if you own a certificate):
echo   set CERT_PATH=cert.pfx
echo   set CERT_PASS=your-password
echo   signtool sign /fd sha256 /f %CERT_PATH% /p %CERT_PASS% /tr http://timestamp.digicert.com /td sha256 dist\VPK_WebApp_Studio_Portable.exe
echo ------------------------------------------------------------
endlocal
