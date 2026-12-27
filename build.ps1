# SPDX-License-Identifier: AGPL-3.0-only
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$compiler = $env:ISCC
if (!$compiler) { $compiler = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" }
if (!(Test-Path $compiler)) { throw 'Set ISCC to the Inno Setup compiler.' }
$changes = git status --porcelain
if ($LASTEXITCODE -or $changes) { throw 'Use a clean committed checkout.' }
$env:SMARTPDF_TEST_FIXTURES = (Resolve-Path demo).Path
& $python main.py --self-test
if ($LASTEXITCODE) { throw 'Tests failed or skipped. Check SmartPDF-tests.log.' }
& $python -m PyInstaller --noconfirm SmartPDFStudio.spec
if ($LASTEXITCODE) { throw 'Packaging failed.' }
git archive --format=zip --output=dist/SmartPDF-source.zip HEAD
if ($LASTEXITCODE) { throw 'Source archive failed.' }
& $compiler setup.iss
if ($LASTEXITCODE) { throw 'Installer compilation failed.' }
Get-FileHash dist\SmartPDFStudio-Office-3.0.2.exe,dist\SmartPDF-source.zip
