# StudyMate Windows installer builder.
#
# Makes  dist\StudyMate\          a complete StudyMate that needs nothing else installed
#                                 (its own Python, every package, Chromium, ffmpeg, icons, voices)
# then   installer\Output\StudyMate-Setup-<version>.exe   the setup wizard you share.
#
# Run from the v6 folder (PowerShell):
#     powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1 -Version 1.0.2
# Only re-pack an existing dist\StudyMate into the setup .exe (skips the 15-minute rebuild):
#     powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1 -Version 1.0.2 -InstallerOnly
#
# Needs on YOUR PC only (users need none of this): internet, Inno Setup 6
#   (winget install JRSoftware.InnoSetup). Git and Node.js are optional (more icons).

param(
    [string]$Version = "1.0.2",
    [switch]$SkipInstaller,         # only build dist\StudyMate (to test it before packaging)
    [switch]$InstallerOnly          # only pack the dist\StudyMate you already built
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"          # Invoke-WebRequest is very slow with the progress bar

$V6     = Split-Path $PSScriptRoot -Parent
$Dist   = Join-Path $V6 "dist\StudyMate"
$Py     = Join-Path $Dist "python\python.exe"
$Assets = Join-Path $Dist "engine\assets"
$Browsers = Join-Path $Dist "browsers"            # Chromium, kept near the top: Windows paths max out at 260 chars

function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" } }

if (-not $InstallerOnly) {

Write-Host "[1/7] Fresh dist folder" -ForegroundColor Cyan
if (Test-Path $Dist) {
    # a StudyMate / Python / Chromium still running from an earlier build locks its files: close it first
    Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($Dist, [StringComparison]::OrdinalIgnoreCase) } |
        ForEach-Object { Write-Host "    closing $($_.ProcessName) (pid $($_.Id)) from the old build"; Stop-Process $_ -Force }
    Start-Sleep -Seconds 2
    try { Remove-Item $Dist -Recurse -Force }
    catch { throw "Could not delete $Dist. Close StudyMate (and any terminal or PyCharm using that folder), then run this again." }
}
New-Item -ItemType Directory -Force $Dist | Out-Null

Write-Host "[2/7] Portable Python 3.12 (python-build-standalone)" -ForegroundColor Cyan
# A full Python that works from any folder, unlike a .venv which is tied to the folder it was made in.
$rel = Invoke-RestMethod "https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest" `
       -Headers @{ "User-Agent" = "studymate-build" }
$asset = $rel.assets | Where-Object {
    $_.name -match '^cpython-3\.12\.\d+\+\d+-x86_64-pc-windows-msvc-install_only\.tar\.gz$' } | Select-Object -First 1
if (-not $asset) { throw "No Python 3.12 build found in the latest python-build-standalone release." }
$tgz = Join-Path $env:TEMP $asset.name
if (-not (Test-Path $tgz)) { Invoke-WebRequest $asset.browser_download_url -OutFile $tgz }
tar -xzf $tgz -C $Dist; Check "Unpacking Python"              # creates dist\StudyMate\python\

Write-Host "[3/7] Packages from requirements.txt (a few minutes)" -ForegroundColor Cyan
& $Py -m pip install --upgrade pip --no-warn-script-location -q; Check "pip upgrade"
& $Py -m pip install -r (Join-Path $V6 "requirements.txt") --no-warn-script-location; Check "pip install"

Write-Host "[4/7] Chromium, stored inside the bundle" -ForegroundColor Cyan
# dist\StudyMate\browsers travels with the app; app\main.py points Playwright there at run time.
# (Not inside site-packages: Chromium's deepest files would pass Windows' 260-character path limit.)
$env:PLAYWRIGHT_BROWSERS_PATH = $Browsers
# --only-shell: just the headless Chromium the renderer uses (engine\render4.py launches headless=True),
# not the full browser too - saves about 400 MB
& $Py -m playwright install --only-shell chromium; Check "Chromium install"

Write-Host "[5/7] StudyMate code" -ForegroundColor Cyan
foreach ($d in "app", "engine", "kaggle") {
    # also copies any icon libraries / voices you already downloaded, minus git history and caches
    $src = Join-Path $V6 $d; $dst = Join-Path $Dist $d
    Write-Host "    $src -> $dst"
    robocopy $src $dst /E /XD __pycache__ .git /XF *.part /NFL /NDL /NJH /NP
    if ($LASTEXITCODE -ge 8) { throw "Copying $d failed (robocopy code $LASTEXITCODE)" }
}
foreach ($must in "app\main.py", "app\job.py", "engine\run.py", "engine\paths.py", "engine\web\index.html") {
    if (-not (Test-Path (Join-Path $Dist $must))) { throw "Copy check failed: $must is missing from $Dist" }
}
Copy-Item (Join-Path $V6 "README.md") $Dist
Copy-Item (Join-Path $PSScriptRoot "studymate.ico") $Dist
$global:LASTEXITCODE = 0

Write-Host "[6/7] Icon libraries and voices" -ForegroundColor Cyan
$git = Get-Command git -ErrorAction SilentlyContinue
foreach ($lib in @(@("excalidraw-libraries", "https://github.com/excalidraw/excalidraw-libraries"),
                   @("bioicons", "https://github.com/duerrsimon/bioicons"))) {
    $dest = Join-Path $Assets $lib[0]
    if (-not (Test-Path $dest)) {
        if ($git) { git clone --depth 1 $lib[1] $dest; Check "git clone $($lib[0])" }
        else { Write-Host "    Git not installed: $($lib[0]) skipped" -ForegroundColor Yellow }
    }
    if (Test-Path "$dest\.git") { Remove-Item "$dest\.git" -Recurse -Force }
}
if (-not (Test-Path "$Assets\node_modules")) {
    if (Get-Command npm -ErrorAction SilentlyContinue) {
        npm install --prefix $Assets --no-audit --no-fund; Check "npm install"
    } else { Write-Host "    Node.js not installed: extra icon sets skipped" -ForegroundColor Yellow }
}

$Voices = Join-Path $Assets "voices"
New-Item -ItemType Directory -Force $Voices | Out-Null
# Kokoro (same files engine\voice.py downloads on first use) - bundled so users never wait for it
$kokoro = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
foreach ($f in "kokoro-v1.0.int8.onnx", "voices-v1.0.bin") {
    $p = Join-Path $Voices $f
    if (-not (Test-Path $p)) { Write-Host "    downloading $f"; Invoke-WebRequest ($kokoro + $f) -OutFile $p }
}
# Piper (the default fast voice) - downloads into the current folder
if (-not (Test-Path (Join-Path $Voices "en_US-lessac-medium.onnx"))) {
    Push-Location $Voices
    try { & $Py -m piper.download_voices en_US-lessac-medium; Check "Piper voice download" }
    finally { Pop-Location }
}

if (-not (Test-Path (Join-Path $Dist "app\main.py"))) { throw "app\main.py vanished from $Dist during step 6" }
$size = [math]::Round(((Get-ChildItem $Dist -Recurse -File | Measure-Object Length -Sum).Sum / 1GB), 2)
Write-Host "    dist\StudyMate is ready: $size GB" -ForegroundColor Green
Write-Host "    Test it first:  dist\StudyMate\python\python.exe dist\StudyMate\app\main.py"

if ($SkipInstaller) { exit 0 }

}   # end of: if (-not $InstallerOnly)

if (-not (Test-Path (Join-Path $Dist "app\main.py"))) { throw "No built app in $Dist. Run without -InstallerOnly first." }

if ($InstallerOnly) {
    # pick up any code changes made since the build (fast: robocopy only copies what changed)
    foreach ($d in "app", "engine") {
        robocopy (Join-Path $V6 $d) (Join-Path $Dist $d) /E /XD __pycache__ .git /XF *.part /NFL /NDL /NJH /NJS /NP | Out-Null
        if ($LASTEXITCODE -ge 8) { throw "Refreshing $d failed (robocopy code $LASTEXITCODE)" }
    }
    $global:LASTEXITCODE = 0
}

# a dist built by the first version of this script kept Chromium deep inside site-packages: move it up
$oldBrowsers = Join-Path $Dist "python\Lib\site-packages\playwright\driver\package\.local-browsers"
if ((Test-Path $oldBrowsers) -and -not (Test-Path $Browsers)) {
    Write-Host "    moving Chromium to dist\StudyMate\browsers (shorter paths)"
    Move-Item $oldBrowsers $Browsers
}

# installed at C:\Users\<name>\AppData\Local\Programs\StudyMate\ : leave room for long user names
$longest = Get-ChildItem $Dist -Recurse -File | ForEach-Object { $_.FullName.Substring($Dist.Length + 1) } |
           Sort-Object Length -Descending | Select-Object -First 1
Write-Host "    longest path inside the app: $($longest.Length) characters"
if ($longest.Length -gt 210) { throw "Path too long for Windows once installed ($($longest.Length) chars): $longest" }
if ($longest.Length -gt 180) { Write-Host "    warning: users with very long Windows user names may hit the path limit" -ForegroundColor Yellow }

Write-Host "[7/7] Setup wizard (Inno Setup)" -ForegroundColor Cyan
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 not found. Install it with:  winget install JRSoftware.InnoSetup" }
& $iscc "/DAppVersion=$Version" "/DDistDir=$Dist" (Join-Path $PSScriptRoot "StudyMate.iss"); Check "Inno Setup"

Write-Host ""
Write-Host "Done: installer\Output\StudyMate-Setup-$Version.exe" -ForegroundColor Green
