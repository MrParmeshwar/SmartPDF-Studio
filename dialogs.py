# SPDX-License-Identifier: AGPL-3.0-only
import os
from pathlib import Path
from PySide6.QtWidgets import (QDialog, QFormLayout, QDialogButtonBox, QLineEdit,
    QComboBox, QSpinBox, QPushButton, QColorDialog, QListWidget, QFileDialog,
    QAbstractItemView, QLabel)
from PySide6.QtGui import QColor
from pdfcore import normalize


def fonts():
    result = {}
    for root in (Path(os.environ["WINDIR"])/"Fonts",
                 Path(os.environ["LOCALAPPDATA"])/"Microsoft/Windows/Fonts"):
        for f in root.glob("*"):
            if f.suffix.lower() in (".ttf", ".otf"):
                result[f.stem] = f
    return dict(sorted(result.items(), key=lambda kv: kv[0].lower()))


def candidates(span, files):
    name = normalize(span["font"])
    flags = span["flags"]
    style = {0:"", 16:"bd", 2:"i", 18:"bi"}[flags & 18]
    stem = "cour" if flags & 8 else "times" if flags & 4 else "arial"
    family = name.removesuffix("mt").replace("bold","").replace("italic","")
    aliases = {"timesnewroman":"times", "couriernew":"cour", "calibri":"calibri",
               "segoeui":"segoeui", "arial":"arial", "cambria":"cambria"}
    root = aliases.get(family, family)
    variants = {"segoeuisemibold":"seguisb","segoeuibold":"segoeuib","arialnarrow":"arialn",
                "arialnarrowbold":"arialnb","timesnewromanps":"times","tahomabold":"tahomabd"}
    for key in (name, variants.get(name,""), root+style, root+style.replace("bd","b"), stem+style, "seguisym"):
        for label, path in files.items():
            if normalize(label) == key:
                yield path


class Form(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(420)
        self.form = QFormLayout(self)
        self.form.setSpacing(12)
        self.form.setContentsMargins(22,22,22,22)

    def field(self, label, widget):
        self.form.addRow(label, widget)
        return widget

    def choice(self, label, options, default=0):
        box = self.field(label, QComboBox())
        box.addItems(list(options))
        box.setCurrentIndex(default)
        return box

    def number(self, label, value, low=1, high=500):
        box = self.field(label, QSpinBox())
        box.setRange(low, high)
        box.setValue(value)
        return box

    def style_fields(self, size):
        self.size = self.number("Size (pt)", size)
        self.color = self.field("Color", QPushButton("#182438"))
        self.color.clicked.connect(self.pick)

    def pick(self):
        value = QColorDialog.getColor(QColor(self.color.text()), self)
        if value.isValid():
            self.color.setText(value.name())

    def rgb(self):
        return QColor(self.color.text()).getRgbF()[:3]

    def accept_input(self):
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.form.addRow(buttons)
        return self.exec()


def stamps(parent, numbers):
    d = Form(parent, "Page numbers" if numbers else "Header & footer")
    if numbers:
        pos = d.choice("Position", [f"{v} {h}" for v in ("Top","Bottom")
                                   for h in ("left","center","right")], 4)
        fmt = d.choice("Format", ["1", "Page 1", "1 of N"])
        first = d.number("Start at", 1, 0, 9999999)
    else:
        d.form.addRow(QLabel("Use {page}, {total} and {date} for dynamic values."))
        fields = [d.field(f"{v} {h}", QLineEdit()) for v in ("Header","Footer")
                  for h in ("left","center","right")]
    spec = d.field("Pages", QLineEdit())
    spec.setPlaceholderText("All pages or 1-3, 5, 7-9")
    margin = d.number("Margin (pt)", 24, 0)
    d.style_fields(11)
    if d.accept_input():
        if numbers:
            slots = [""]*6
            slots[pos.currentIndex()] = ["{page}", "Page {page}", "{page} of {total}"][fmt.currentIndex()]
        else:
            slots = [f.text() for f in fields]
        if any(slots):
            return spec.text(), slots, d.size.value(), d.rgb(), margin.value(), first.value() if numbers else None


def merge_list(parent):
    d = Form(parent, "Merge PDFs")
    items = QListWidget()
    items.setDragDropMode(QAbstractItemView.InternalMove)
    d.form.addRow(QLabel("Drag files into the desired page order."))
    d.form.addRow(items)
    add, remove = QPushButton("Add PDFs"), QPushButton("Remove selected")
    d.form.addRow(add, remove)
    add.clicked.connect(lambda: items.addItems(QFileDialog.getOpenFileNames(
        d, "Select PDFs", "", "PDF (*.pdf)")[0]))
    remove.clicked.connect(lambda: items.takeItem(items.currentRow()))
    if d.accept_input():
        if items.count() < 2:
            raise ValueError("Select at least two PDFs.")
        return [items.item(i).text() for i in range(items.count())]
