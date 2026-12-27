# SPDX-License-Identifier: AGPL-3.0-only
"""Ribbon commands for SmartPDF Studio."""
from pathlib import Path
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QFileDialog,QInputDialog,QLineEdit,QMessageBox,QPlainTextEdit,
    QListWidget,QListWidgetItem,QAbstractItemView,QPushButton,QLabel,QWidget,QHBoxLayout,
    QCheckBox,QComboBox)
from PySide6.QtGui import QShortcut,QKeySequence
import office
import editor
from dialogs import Form
from pdfcore import pdf,spans,groups,save


def choices(parent,title,labels,checked=True):
    d=Form(parent,title)
    items=QListWidget()
    items.setMinimumSize(590,300)
    items.setSelectionMode(QAbstractItemView.ExtendedSelection)
    for label in labels:
        item=QListWidgetItem(label,items)
        item.setSelected(checked)
    d.form.addRow(QLabel("Select rows to apply. Hold Ctrl or Shift for multiple selections."))
    d.form.addRow(items)
    all_button=QPushButton("Select all")
    none=QPushButton("Clear")
    all_button.clicked.connect(items.selectAll)
    none.clicked.connect(items.clearSelection)
    d.form.addRow(all_button,none)
    return sorted(items.row(item) for item in items.selectedItems()) if d.accept_input() else []


