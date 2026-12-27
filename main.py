# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import os
import subprocess
import sys
import tempfile

from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout,
    QVBoxLayout, QPushButton, QProgressBar, QMessageBox, QFileDialog, QLineEdit,
    QLabel, QPlainTextEdit, QCheckBox)

import dialogs
import pdfcore as core
from pdfcore import pdf
from viewer import Viewer


from PySide6.QtWidgets import QFrame,QToolButton,QButtonGroup
from PySide6.QtGui import QPainter,QFont,QIcon,QPixmap,QColor,QShortcut,QKeySequence
from PySide6.QtCore import QSize,QRectF
from editor import EditDialog


def symbol(code):
    art=QPixmap(50,50)
    art.fill(Qt.transparent)
    pen=QPainter(art)
    font=QFont("Segoe MDL2 Assets")
    font.setPixelSize(42)
    pen.setFont(font)
    pen.setPen(QColor("#134c81"))
    pen.drawText(art.rect(),Qt.AlignCenter,chr(code))
    pen.end()
    art.setDevicePixelRatio(2)
    return QIcon(art)


class Recognition(QThread):
    progress = Signal(int)

    def __init__(self, data, target):
        super().__init__()
        self.data, self.target = data, target
        self.error = ""

    def run(self):
        try:
            with tempfile.TemporaryDirectory() as folder:
                src = Path(folder)/"input.pdf"
                src.write_bytes(self.data)
                entry = "--ocr-worker" if getattr(sys,"frozen",False) else str(Path(__file__).with_name("ocr.py"))
                cmd = [sys.executable, entry, str(src), str(self.target)]
                with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True, errors="replace",
                                      creationflags=subprocess.CREATE_NO_WINDOW) as process:
                    messages = []
                    for line in process.stdout:
                        if line.strip().isdigit():
                            self.progress.emit(int(line))
                        else:
                            messages.append(line)
                    if process.wait():
                        self.error = "".join(messages)[-1200:] or "OCR process failed."
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.data = None


