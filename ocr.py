# SPDX-License-Identifier: AGPL-3.0-only
"""Run in a separate interpreter to keep MuPDF isolated from Qt's viewer."""
import os
from pathlib import Path
import shutil
import time
import sys

from PIL import Image
import pytesseract
from pdfcore import pdf, save


def engine():
    options = [
        os.getenv("TESSERACT_CMD"),
        Path(__file__).parent/"Tesseract-OCR"/"tesseract.exe",
        Path(os.environ["LOCALAPPDATA"])/"Programs"/"Tesseract-OCR"/"tesseract.exe",
        Path.home()/"AppData"/"Local"/"Programs"/"Tesseract-OCR"/"tesseract.exe",
        Path(os.environ["ProgramFiles"])/"Tesseract-OCR"/"tesseract.exe",
        shutil.which("tesseract")]
    exe = next((str(x) for x in options if x and Path(x).is_file()), None)
    if not exe:
        raise RuntimeError("Tesseract OCR was not found. Install it with English data "
                           "and add its folder to PATH, or set TESSERACT_CMD to tesseract.exe.")
    pytesseract.pytesseract.tesseract_cmd = exe


def searchable(source, target):
    engine()
    found = 0
    with pdf.open(source) as doc:
        for index, page in enumerate(doc):
            rotation = page.rotation
            scale = min(300/72, (24000000/page.rect.get_area())**.5)
            pix = page.get_pixmap(matrix=pdf.Matrix(scale, scale), colorspace=pdf.csGRAY, annots=False)
            img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
            for attempt in range(3):
                try:
                    data = pytesseract.image_to_pdf_or_hocr(
                        img, extension="pdf", lang="eng", timeout=300,
                        config=f"--dpi {max(70,round(scale*72))} -c textonly_pdf=1")
                    break
                except (PermissionError, pytesseract.TesseractError) as exc:
                    if attempt == 2 or "permission denied" not in str(exc).lower():
                        raise
                    time.sleep(.25*(attempt+1))
            existing = [pdf.Rect(w[:4])*page.rotation_matrix for w in page.get_text("words")]
            with pdf.open(stream=data, filetype="pdf") as layer:
                overlay = layer[0]
                # Avoid duplicating native text on mixed pages.
                matrix = page.rect.torect(overlay.rect)
                for rect in existing:
                    overlay.add_redact_annot(rect*matrix, fill=False)
                if existing:
                    overlay.apply_redactions()
                if overlay.get_text().strip():
                    page.set_rotation(0)
                    page.show_pdf_page(page.rect, layer, 0, rotate=rotation, keep_proportion=False)
                    found += 1
            page.set_rotation(rotation)
            print(index+1, flush=True)
        if not found:
            raise ValueError("No additional English text detected. No file was written.")
        save(doc, target)


if __name__ == "__main__":
    try:
        searchable(*sys.argv[1:])
    except Exception as exc:
        sys.exit(str(exc))
