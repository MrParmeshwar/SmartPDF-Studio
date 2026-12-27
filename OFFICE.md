# Windows office pilot

Version 3.0.2 is an unsigned per-user installer for Windows x64. Pilot it on a non-production account with fictional files first. No service, admin install, PDF association or automatic update is required. Do not disable endpoint protection. Obtain IT approval, verify the released SHA-256 digest and plan updates before wider use.

## Installation

1. Save and close earlier versions. Recovery folders are version-specific. The installer leaves older version folders in place and updates shortcuts. Maintain a backup of original PDFs.
2. For OCR, install an IT-approved Tesseract 5 x64 package with English data and PDF support. Set TESSERACT_CMD to the full trusted executable path if it is outside a standard Tesseract-OCR directory. See [Tesseract documentation](https://tesseract-ocr.github.io/tessdoc/Installation.html). Version 3.0.2 uses the system engine instead of shipping a second native runtime.
3. Run SmartPDFStudio-Office-3.0.2.exe. Choose the desktop icon if wanted. Silent deployment from PowerShell under the intended user's account:

       $p = Start-Process .\SmartPDFStudio-Office-3.0.2.exe -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS=desktopicon' -Wait -PassThru
       $p.ExitCode

4. Check the title and License dialog. Use the demo PDFs to test OCR, date editing, headers and save/reopen. From a writable test directory set SMARTPDF_TEST_FIXTURES to the absolute demo directory and run the installed executable with --self-test using Start-Process -Wait -PassThru. Require exit 0 and all 18 tests in SmartPDF-tests.log.
5. Use the Start menu uninstaller or unins000.exe under the installation folder if registration was restricted. Reinstall a previous approved version to roll back. Keep user documents separate.

## Data and trust

Treat PDFs as untrusted input. Use a standard Windows account and patched libraries. Do not process unknown attachments on a sensitive machine. This is a local editor, not an isolated viewer. Recovery PDFs may contain sensitive content in %LOCALAPPDATA%\SmartPDF Studio\Recovery. Apply workstation encryption, access controls and retention rules. Check temporary and recovery storage before decommissioning. Never use a white rectangle as redaction. Review exported files, OCR numbers and digital signatures independently.

## Build from a clean Git checkout

Install Git, Python 3.12 x64, Tesseract as above and Inno Setup 6. In PowerShell run the following from the repository root.

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt PyInstaller==6.22.3
    .\build.ps1

The script uses a clean committed checkout so the source ZIP matches the application. It runs tests, builds a directory of replaceable libraries, archives the application source, and invokes ISCC. Set ISCC to the compiler path if it is outside the default location. To build from the source ZIP, first initialize a local Git repository and commit the extracted tree. Do not publish binaries until the review in THIRD-PARTY.md is complete.