from commands import Commands
from workspace import Workspace
from PySide6.QtWidgets import QTabWidget
from PySide6.QtCore import QTimer
class Studio(Workspace,Commands,QMainWindow):
    def show_license(self):
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QPlainTextEdit
        dialog = QDialog(self)
        dialog.setWindowTitle("SmartPDF Studio 3.0.2 | License and source")
        dialog.resize(760, 550)
        layout = QVBoxLayout(dialog)
        text = QPlainTextEdit(dialog)
        text.setReadOnly(True)
        base = Path(__file__).resolve().parent
        text.setPlainText((base / "NOTICE.txt").read_text(encoding="utf-8")
                          + "\n\n" + (base / "LICENSE").read_text(encoding="utf-8"))
        layout.addWidget(text)
        dialog.exec()

    def __init__(self):
        super().__init__()
        self.resize(1160,820)
        self.dirty = False
        self.worker = None
        self.path = None
        self.files = dialogs.fonts()
        self.viewer = Viewer()
        self.viewer.canvas.clicked.connect(lambda x,y: self.guard(lambda: self.click(x,y)))
        self.viewer.status.connect(lambda s: self.statusBar().showMessage(s))
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        header = QWidget()
        header.setObjectName("header")
        layout.addWidget(header)
        bar = QHBoxLayout(header)
        bar.setContentsMargins(18,12,18,12)
        bar.addWidget(QLabel("<b style='font-size:19px'>SmartPDF Studio 3</b>"))
        bar.addWidget(QLabel("Built By Parmeshwar Kanhere"))
        bar.addStretch()
        self.controls = []

        def button(row, title, action, shortcut=None, needs=True):
            b = QPushButton(title)
            b.setCursor(Qt.PointingHandCursor)
            if shortcut:
                b.setShortcut(shortcut)
                b.setToolTip(shortcut)
            b.clicked.connect(lambda: self.guard(action))
            row.addWidget(b)
            if needs:
                self.controls.append(b)
                b.setEnabled(False)
            return b

        button(bar, "License", self.show_license, needs=False)
        self.undo_stack,self.redo_stack = [],[]
        self.saved_state = 0
        self.state_id = 0
        self.counter = 0
        self.setAcceptDrops(True)
        self.undo_button = button(bar,"Undo",lambda:self.history(True),"Ctrl+Z",False)
        self.redo_button = button(bar,"Redo",lambda:self.history(False),"Ctrl+Y",False)
        self.undo_button.setEnabled(False)
        self.redo_button.setEnabled(False)
        button(bar,"Open PDF",self.open_pdf,"Ctrl+O",False)
        button(bar,"Save",self.save_now,"Ctrl+S").setObjectName("primary")
        button(bar,"Save As",self.export,"Ctrl+Shift+S").setObjectName("primary")
        self.ribbon=QTabWidget()
        self.ribbon.setFixedHeight(126)
        layout.addWidget(self.ribbon)
        def section(name):
            tab=QWidget()
            self.ribbon.addTab(tab,name)
            row=QHBoxLayout(tab)
            row.setContentsMargins(10,3,10,4)
            row.setSpacing(3)
            return row
        tools=section("Home")
        def group(label):
            block=QVBoxLayout()
            block.setSpacing(2)
            row=QHBoxLayout()
            row.setSpacing(2)
            block.addLayout(row)
            name=QLabel(label)
            name.setAlignment(Qt.AlignCenter)
            name.setObjectName("category")
            block.addWidget(name)
            if tools.count():
                divider=QFrame()
                divider.setFrameShape(QFrame.VLine)
                divider.setObjectName("divider")
                tools.addWidget(divider)
            tools.addLayout(block)
            return row

        def tool(row,label,icon,action,key=None,needs=True):
            b=QToolButton()
            b.setText(label)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIconSize(QSize(25,25))
            b.setIcon(symbol(icon))
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(label+("   "+key if key else ""))
            if key:
                b.setShortcut(key)
            b.clicked.connect(lambda:self.guard(action))
            row.addWidget(b)
            if needs:
                self.controls.append(b)
                b.setEnabled(False)
            return b

        edit=group("EDIT")
        self.select=tool(edit,"View",0xE7B3,self.mode)
        self.edit=tool(edit,"Edit Text",0xE70F,self.mode,"Ctrl+E")
        self.add=tool(edit,"Add Text",0xE8D2,self.mode,"Ctrl+T")
        self.modes=QButtonGroup(self)
        for b in (self.select,self.edit,self.add):
            b.setCheckable(True)
            self.modes.addButton(b)
        self.edit.setChecked(True)
        self.quick=tool(edit,"Inline",0xE8C1,self.mode)
        self.quick.setCheckable(True)
        self.modes.addButton(self.quick)
        tool(edit,"Replace",0xE8AB,self.replace_all)
        tools.addStretch()
        tools=section("Pages")
        pages=group("PAGE LAYOUT")
        tool(pages,"Numbers",0xE8EF,lambda:self.stamp(True))
        tool(pages,"Header && Footer",0xE8A5,lambda:self.stamp(False))
        organize=group("ORGANIZE")
        tool(organize,"Merge",0xE8C8,self.merge,needs=False)
        tool(organize,"Split",0xE8C6,self.split)
        tools.addStretch()
        tools=section("Remove")
        row=group("CHOOSE CURRENT, CUSTOM OR ALL PAGES")
        for kind,title in (("Header","Header"),("Footer","Footer"),("Number","Page Numbers"),("Watermark","Watermark")):
            tool(row,"Remove "+title,0xE74D,lambda k=kind:self.remove(k))
        tools.addStretch()
        tools=section("Organize")
        row=group("PAGE MANAGEMENT")
        for name,icon in zip(("Rotate left","Rotate right","Reorder","Insert PDF","Insert blank","Duplicate","Delete"),
                              (0xE7AD,0xE7AD,0xE8CB,0xE8A5,0xE710,0xE8C8,0xE74D)):
            tool(row,name,icon,lambda a=name:self.pages(a))
        tools.addStretch()
        tools=section("Edit")
        row=group("IMAGES AND FORMS")
        tool(row,"Add Image",0xEB9F,lambda:self.arm("Add image"))
        tool(row,"Edit Image",0xE70F,lambda:self.arm("Edit image"))
        tool(row,"Fill Form",0xE9D2,self.form_fill)
        tool(row,"Watermark",0xE8A5,self.mark)
        tool(row,"Find and Replace",0xE8AB,self.replace_all)
        tools.addStretch()
        tools=section("Review")
        row=group("ANNOTATE AND COMPARE")
        for label,icon in zip(("Highlight","Underline","Draw","Comment","Stamp"),(0xE7E6,0xE8DC,0xE70F,0xE90A,0xE8FB)):
            tool(row,label,icon,lambda a=label:self.arm(a))
        tool(row,"Compare",0xE8C8,self.compare_files)
        tools.addStretch()
        tools=section("Convert")
        row=group("OFFICE EXPORT")
        tool(row,"Word",0xE8A5,lambda:self.convert(False))
        tool(row,"Excel",0xE80A,lambda:self.convert(True))
        tool(row,"Compress",0xE8B9,self.compress_file)
        scan=group("SCAN")
        self.scan=tool(scan,"Run OCR",0xE8FE,self.ocr)
        tools.addStretch()
        tools=section("Protect")
        row=group("PROTECTION")
        tool(row,"Password",0xE72E,self.encrypt)
        tool(row,"Redact",0xE75C,lambda:self.arm("Redact"))
        tools.addStretch()
        tools=section("Sign")
        row=group("CERTIFICATES")
        tool(row,"Sign PDF",0xE70F,lambda:self.signatures(False))
        tool(row,"Validate",0xE73E,lambda:self.signatures(True))
        tools.addStretch()
        tools=self.ribbon.widget(0).layout()
        tools.takeAt(tools.count()-1)
        view=group("VIEW")
        tool(view,"Fit Width",0xE9A9,self.fit)
        tool(view,"Zoom Out",0xE71F,lambda:self.viewer.zoom(1/1.2),"Ctrl+-")
        tool(view,"Zoom In",0xE8A3,lambda:self.viewer.zoom(1.2),"Ctrl+=")
        tools.addStretch()
        self.search=QLineEdit()
        self.search.setPlaceholderText("Find text   Ctrl+F")
        self.search.setMaximumWidth(190)
        self.search.setMinimumWidth(105)
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(lambda:self.guard(self.find_next))
        self.search.textChanged.connect(self.reset_find)
        tools.addWidget(self.search)
        self.search_key=QShortcut(QKeySequence.Find,self)
        self.search_key.activated.connect(lambda:(self.ribbon.setCurrentIndex(0),self.search.setFocus()))
        self.reset_find()
        self.hint=QLabel("Open a PDF or drag one into the workspace.")
        self.hint.setObjectName("hint")
        self.setup_tabs(layout)
        self.viewer.canvas.finished.connect(lambda pts:self.guard(lambda:self.gesture_done(pts)))
        self.escape=QShortcut(QKeySequence("Esc"),self)
        self.escape.activated.connect(self.mode)
        self.close_key=QShortcut(QKeySequence("Ctrl+W"),self)
        self.close_key.activated.connect(lambda:self.guard(lambda:self.close_tab(self.active)) if self.active>=0 else None)
        layout.addWidget(self.hint)
        layout.addWidget(self.viewer)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(195)
        self.statusBar().addPermanentWidget(self.progress)
        self.progress.hide()
        self.viewer.side.currentRowChanged.connect(lambda _:self.mode())
        self.tabs.setVisible(False)
        self.title()

    def title(self):
        name = self.path.name if self.path else "Offline PDF editor"
        self.tabs.setVisible(self.active>=0)
        if self.active>=0:
            self.tabs.setTabText(self.active,name+(" *" if self.dirty else ""))
            self.tabs.setTabToolTip(self.active,str(self.path))
        self.setWindowTitle("SmartPDF Studio 3.0.2   /   " + name + (" *" if self.dirty else ""))

    def guard(self, action):
        try:
            action()
        except Exception as exc:
            QMessageBox.warning(self,"SmartPDF Studio",str(exc) or type(exc).__name__)

    def target(self, name):
        path = QFileDialog.getSaveFileName(self,"Save PDF",str(name),"PDF (*.pdf)")[0]
        if path and not path.lower().endswith(".pdf"):
            path += ".pdf"
            if Path(path).exists():
                raise ValueError("File already exists. Select the full filename to confirm overwrite.")
        if path and self.worker and Path(path).resolve() == Path(self.worker.target).resolve():
            raise ValueError("OCR is writing to this path.")
        return path

    def modify(self, operation):
        # Commit only when every requested page succeeded.
        copy = pdf.open(stream=self.viewer.doc.tobytes(),filetype="pdf")
        try:
            operation(copy)
        except Exception:
            copy.close()
            raise
        self.commit_doc(copy)

    def reset_find(self):
        self.query=None
        self.hits=[]
        self.viewer.canvas.match=None
        self.viewer.canvas.update()

    def find_next(self):
        text=self.search.text().strip()
        if not self.viewer.doc or not text:
            return
        if self.query!=text:
            self.query=text
            self.hits=[(p.number,r) for p in self.viewer.doc for r in p.search_for(text)]
            self.current_hit=-1
        if not self.hits:
            self.statusBar().showMessage("No matches. For scans, run OCR first.")
            return
        self.current_hit=(self.current_hit+1)%len(self.hits)
        i,rect=self.hits[self.current_hit]
        self.viewer.side.setCurrentRow(i)
        r=rect*self.viewer.doc[i].rotation_matrix*self.viewer.scale
        self.viewer.canvas.match=QRectF(r.x0,r.y0,r.width,r.height)
        self.viewer.canvas.update()
        self.viewer.area.ensureVisible(int(r.x0),int(r.y0),70,70)
        self.statusBar().showMessage(f"Match {self.current_hit+1} of {len(self.hits)}   ·   Page {i+1}")

    def fit(self):
        v=self.viewer
        page=v.doc[v.side.currentRow()]
        v.zoom((v.area.viewport().width()-28)/page.rect.width/v.scale)

    def dragEnterEvent(self,event):
        urls=event.mimeData().urls()
        if len(urls)==1 and urls[0].toLocalFile().lower().endswith(".pdf"):
            event.acceptProposedAction()

    def dropEvent(self,event):
        path=event.mimeData().urls()[0].toLocalFile()
        self.guard(lambda:self.open_pdf(path))
        event.acceptProposedAction()

    def refresh_history(self):
        self.reset_find()
        self.dirty=self.state_id!=self.saved_state
        self.undo_button.setEnabled(bool(self.undo_stack))
        self.redo_button.setEnabled(bool(self.redo_stack))
        self.title()

    def snapshot(self):
        return self.viewer.doc.tobytes(),self.state_id,self.viewer.side.currentRow()

    def commit_doc(self,doc):
        self.undo_stack.append(self.snapshot())
        while len(self.undo_stack)>1 and (len(self.undo_stack)>20 or
                sum(len(x[0]) for x in self.undo_stack)>150*1024*1024):
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.counter+=1
        self.state_id=self.counter
        old_index=self.index
        self.viewer.load(doc,len(doc)!=self.viewer.side.count())
        self.viewer.side.setCurrentRow(min(old_index,len(doc)-1))
        self.mode()
        self.refresh_history()

    def history(self,back):
        src,dst=(self.undo_stack,self.redo_stack) if back else (self.redo_stack,self.undo_stack)
        if not src:
            return
        data,state,index=src[-1]
        doc=pdf.open(stream=data,filetype="pdf")
        dst.append(self.snapshot())
        src.pop()
        self.state_id=state
        old_index=self.index
        self.viewer.load(doc,len(doc)!=self.viewer.side.count())
        self.viewer.side.setCurrentRow(min(old_index,len(doc)-1))
        self.viewer.side.setCurrentRow(min(index,len(doc)-1))
        self.mode()
        self.refresh_history()

    def mode(self):
        canvas=self.viewer.canvas
        self.end_inline()
        self.action_mode=canvas.gesture=None
        canvas.points=[]
        canvas.editing=self.edit.isChecked() or self.quick.isChecked()
        canvas.hot=None
        canvas.update()
        canvas.setCursor(Qt.CrossCursor if self.add.isChecked() else Qt.ArrowCursor)
        if self.add.isChecked():
            message="Add Text   /   Click the page to place new text."
        elif self.quick.isChecked():
            message="Inline   /   Click text, type a replacement and press Enter. Esc cancels."
        elif self.select.isChecked():
            message="View   /   Choose Edit Text to change existing words."
        elif not canvas.targets:
            message="No editable text on this page. Run OCR, then open the searchable copy to correct scanned words."
        else:
            message="Edit Text   /   Click an outlined word or line to change it. Review the preview, then apply."
        self.hint.setText(message)

    def click(self,x,y):
        if not self.viewer.doc:
            self.open_pdf()
            return
        index = self.viewer.side.currentRow()
        page = self.viewer.doc[index]
        display = pdf.Point(x/self.viewer.scale,y/self.viewer.scale)
        point = display*page.derotation_matrix
        if self.add.isChecked():
            d = dialogs.Form(self,"Add text")
            editor = d.field("Text",QPlainTextEdit())
            choices = list(self.files)
            family = d.choice("Font file",choices,choices.index("arial") if "arial" in choices else 0)
            d.style_fields(14)
            if d.accept_input() and editor.toPlainText().strip():
                value = editor.toPlainText()
                size = d.size.value()
                font = pdf.Font(fontfile=str(self.files[family.currentText()]))
                width = max(font.text_length(line,fontsize=size) for line in value.split("\n"))
                bottom = display.y + size*(1.25*value.count("\n")-font.descender)
                if display.x+width > page.rect.width or bottom > page.rect.height or display.y < size*font.ascender:
                    raise ValueError("Text would be clipped. Move it, add line breaks or reduce size.")
                self.modify(lambda doc: core.draw(doc[index],point,value,font,size,d.rgb(),page.rotation))
                self.edit.setChecked(True)
                self.mode()
            return
        if self.select.isChecked():
            return
        item = self.viewer.canvas.hit(x,y)
        if not item:
            if not self.viewer.canvas.targets:
                if QMessageBox.question(self,"Scanned page","Recognize this document with OCR to edit scanned words?")==QMessageBox.Yes:
                    self.ocr()
            else:
                self.statusBar().showMessage("Click inside a dotted text outline.")
            return
        if self.quick.isChecked() and item[1].get("alpha",255):
            self.begin_inline(*item)
            return
        dialog=EditDialog(self,index,item[1])
        if dialog.exec() and dialog.result_data:
            self.commit_doc(pdf.open(stream=dialog.result_data,filetype="pdf"))
            self.statusBar().showMessage("Text updated. Ctrl+Z to undo or Ctrl+S to save a copy.")

    def stamp(self,numbers):
        args = dialogs.stamps(self,numbers)
        if args:
            self.modify(lambda doc: core.stamp(doc,*args))

    def merge(self):
        paths = dialogs.merge_list(self)
        if paths:
            dest = self.target("Merged.pdf")
            if dest:
                if Path(dest).resolve() in [Path(p).resolve() for p in paths]:
                    raise ValueError("Choose a separate output file.")
                with core.combine(paths) as result:
                    core.save(result,dest)
                self.statusBar().showMessage("Merged into "+dest)

    def split(self):
        if not self.allow_plain_export():
            return
        d = dialogs.Form(self,"Split PDF")
        spec = d.field("Ranges",QLineEdit())
        spec.setPlaceholderText("1-3, 5, 7-9")
        each = QCheckBox("Extract every page separately")
        each.toggled.connect(spec.setDisabled)
        d.form.addRow(each)
        if d.accept_input():
            doc = self.viewer.doc
            if not each.isChecked() and not spec.text().strip():
                raise ValueError("Enter one range per output, separated by commas.")
            ranges = [[i] for i in range(len(doc))] if each.isChecked() else core.groups(spec.text(),len(doc))
            folder = QFileDialog.getExistingDirectory(self,"Choose output folder")
            if folder:
                dest = core.split(doc,ranges,folder,self.path.stem)
                self.statusBar().showMessage("Saved files in "+str(dest))

    def ocr(self):
        from ocr import engine
        engine()
        if not self.allow_plain_export():
            return
        dest=self.destination_copy("searchable")
        if dest:
            if Path(dest).resolve() == self.path.resolve():
                raise ValueError("Select a new file for the searchable copy.")
            self.worker = Recognition(self.viewer.doc.tobytes(),dest)
            self.progress.setRange(0,len(self.viewer.doc))
            self.progress.setValue(0)
            self.progress.show()
            self.scan.setEnabled(False)
            self.worker.progress.connect(self.progress.setValue)
            self.worker.finished.connect(self.completed)
            self.worker.start()

    def completed(self):
        job = self.worker
        self.worker = None
        self.progress.hide()
        self.scan.setEnabled(self.active>=0)
        job.deleteLater()
        if job.error:
            QMessageBox.warning(self,"OCR failed",job.error)
        else:
            if QMessageBox.question(self,"Searchable PDF saved",job.target+"\n\nOpen the searchable copy for editing?")==QMessageBox.Yes:
                self.guard(lambda:self.open_pdf(job.target))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--ocr-worker"]:
        from ocr import searchable
        try:
            searchable(*sys.argv[2:])
        except Exception as exc:
            sys.exit(str(exc))
        sys.exit(0)
    if sys.argv[1:2] == ["--self-test"]:
        import unittest
        import test_studio,test_office
        with open("SmartPDF-tests.log", "w", encoding="utf-8") as log:
            suite = unittest.defaultTestLoader.loadTestsFromModule(test_studio)
            suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_office))
            if os.environ.get("SMARTPDF_TEST_FIXTURES"):
                import test_pictures
                suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_pictures))
            result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
        sys.exit(int(not result.wasSuccessful() or bool(result.skipped)))
    app = QApplication(sys.argv)
    app.setApplicationName("SmartPDF Studio")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("studio.ico"))))
    app.setStyle("Fusion")
    app.setStyleSheet(Path(__file__).with_name("studio.qss").read_text())
    window = Studio()
    window.show()
    QTimer.singleShot(250,window.recover_files)
    if len(sys.argv)==2 and sys.argv[1].lower().endswith(".pdf"):
        window.guard(lambda:window.open_pdf(sys.argv[1]))
    sys.exit(app.exec())
