# SmartPDF Studio
**Windows desktop editor · Version 3.0.2 · Built By Parmeshwar Kanhere**

[License](LICENSE) · [Codex evidence](EVIDENCE.md) · [Office deployment](OFFICE.md) · [Contributing](CONTRIBUTING.md)

A training coordinator needs to correct a workshop date, add a graphic and find a reference in a paper scan. The source document is missing and the files need to stay on the office computer. SmartPDF Studio handles those tasks locally.

![Actual Qt test run showing a chart added, resized, replaced and removed](demo/walkthrough.gif)

The walkthrough uses a disposable copy of the fictional Riverbend estimate. The small blue mark at the top left stays in place while the larger graphic changes.

## Run from source

Use Windows x64 and Python 3.12. In PowerShell from this folder run

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe main.py demo\native.pdf

Install Tesseract 5 with English data and PDF support for OCR. Put it on PATH or set the following variable before launching or testing, adjusting the path to match the installation.

    $env:TESSERACT_CMD = 'C:\Program Files\Tesseract-OCR\tesseract.exe'

Setup may need internet access. Editing and OCR run locally. The installer instructions in [QuickStart](QuickStart.txt) apply to the separate Windows release. This repository contains source and examples only.

## Try it in 90 seconds

1. **Correct a date.** Use Save As to work outside the demo folder. Choose Home → Inline and change 12/06/2026 to 15/06/2026. Press Enter. Compare the baseline and surrounding text, then undo and redo.
2. **Check the scan.** Open [paper.pdf](demo/paper.pdf). Choose Convert → Run OCR and save elsewhere. Open the result and use Ctrl+F to find 2048. A precomputed [searchable copy](demo/scan.pdf) is included.
3. **Test image isolation.** On a copy of the searchable scan, use Edit → Add Image to place first.png beside the date. Use Edit Image to resize it, replace it with second.jpg and remove it. Search again. The page image and searchable reference should remain.
4. **Test page scope.** Add a footer with Page {page} of {total} to both pages. Remove it from the current page only. Check page two, save and reopen.

## Reproduce the tests

    $env:SMARTPDF_TEST_FIXTURES = (Resolve-Path .\demo).Path
    .\.venv\Scripts\python.exe -m unittest -v

Expect 18 passing tests with Tesseract installed and the fixture path set. Check for skips. [Recorded output](TESTS.txt) includes package versions and a dependency warning. Qt tests use a headless window and scripted file selections. They exercise the tool buttons, page canvas, history and saved documents. [Development notes](BUILD.md) explain the regression and test coverage.

## Boundaries

- Text editing works on spans. Missing glyphs may need a fallback font. Confirm dates and amounts visually. A scan cannot supply the original font.
- Full-page scans are protected. A picture flattened into the background has no separate object to select.
- OCR uses English and can misread digits. Keep the original and compare results.
- Save overwrites the current file. Recovery snapshots may remain locally. Editing signed files may invalidate signatures.
- The demo files are fictional. Use authorized documents only.

## License and provenance

Original project materials are offered under [GNU AGPL version 3 only](LICENSE), without warranty. See [notices](NOTICE.txt) and [dependency inventory](THIRD-PARTY.md). Parmeshwar Kanhere specified the product and workflows. OpenAI Codex generated the implementation and helped package, test and document it. No claim of manual authorship of the generated code is made.

Use requirements-lock.txt for the tested Windows dependency snapshot. To build the office installer see [OFFICE.md](OFFICE.md). The last step of a release is a separate review of third-party source availability and notices before publishing binaries.
