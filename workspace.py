# SPDX-License-Identifier: AGPL-3.0-only
"""Open document state, crash recovery and atomic saves."""
import hashlib
from pathlib import Path
import uuid
from PySide6.QtWidgets import QTabBar,QMessageBox,QInputDialog,QLineEdit,QFileDialog
from PySide6.QtCore import QTimer,QStandardPaths
import pdfcore as core
from pdfcore import pdf
import office


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).digest()


class Workspace:
    def setup_tabs(self,layout):
        self.tabs=QTabBar()
        self.tabs.setTabsClosable(True)
        self.tabs.setExpanding(False)
        self.tabs.setDocumentMode(True)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.currentChanged.connect(self.switch)
        self.tabs.tabCloseRequested.connect(lambda i:self.guard(lambda:self.close_tab(i)))
        self.states=[]
        self.active=-1
        self.password=''
        self.recovery=None
        self.inline=None
        self.action_mode=None
        self.recovery_dir=Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))/'Recovery'/'3.0.2'
        self.autosave=QTimer(self)
        self.autosave.timeout.connect(self.checkpoint)
        self.autosave.start(20000)
        layout.addWidget(self.tabs)

    state_fields=('path','password','original_hash','undo_stack','redo_stack','dirty',
                  'saved_state','state_id','counter','recovery','last_backup','has_signature')

    def park(self):
        if self.active<0:
            return
        v=self.viewer
        state={k:getattr(self,k) for k in self.state_fields}
        state.update(doc=v.doc,index=v.side.currentRow(),scale=v.scale,
                     scroll=v.area.verticalScrollBar().value())
        self.states[self.active]=state
        v.timer.stop()
        v.doc=None

    def switch(self,i):
        if i<0 or i==self.active:
            return
        self.end_inline()
        self.park()
        self.active=i
        state=self.states[i]
        for k in self.state_fields:
            setattr(self,k,state[k])
        v=self.viewer
        v.load(state['doc'],True)
        if state.get('scale'):
            v.scale=state['scale']
            v.show_page(0)
        v.side.setCurrentRow(state.get('index',0))
        v.area.verticalScrollBar().setValue(state.get('scroll',0))
        for b in self.controls:
            b.setEnabled(True)
        self.scan.setEnabled(self.worker is None)
        self.edit.setChecked(True)
        self.mode()
        self.refresh_history()

    def open_pdf(self,path=None,recover=False):
        path=path or QFileDialog.getOpenFileName(self,"Open PDF","","PDF (*.pdf)")[0]
        if not path:
            return
        path=Path(path).resolve()
        for i in range(len(self.states)):
            if path==self.source_path(i):
                self.tabs.setCurrentIndex(i)
                return
        data=path.read_bytes()
        doc=pdf.open(stream=data,filetype="pdf")
        password=''
        if doc.needs_pass:
            password,ok=QInputDialog.getText(self,"Protected PDF","Password",QLineEdit.Password)
            if not ok:
                doc.close()
                return
            if not doc.authenticate(password):
                raise ValueError("Incorrect password.")
            if not (doc.permissions & pdf.PDF_PERM_MODIFY):
                raise ValueError("Open a copy with editing permission.")
        if not len(doc):
            raise ValueError("This PDF has no pages.")
        if password:
            unlocked=pdf.open(stream=doc.tobytes(encryption=pdf.PDF_ENCRYPT_NONE),filetype="pdf")
            doc.close()
            doc=unlocked
        self.states.append(dict(path=path,password=password,doc=doc,original_hash=digest(path),
                                undo_stack=[],redo_stack=[],dirty=recover,saved_state=-1 if recover else 0,
                                state_id=0,counter=0,last_backup=None,has_signature=doc.get_sigflags()>0,
                                recovery=path if recover else self.recovery_dir/(path.stem[:60]+'-'+uuid.uuid4().hex[:10]+'.pdf')))
        self.tabs.blockSignals(True)
        i=self.tabs.addTab(path.name)
        self.tabs.setCurrentIndex(i)
        self.tabs.blockSignals(False)
        self.switch(i)

    def source_path(self,i):
        return self.path if i==self.active else self.states[i]['path']

    def close_tab(self,i):
        if self.active!=i:
            self.tabs.setCurrentIndex(i)
        if not self.ask_close():
            return
        self.end_inline()
        self.cleanup_backup()
        self.viewer.timer.stop()
        self.viewer.doc.close()
        self.viewer.doc=None
        self.active=-1
        self.states.pop(i)
        self.tabs.blockSignals(True)
        self.tabs.removeTab(i)
        self.tabs.blockSignals(False)
        if self.states:
            self.switch(self.tabs.currentIndex())
        else:
            self.path=None
            self.dirty=False
            self.viewer.side.clear()
            self.viewer.canvas.targets=[]
            self.viewer.canvas.match=self.viewer.canvas.hot=None
            self.viewer.canvas.setText("Open a PDF or drop one here")
            self.viewer.canvas.adjustSize()
            for b in self.controls+[self.undo_button,self.redo_button]:
                b.setEnabled(False)
            self.hint.setText("Open a PDF to begin.")
            self.title()

    def ask_close(self):
        if not self.dirty:
            return True
        choice=QMessageBox.question(self,"Unsaved changes",f"Save changes to {self.path.name}?",
                                     QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Save)
        return choice==QMessageBox.Discard or (choice==QMessageBox.Save and bool(self.save_now()))

    def closeEvent(self,event):
        event.ignore()
        if self.worker:
            QMessageBox.information(self,"OCR","Wait for OCR to finish before closing.")
            return
        try:
            for i in range(len(self.states)):
                self.tabs.setCurrentIndex(i)
                if not self.ask_close():
                    return
            for i in range(len(self.states)):
                self.tabs.setCurrentIndex(i)
                self.cleanup_backup()
            event.accept()
        except Exception as exc:
            QMessageBox.warning(self,"Save failed",str(exc))

    def save_now(self):
        if self.inline is not None:
            self.apply_inline()
            if self.inline is not None:
                return False
        if self.worker and Path(self.worker.target).resolve()==self.path:
            raise ValueError("OCR is writing this path.")
        if self.path==self.recovery or not self.path.exists():
            return self.export()
        if self.has_signature or digest(self.path)!=self.original_hash:
            QMessageBox.information(self,"Save a copy","This PDF is signed or changed on disk. Choose a new filename.")
            return self.export()
        if self.dirty:
            self.write_file(self.path)
        self.statusBar().showMessage("Saved "+str(self.path))
        return True

    def export(self):
        if self.inline is not None:
            self.apply_inline()
            if self.inline is not None:
                return False
        target=self.target(self.path.with_stem(self.path.stem+'_edited') if self.path!=self.recovery else Path.home()/'Documents'/'Recovered.pdf')
        if not target:
            return False
        target=Path(target).resolve()
        if target in (self.source_path(i) for i in range(len(self.states))):
            raise ValueError("Choose a new name for Save As. Use Save to update the current file.")
        self.write_file(target)
        return True

    def write_file(self,target):
        if self.password:
            office.protected(self.viewer.doc,target,self.password)
        else:
            core.save(self.viewer.doc,target)
        self.original_hash=digest(target)
        self.path=target
        self.saved_state=self.state_id
        self.cleanup_backup()
        self.refresh_history()
        self.statusBar().showMessage("Saved "+str(target))

    def cleanup_backup(self):
        if self.recovery:
            self.recovery.unlink(missing_ok=True)
            self.last_backup=None

    def checkpoint(self):
        for i,state in enumerate(self.states):
            active=i==self.active
            def get(k):
                return getattr(self,k) if active else state[k]
            if not get("dirty") or get("state_id")==get("last_backup"):
                continue
            try:
                self.recovery_dir.mkdir(parents=True,exist_ok=True)
                doc=self.viewer.doc if active else state["doc"]
                if get('password'):
                    office.protected(doc,get('recovery'),get('password'))
                else:
                    core.save(doc,get('recovery'))
                if active:
                    self.last_backup=self.state_id
                else:
                    state['last_backup']=state['state_id']
            except Exception as exc:
                self.statusBar().showMessage("Recovery copy failed  "+str(exc))

    def recover_files(self):
        files=list(self.recovery_dir.glob('*.pdf'))
        if files and QMessageBox.question(self,"Recovery",f"Open {len(files)} recovery copies from interrupted sessions?")==QMessageBox.Yes:
            for path in files:
                self.guard(lambda:self.open_pdf(path,True))

