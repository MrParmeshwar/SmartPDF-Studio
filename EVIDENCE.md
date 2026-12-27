# Build with Codex · SmartPDF Studio 3.0.2

**Project lead:** Parmeshwar Kanhere. **Coding assistance:** OpenAI Codex generated the implementation, tests and packaging. This is a retrospective summary. It does not attest to live attendance, specific model settings, timing or manual coding.

## Understand

An office user needs to correct a date in a PDF, edit an image on a scan and search the result locally. Editing a full-page scan as though it were an ordinary image could erase the document.

## Plan

The participant specified Windows, offline use, text styling, OCR and page operations. Follow-up requests covered visible Save, removing headers from selected pages, existing text editing and image handling. The demonstration uses fictional files.

## Build

Codex implemented the PySide6 UI, PyMuPDF operations and Tesseract worker. The participant requested an open-source office release. Version 3.0.2 adds an in-app license, replaceable shared libraries and a source archive in the installer.

## Test

See [the test output](TESTS.txt) and [how to reproduce it](README.md). Compare the original image lists, page renders and text after an add/remove cycle. The picture tests use disposable copies and verify save, reopen, undo and redo.

## Review

A small pixel difference remained after deleting a picture. Codex isolated unused image resources and graphics wrappers, then reran the comparison. [Details](BUILD.md). Automated tests do not establish reliability on every PDF. Independent review and real office pilot feedback remain outstanding.

## Document

[Walkthrough](demo/walkthrough.gif) · [Quick start](QuickStart.txt) · [License](LICENSE) · [Deployment](OFFICE.md). No private documents or participant screenshots are required to run the demo.

## Ship

Run from source on Windows. A per-user pilot installer can be built using build.ps1. Public binary distribution is pending dependency review. This record does not claim a public release or competition submission.

## Automate

The read-only [Windows workflow](.github/workflows/tests.yml) installs dependencies and runs the self-test on pushes and pull requests. GitHub-hosted execution requires publication and has not been verified locally.
