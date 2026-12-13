$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# --- 1) EXE avec PyInstaller ---
$pyi = ".\.venv\Scripts\pyinstaller.exe"
if (-not (Test-Path $pyi)) {
    throw "PyInstaller introuvable. Lancez : .\.venv\Scripts\pip install pyinstaller"
}
$pyArgs = @("--noconfirm", "--clean", "--noconsole", "--onefile",
            "--collect-all", "customtkinter", "--name", "CoffreFort")
if (Test-Path ".\assets") { $pyArgs += @("--add-data", "assets;assets") }
$pyArgs += "app_gui.py"

& $pyi @pyArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller a échoué (code $LASTEXITCODE)." }
if (-not (Test-Path ".\dist\CoffreFort.exe")) { throw "dist\CoffreFort.exe n'a pas été généré." }

# --- 2) Installateur avec Inno Setup ---
$candidats = @(
    "C:\Program Files\Inno Setup 7\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 7\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
)
$iscc = $candidats | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "ISCC.exe (Inno Setup) introuvable. Installez Inno Setup." }

$script = @("install.iss", "installer.iss") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $script) { throw "Fichier .iss introuvable (install.iss / installer.iss)." }

Write-Host "Compilation avec : $iscc $script"
& $iscc $script
if ($LASTEXITCODE -ne 0) { throw "Inno Setup a échoué (code $LASTEXITCODE)." }

Write-Host ""
Write-Host "Terminé : release\Setup_CoffreFort_v1.0.0.exe" -ForegroundColor Green