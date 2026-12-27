# How SmartPDF Studio was built with Codex

The product brief came from an office workflow. The user specified offline editing, Windows installation, precise date and price corrections, and later requested page-specific removal and image fixes. Codex implemented the Python modules, built Windows packages, ran tests and investigated failures. This is a retrospective account of development, not a transcript or proof of workshop attendance.

## One bug worth reproducing

A PDF may draw one graphic multiple times. Changing the underlying image globally can change a second page. On a scan, removing everything in a rectangle can also damage the page underneath.

The fix in office.py identifies a separate drawing operation by its resource and placement. It preserves the order of other drawings and checks the remaining images. Full-page backgrounds are protected. Ambiguous overlapping images can be refused.

An early add/remove cycle restored the text and image list but still changed rendered pixels. An unused transparent image resource affected rendering. The implementation isolates resource dictionaries and removes eligible unused image references. The regression compares a rendered page hash, extracted text and image placement data with the initial state after a full add, resize, replace and remove cycle.

## Evidence and scope

- test_pictures.py uses the two-page native estimate and searchable scan. Both have a separate blue graphic. The tests cover cancellation, undo, redo, save, reopen and editing the existing graphic. They check other pages and input checksums.
- test_studio.py covers text, numeric changes, page markings, split and merge, viewer and OCR.
- test_office.py covers image layers, forms and graphics, page operations, exports and a disposable certificate.
- The animated preview captures five Qt window states from the native document test. File pickers are scripted. It is a demonstration of results, not a recording of a live workshop.
- The test environment used existing local packages on Windows. A fresh machine installation has not been verified here. Deprecation warnings in signing dependencies are retained for follow-up.

## Code map

main.py and commands.py connect ribbon actions to the viewer. workspace.py manages tabs, recovery and saves. editor.py, digits.py and pdfcore.py implement span and number editing. office.py handles page operations, graphics, export and signing. ocr.py runs in a separate process. PySide6 provides the desktop UI and PyMuPDF renders and edits the PDF.

## Dependencies and release review

requirements.txt lists the direct packages. Tesseract is a separate OCR engine. No Python runtime, installer, Tesseract binaries or office documents are distributed in this archive. Review dependency terms before redistribution, including [PyMuPDF licensing](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright). The application uses AGPL-3.0-only. See THIRD-PARTY.md.