class Commands:
    @property
    def index(self):
        return self.viewer.side.currentRow()

    @property
    def doc(self):
        return self.viewer.doc

    def allow_plain_export(self):
        return not self.password or QMessageBox.question(self,"Unencrypted output",
            "This operation creates an unencrypted copy. Continue?",defaultButton=QMessageBox.No)==QMessageBox.Yes

    def destination_copy(self,tag):
        path=self.target(self.path.with_stem(self.path.stem+'_'+tag))
        if path and Path(path).resolve() in [self.source_path(i) for i in range(len(self.states))]:
            raise ValueError("Choose a separate output file.")
        return path

    def scope(self,d):
        which=d.choice("Apply to",["Current page","Custom pages","All pages"])
        field=d.field("Range",QLineEdit())
        field.setPlaceholderText("1-3, 5, 7-9")
        field.setEnabled(False)
        which.currentIndexChanged.connect(lambda i:field.setEnabled(i==1))
        def indices():
            if which.currentIndex()==0:
                return [self.index]
            if which.currentIndex()==1 and not field.text().strip():
                raise ValueError("Enter pages for the custom range.")
            return office.selected(field.text() if which.currentIndex()==1 else "",len(self.doc))
        return indices

    def remove(self,kind):
        d=Form(self,"Remove "+kind.lower())
        pages=self.scope(d)
        legacy=d.field("Older PDFs",QCheckBox("Review existing text near the page edge"))
        legacy.setVisible(kind!='Watermark')
        if not d.accept_input():
            return
        indices=pages()
        if not legacy.isChecked():
            self.modify(lambda doc:office.remove_marks(doc,indices,kind))
            return
        hits=[]
        for i in indices:
            p=self.doc[i]
            for s in spans(p):
                rect=pdf.Rect(s["bbox"])*p.rotation_matrix
                if not s["text"].strip() or editor.scanned(s):
                    continue
                if ((kind!="Footer" and rect.y0<p.rect.height*.18) or
                    (kind!="Header" and rect.y1>p.rect.height*.82)):
                    hits.append((i,s))
        if not hits:
            raise ValueError("No editable edge text on these pages.")
        picked=choices(self,"Remove only selected text",[f"Page {i+1}    {s['text']}" for i,s in hits],False)
        if picked:
            self.modify(lambda doc:office.remove_legacy(doc,[hits[i] for i in picked]))

    def mark(self):
        d=Form(self,"Watermark")
        text=d.field("Text",QLineEdit("CONFIDENTIAL"))
        pages=self.scope(d)
        opacity=d.number("Opacity (%)",20,1,100)
        d.style_fields(38)
        if d.accept_input() and text.text().strip():
            self.modify(lambda doc:office.watermark(doc,pages(),text.text(),d.size.value(),d.rgb(),opacity.value()/100))

    def pages(self,action):
        d=Form(self,action)
        if action=="Reorder":
            field=d.field("New order",QLineEdit())
            field.setPlaceholderText("List every page once, e.g. 3,1-2")
            pages=lambda:[i for r in groups(field.text(),len(self.doc)) for i in r]
        elif action.startswith("Insert"):
            pages=lambda:[self.index]
        else:
            pages=self.scope(d)
        before=d.number("Before page",self.index+1,1,len(self.doc)+1)
        before.setEnabled(action.startswith("Insert"))
        if action.startswith("Insert"):
            d.form.addRow(QLabel(f"Use {len(self.doc)+1} to append at the end."))
        if not d.accept_input():
            return
        indices=pages()
        src=None
        if action=="Insert PDF":
            src=QFileDialog.getOpenFileName(self,"Insert PDF","","PDF (*.pdf)")[0]
            if not src:
                return
        if action=="Delete" and QMessageBox.question(self,"Delete pages",f"Remove {len(indices)} pages?")!=QMessageBox.Yes:
            return
        self.modify(lambda doc:office.move_pages(doc,indices,action,before.value(),src))

    def replace_all(self):
        d=Form(self,"Find and replace")
        find=d.field("Match case",QLineEdit(self.search.text()))
        replacement=d.field("Replace with",QLineEdit())
        scope=self.scope(d)
        if not d.accept_input() or not find.text():
            return
        hits=[]
        for i in scope():
            for s in spans(self.doc[i]):
                if find.text() in s['text'] and not editor.scanned(s):
                    hits.append((i,s,s['text'].replace(find.text(),replacement.text())))
        if not hits:
            raise ValueError("No matching editable spans. Check capitalization or try a shorter phrase.")
        selected=choices(self,"Review replacements",[f"Page {i+1}    {s['text']}  →  {new}" for i,s,new in hits])
        if not selected:
            return
        def apply(doc):
            for j in reversed(selected):
                i,s,new=hits[j]
                editor.prepare(doc,i,s,new,self.files)
        self.modify(apply)

    def arm(self,name):
        self.end_inline()
        self.select.setChecked(True)
        self.mode()
        self.action_mode=name
        self.viewer.canvas.gesture=name
        self.hint.setText(name+"   /   "+("Click the page to place the item." if name in ("Comment","Stamp") else
            "Click the image to edit." if name=="Edit image" else "Drag across the page. Esc cancels."))

    def gesture_done(self,points):
        action=self.action_mode
        self.mode()
        if not action or not points:
            return
        i=self.index
        page=self.doc[i]
        path=[pdf.Point(x/self.viewer.scale,y/self.viewer.scale)*page.derotation_matrix for x,y in points]
        a,b=path[0],path[-1]
        rect=pdf.Rect(a,b).normalize() & (page.rect*page.derotation_matrix)
        if action=="Comment":
            text,ok=QInputDialog.getMultiLineText(self,"Comment","Note")
            if ok and text:
                self.modify(lambda d:d[i].add_text_annot(a,text))
        elif action=="Stamp":
            label,ok=QInputDialog.getItem(self,"Stamp","Select or type a stamp",["Approved","Received","Paid","Draft","Confidential"],0,True)
            if ok and label.strip():
                def stamp(d):
                    p=d[i]
                    w=pdf.Font("hebo").text_length(label,fontsize=16)+18
                    box=pdf.Rect(a.x,a.y,a.x+w,a.y+33)
                    if not (p.rect*p.derotation_matrix).contains(box):
                        raise ValueError("Place the stamp farther from the edge.")
                    color=(.72,.16,.06)
                    p.draw_rect(box,color=color,width=2)
                    p.insert_text((a.x+9,a.y+22),label,fontname="hebo",fontsize=16,color=color)
                self.modify(stamp)
        elif action=="Draw":
            if len(path)>2:
                def ink(d):
                    p=d[i]
                    annot=p.add_ink_annot([[tuple(pt) for pt in path]])
                    annot.set_colors(stroke=(.03,.22,.74))
                    annot.set_border(width=2)
                    annot.update()
                self.modify(ink)
        elif action=="Edit image":
            images=[pdf.Rect(item["bbox"]) for item in page.get_image_info() if a in pdf.Rect(item["bbox"])]
            if not images:
                raise ValueError("Click inside a raster image.")
            old=min(images,key=lambda x:x.get_area())
            if (old & (page.rect*page.derotation_matrix)).get_area()>=page.rect.get_area()*.92:
                raise ValueError("Full-page scan protected. Select an added picture instead.")
            form=Form(self,"Image properties")
            op=form.choice("Action",["Resize","Replace","Remove"])
            width=form.number("Width (pt)",round(old.width),1,20000)
            height=form.number("Height (pt)",round(old.height),1,20000)
            if not form.accept_input():
                return
            source=None
            if op.currentIndex()==0:
                matches=[item for item in page.get_image_info(xrefs=True) if pdf.Rect(item["bbox"])==old and item["xref"]]
                if matches:
                    source=self.doc.extract_image(matches[0]["xref"])["image"]
                else:
                    raise ValueError("Inline image cannot be extracted. Use Replace.")
            if op.currentIndex()==1:
                source=self.pick_image()
                if not source:
                    return
            target=pdf.Rect(old.x0,old.y0,old.x0+width.value(),old.y0+height.value())
            self.modify(lambda d:office.image_change(d[i],target,source,old,resize=op.currentIndex()==0))
        elif rect.width<2 or rect.height<2:
            raise ValueError("Drag a rectangle over the desired area.")
        elif action=="Add image":
            source=self.pick_image()
            if source:
                self.modify(lambda d:office.image_change(d[i],rect,source))
        elif action=="Redact":
            if not self.allow_plain_export():
                return
            if QMessageBox.question(self,"Permanent redaction","Black out this area in a new flattened image-only PDF? All pages lose selectable text, links, forms and signatures. Inspect the result before sharing.")==QMessageBox.Yes:
                target=self.destination_copy("redacted")
                if target:
                    office.scrub(self.doc,[(i,rect)],target)
                    self.open_pdf(target)
        else:
            def markup(doc):
                p=doc[i]
                annotate=p.add_highlight_annot if action=="Highlight" else p.add_underline_annot
                boxes=[pdf.Rect(w[:4]) for w in p.get_text("words") if rect.intersects(w[:4])]
                annotate(boxes or [rect])
            self.modify(markup)

    def pick_image(self):
        path=QFileDialog.getOpenFileName(self,"Choose image","","Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)")[0]
        return Path(path).read_bytes() if path else None

    def form_fill(self):
        fields=[(p.number,w.xref,w.field_name,w.field_value,w.field_type) for p in self.doc for w in p.widgets()
                if not w.field_flags & 1 and w.field_type not in (pdf.PDF_WIDGET_TYPE_SIGNATURE,pdf.PDF_WIDGET_TYPE_BUTTON)]
        if not fields:
            raise ValueError("No interactive fields. Use Add Text to fill flat forms.")
        labels=[f"{j+1}.  Page {i+1}   {name}" for j,(i,x,name,_,_) in enumerate(fields)]
        label,ok=QInputDialog.getItem(self,"Fill form","Choose a field",labels,0,False)
        if not ok:
            return
        i,x,name,current,kind=fields[labels.index(label)]
        p=self.doc[i]
        widget=p.load_widget(x)
        if kind in (pdf.PDF_WIDGET_TYPE_CHECKBOX,pdf.PDF_WIDGET_TYPE_RADIOBUTTON):
            value,ok=QInputDialog.getItem(self,name,"State",["Off",str(widget.on_state() or "Yes")],0,False)
        elif widget.choice_values:
            value,ok=QInputDialog.getItem(self,name,"Value",list(widget.choice_values),0,False)
        else:
            value,ok=QInputDialog.getMultiLineText(self,"Fill form",name,str(current or ''))
        if ok:
            def fill(doc):
                page=doc[i]
                field=page.load_widget(x)
                field.field_value=value
                field.update()
            self.modify(fill)
            self.viewer.side.setCurrentRow(i)

    def report(self,title,text):
        d=Form(self,title)
        area=QPlainTextEdit()
        area.setPlainText(text)
        area.setReadOnly(True)
        area.setMinimumSize(620,380)
        d.form.addRow(area)
        d.accept_input()

    def compare_files(self):
        path=QFileDialog.getOpenFileName(self,"Compare with","","PDF (*.pdf)")[0]
        if path:
            with pdf.open(path) as other:
                self.report("Document comparison",office.compare(self.doc,other))

    def convert(self,excel):
        if not self.allow_plain_export():
            return
        ext=".xlsx" if excel else ".docx"
        path=QFileDialog.getSaveFileName(self,"Export editable content",str(self.path.with_suffix(ext)),f"Office (*{ext})")[0]
        if path:
            if not path.lower().endswith(ext):
                raise ValueError("Include the file extension "+ext)
            office.export_office(self.doc,path,excel)
            self.statusBar().showMessage("Exported "+path)

    def compress_file(self):
        if not self.allow_plain_export():
            return
        mode,ok=QInputDialog.getItem(self,"Compress","Image settings",["Lossless","150 dpi · JPEG 80","150 dpi · JPEG 55"],0,False)
        if not ok:
            return
        dest=self.destination_copy("compressed")
        if dest:
            with pdf.open(stream=self.doc.tobytes(),filetype="pdf") as tmp:
                office.compress(tmp,dest,0 if mode=="Lossless" else int(mode[-2:]))
            self.statusBar().showMessage(f"Output size {Path(dest).stat().st_size/1024:.0f} KB")

    def encrypt(self):
        d=Form(self,"Create protected copy")
        pw=d.field("Password",QLineEdit())
        repeat=d.field("Repeat",QLineEdit())
        for field in (pw,repeat):
            field.setEchoMode(QLineEdit.Password)
        if d.accept_input():
            if not pw.text() or pw.text()!=repeat.text():
                raise ValueError("Enter matching passwords.")
            dest=self.destination_copy("protected")
            if dest:
                office.protected(self.doc,dest,pw.text())
                self.statusBar().showMessage("Protected copy saved.")

    def signatures(self,verify):
        if self.dirty or self.password:
            raise ValueError("Use a saved, unencrypted document for this operation.")
        from workspace import digest
        if digest(self.path)!=self.original_hash:
            raise ValueError("File changed on disk. Reopen it first.")
        if verify:
            self.report("Offline signature validation",office.verify_file(self.path))
            return
        cert=QFileDialog.getOpenFileName(self,"Signing certificate","","PKCS #12 (*.p12 *.pfx)")[0]
        if not cert:
            return
        pw,ok=QInputDialog.getText(self,"Sign a copy","Certificate password",QLineEdit.Password)
        if ok:
            target=self.destination_copy("signed")
            if target:
                office.sign_file(self.path,target,cert,pw)
                self.statusBar().showMessage("Digitally signed copy saved.")

    def end_inline(self):
        if self.inline is not None:
            self.inline.hide()
            self.inline.deleteLater()
            self.inline=None

    def begin_inline(self,rect,span):
        self.end_inline()
        self.inline_span=span
        self.inline_index=self.index
        self.inline=QWidget(self.viewer.canvas)
        self.inline.setObjectName("inline")
        layout=QHBoxLayout(self.inline)
        layout.setContentsMargins(3,3,3,3)
        self.entry=QLineEdit(span["text"])
        layout.addWidget(self.entry,1)
        for label,fn in (("Apply",self.apply_inline),("Style",self.style_inline),("×",self.end_inline)):
            button=QPushButton(label)
            button.clicked.connect(lambda checked=False,f=fn:self.guard(f))
            layout.addWidget(button)
        width=min(self.viewer.canvas.width(),max(460,int(rect.width()+215)))
        self.inline.resize(width,48)
        self.inline.move(max(0,min(int(rect.left()),self.viewer.canvas.width()-width)),
                         max(0,min(int(rect.top()-12),self.viewer.canvas.height()-48)))
        self.inline.show()
        self.entry.returnPressed.connect(lambda:self.guard(self.apply_inline))
        self.entry.setFocus()
        self.entry.selectAll()

    def apply_inline(self):
        span=self.inline_span
        value=self.entry.text()
        if value!=span["text"]:
            with pdf.open(stream=self.doc.tobytes(),filetype="pdf") as trial:
                message=editor.prepare(trial,self.inline_index,span,value,self.files)
                if message.startswith("Substitute") and QMessageBox.question(self,"Font change",message+"\nApply this substitution?")!=QMessageBox.Yes:
                    return
                data=trial.tobytes(garbage=1)
            self.end_inline()
            self.commit_doc(pdf.open(stream=data,filetype="pdf"))
        self.end_inline()

    def style_inline(self):
        dialog=editor.EditDialog(self,self.inline_index,self.inline_span)
        dialog.edit.setText(self.entry.text())
        if dialog.exec() and dialog.result_data:
            self.end_inline()
            self.commit_doc(pdf.open(stream=dialog.result_data,filetype="pdf"))

