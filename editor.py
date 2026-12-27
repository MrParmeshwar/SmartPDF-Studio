# SPDX-License-Identifier: AGPL-3.0-only
"""Preview replacements against a private document copy before committing."""
from pathlib import Path
from collections import Counter

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QDialog, QLabel, QVBoxLayout, QHBoxLayout, QLineEdit,
                               QPushButton, QComboBox, QDoubleSpinBox)
import dialogs
import pdfcore as core
from pdfcore import pdf


def scanned(span):
    return not span.get("alpha",255) or not (span.get("char_flags",8) & 24)


def scan_bounds(page, span):
    # Tesseract often includes trailing whitespace in the reported word rectangle.
    for block in page.get_text("rawdict", flags=pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines",[]):
            for part in line["spans"]:
                if part["origin"] == span["origin"]:
                    chars = [c for c in part["chars"] if c["c"].strip()]
                    if chars:
                        rect = pdf.Rect(chars[0]["bbox"])
                        for char in chars[1:]:
                            rect.include_rect(char["bbox"])
                        return rect
    return pdf.Rect(span["bbox"])


def correct_scan(page, span, value, font, size):
    if span["direction"] != (1.,0.) or span["font"] != "GlyphLessFont":
        raise ValueError("Only horizontal Tesseract words can be corrected here.")
    rect = scan_bounds(page,span)
    mask = rect + (-.35,-.45,.35,.9)
    if any(page.annots(types=[pdf.PDF_ANNOT_REDACT])) or any(
            mask.intersects(x["from"]*page.derotation_matrix) for x in page.get_links()):
        raise ValueError("Resolve overlapping links or pending redactions first.")
    before = list(core.spans(page))
    before.remove(span)
    expected = Counter(x["text"].strip() for x in before if x["text"].strip())
    if any(mask.intersects(x["bbox"]) and x["text"].strip() and not scanned(x) for x in before):
        raise ValueError("This scan region overlaps native text.")
    page.add_redact_annot(mask,fill=(1,1,1),cross_out=False)
    page.apply_redactions(images=2,graphics=0,text=0)
    remaining = Counter(x["text"].strip() for x in core.spans(page) if x["text"].strip())
    if remaining != expected:
        raise ValueError("The selected word overlaps another OCR word. Edit a different region.")
    if value.strip():
        size = min(size,rect.width/max(.001,font.text_length(value,fontsize=1)))
        if size < 4:
            raise ValueError("Use a shorter word to fit the scanned area.")
        core.draw(page,(rect.x0,rect.y1-.4),value,font,size,(0,0,0))
        if not any(core.comparable(s["text"]).strip()==core.comparable(value).strip()
                   for s in core.spans(page) if not scanned(s)):
            raise ValueError("Could not verify the new word.")
    return size


def prepare(doc,index,span,value,files,choice=None,size=None):
    page = doc[index]
    if scanned(span):
        font = pdf.Font(fontfile=str(files[choice])) if choice else pdf.Font("helv")
        used = correct_scan(page,span,value,font,size or span["size"])
        return f"Scan correction  ·  {font.name}  ·  {used:.1f} pt  ·  White background"
    if not choice and size is None and core.exact_digits(page,span,value):
        return "Original PDF font and character positions"
    if choice:
        font = pdf.Font(fontfile=str(files[choice]))
        fallback = False
    else:
        font,fallback = core.resolve(page,span,value,dialogs.candidates(span,files))
    core.replace(page,span,value,font,size)
    if not value.strip():
        return "Delete the selected text"
    source = "Substitute font" if fallback else "Selected font" if choice else "PDF font"
    return f"{source}  ·  {font.name}  ·  {size or span['size']:.2f} pt"


def crop(page,span):
    box = pdf.Rect(span["bbox"])*page.rotation_matrix
    cx,cy=(box.x0+box.x1)/2,(box.y0+box.y1)/2
    width = min(page.rect.width,max(box.width+95,175))
    left = min(max(0,cx-width/2),page.rect.width-width)
    height = max(40,box.height+18)
    clip = pdf.Rect(left,cy-height/2,left+width,cy+height/2) & page.rect
    zoom = min(630/clip.width,123/clip.height)
    img = page.get_pixmap(matrix=pdf.Matrix(zoom,zoom),clip=clip)
    return QPixmap.fromImage(QImage(img.samples,img.width,img.height,img.stride,QImage.Format_RGB888).copy())


class EditDialog(QDialog):
    def __init__(self,parent,index,span):
        super().__init__(parent)
        self.index,self.span,self.files = index,span,parent.files
        self.data = parent.viewer.doc.tobytes()
        self.result_data = None
        self.setWindowTitle("Correct scanned word" if scanned(span) else "Edit existing text")
        self.setMinimumWidth(675)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20,18,20,18)
        layout.setSpacing(10)
        layout.addWidget(QLabel("Original   /   "+span["font"]+f"   ·   {span['size']:.2f} pt"))
        original = QLabel()
        original.setAlignment(Qt.AlignCenter)
        original.setPixmap(crop(parent.viewer.doc[index],span))
        layout.addWidget(original)
        if scanned(span):
            layout.addWidget(QLabel("This replaces image pixels on white paper. Check for leftover ink or covered lines."))
        self.original = span["text"].strip() if scanned(span) else span["text"]
        self.edit = QLineEdit(self.original)
        self.edit.setObjectName("replacement")
        self.edit.setClearButtonEnabled(True)
        self.edit.setPlaceholderText("Leave empty to delete this text")
        layout.addWidget(self.edit)
        row = QHBoxLayout()
        self.family = QComboBox()
        self.family.addItem("Auto • Helvetica" if scanned(span) else "Match original font")
        self.family.addItems(list(self.files))
        self.size = QDoubleSpinBox()
        self.size.setRange(.1,2000)
        self.size.setValue(span["size"])
        self.initial_size = self.size.value()
        self.size.setSuffix(" pt")
        row.addWidget(self.family,1)
        row.addWidget(self.size)
        layout.addLayout(row)
        self.info = QLabel("Type a replacement to preview your change.")
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.PlainText)
        layout.addWidget(self.info)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(125)
        self.preview.setObjectName("proof")
        layout.addWidget(self.preview)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.apply = QPushButton("Apply change")
        self.apply.setObjectName("primary")
        self.apply.setDefault(True)
        self.apply.clicked.connect(self.commit)
        self.apply.setEnabled(False)
        actions.addWidget(self.apply)
        layout.addLayout(actions)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.update_preview)
        self.family.currentIndexChanged.connect(self.schedule)
        self.size.valueChanged.connect(self.schedule)
        self.edit.textChanged.connect(self.schedule)
        self.edit.returnPressed.connect(self.commit)
        self.edit.selectAll()
        self.edit.setFocus()

    def schedule(self):
        self.result_data = None
        self.apply.setEnabled(False)
        self.info.setText("Preparing preview…")
        self.preview.clear()
        self.timer.start(280)

    def update_preview(self):
        self.timer.stop()
        value = self.edit.text()
        choice = self.family.currentText() if self.family.currentIndex() else None
        size = self.size.value() if self.size.value()!=self.initial_size else None
        if value==self.original and not choice and size is None:
            self.info.setText("Type a replacement to preview your change.")
            return
        try:
            with pdf.open(stream=self.data,filetype="pdf") as doc:
                message = prepare(doc,self.index,self.span,value,self.files,choice,size)
                self.preview.setPixmap(crop(doc[self.index],self.span))
                self.result_data = doc.tobytes(garbage=1)
                self.info.setText(message)
                self.apply.setEnabled(True)
        except Exception as exc:
            self.info.setText(str(exc) or "Cannot safely edit this text.")

    def commit(self):
        if self.timer.isActive():
            self.update_preview()
        if self.result_data:
            self.accept()
