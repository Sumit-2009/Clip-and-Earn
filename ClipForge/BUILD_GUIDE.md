# Rebuilding on Windows x64

Daily use ke liye build ki zarurat nahi hai. Use the per-user desktop shortcut.

## Build machine

Use the existing private checkout with git checkpoint 71e01b1 or later and the Phase 5 changes. Use Windows x64, Python 3.13.15 x64 from python.org with its standard DLLs, Node 24.19.0 x64, npm, Git, curl, uv and the .NET Framework 4.8 x64 compiler under Windows/Microsoft.NET/Framework64/v4.0.30319. WebView2 Evergreen must be installed on the target. The installer needs no developer tools.

For a clean builder, from the repository root in PowerShell, use the following. Allow about 12 GB for build and test artifacts plus media. A fresh build downloads public dependencies including the roughly 486 MB Whisper Small model.

```powershell
$homeDir = Join-Path $env:LOCALAPPDATA 'ClipForge-Sumit'
$runtime = Join-Path $homeDir 'venv/Scripts/python.exe'
py -3.13 -m venv --without-pip "$homeDir/venv"
uv pip install --python $runtime --only-binary :all: -r backend/requirements-dev.txt -r backend/requirements-gpu.txt nvidia-cuda-nvrtc-cu12==12.9.86
npm.cmd --prefix frontend ci --ignore-scripts --no-audit --no-fund
& $runtime scripts/build_inputs.py
& $runtime -c "import sys;sys.path.insert(0,'scripts');import windows;windows.check_model(False)"
.\RUN-TESTS.bat
.\BUILD-RELEASE.bat
```

Use a dedicated build environment. Avoid extra packages, private files and custom credentials in the runtime. The tested laptop already has this environment. On that laptop start with RUN-TESTS.bat and BUILD-RELEASE.bat. The scripts generate icons, verify archived public inputs, stage runtime files, build Next.js standalone, compile the C# host and uninstaller, generate a SHA-256 file manifest and ZIP, then compile and append that ZIP to Setup. BUILD-INSTALLER.bat only repacks the existing verified ZIP and refreshes checksums. Existing exports and data are outside build staging. Use a fresh builder for dependency upgrades.

Inspect release/CHECKSUMS.txt with Get-FileHash. Local checksums detect accidental corruption. This personal RC is unsigned. Never disable SmartScreen. Do not publish the package. Confirm the correct upstream license materials for any future release. Builds are repeatable from these inputs, binary timestamps and build IDs may change.

## QA

Use the installer with --qa --install to install a separately named test app and shortcuts. It shares no user database with production. Start its QA shortcut. With Playwright Core in the existing samples/phase3/browser folder and Chrome installed, node scripts/desktop_ui.cjs generate runs the first approved public-domain Quick Clip test. Use scripts/desktop_qa.py verify RUN_ID via the build venv to validate its outputs. Run the QA installation's Uninstall.exe with --remove for unattended test teardown. Never use this test teardown on the daily installation.
