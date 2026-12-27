# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import os,tempfile,hashlib
os.environ['QT_QPA_PLATFORM']='offscreen'
from main import Studio,QApplication,Qt,QFileDialog,QMessageBox
from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint,QTimer
from PySide6.QtWidgets import QToolButton,QSpinBox,QComboBox
from unittest.mock import patch
import pymupdf as pdf
import unittest,sys
def checksum(p):return hashlib.sha256(p.read_bytes()).digest()
def image_state(p):
 return [(tuple(round(a,1) for a in x['bbox']),x['digest']) for x in p.get_image_info(hashes=True)]
def state(doc):
 with pdf.open(stream=doc.tobytes()) as fresh:return inspect_doc(fresh)
def inspect_doc(doc):
 return [(image_state(p),p.get_text(),hashlib.sha256(p.get_pixmap().samples).digest()) for p in doc]
def run(src,label,pt,png,jpg):
 app=QApplication.instance()
 with tempfile.TemporaryDirectory() as folder:
  file=Path(folder)/"trial.pdf"
  file.write_bytes(src.read_bytes())
  w=Studio()
  w.recovery_dir=Path(folder)/'recovery'
  w.show()
  app.processEvents()
  w.open_pdf(file)
  w.ribbon.setCurrentIndex(4)
  app.processEvents()
  def action(verb,point=None,source=png):
   before=state(w.doc)
   name='Add Image' if verb=='Add' else 'Edit Image'
   btn=next(b for b in w.findChildren(QToolButton) if b.text()==name)
   QTest.mouseClick(btn,Qt.LeftButton)
   assert w.action_mode
   def configure():
    d=app.activeModalWidget()
    if verb=="Cancel":
     d.reject()
     return
    d.findChild(QComboBox).setCurrentText(verb)
    for box,num in zip(d.findChildren(QSpinBox),[123,68]):box.setValue(num)
    d.accept()
   if verb!='Add': QTimer.singleShot(5,configure)
   v=w.viewer
   conv=lambda pair:QPoint(*(round(x*v.scale) for x in pair))
   with patch.object(QFileDialog,'getOpenFileName',return_value=(str(source) if source else '',"")),patch.object(QMessageBox,'warning') as warning:
    QTest.mousePress(v.canvas,Qt.LeftButton,pos=conv(point or (330,160)))
    QTest.mouseMove(v.canvas,conv(point or (490,250)))
    QTest.mouseRelease(v.canvas,Qt.LeftButton,pos=conv(point or (490,250)))
    app.processEvents()
    after=state(w.doc)
    if warning.called:
     raise AssertionError(str(warning.call_args.args[-1]))
   if verb=='Cancel' or not source:
    assert before==after
    print(label,verb,'cancel OK')
    return
   assert before[1:]==after[1:] and before[0][1]==after[0][1]
   assert after[0][2]!=before[0][2]
   assert len(after[0][0])==len(before[0][0])+{'Add':1,'Remove':-1}.get(verb,0)
   if verb in ['Replace','Resize']:
    assert any(abs(r[2]-r[0]-123)<.2 and abs(r[3]-r[1]-68)<.2 for r,_ in after[0][0])
   w.history(True)
   assert state(w.doc)==before
   w.history(False)
   assert state(w.doc)==after
   assert w.save_now()
   with pdf.open(file) as d:
    check=state(d)
    if check!=after:print('reopen differences',[[a==b for a,b in zip(r,s)] for r,s in zip(after,check)])
    assert all(r[:2]==s[:2] for r,s in zip(after,check))
   print(label,verb,source.suffix,'OK + undo/redo/save/reopen',flush=True)
  baseline=state(w.doc)
  action("Add",source=None)
  action("Add")
  action("Cancel",(350,180))
  for op in ['Resize','Replace','Remove']:action(op,(350,180),jpg)
  assert state(w.doc)==baseline, 'Added picture removal did not restore page'
  if pt:
   for op in ['Resize','Replace','Remove']:action(op,pt,jpg)
  if label=='scan':
   assert state(w.doc)[0][0]==baseline[0][0][:1]
  w.close()

@unittest.skipUnless(os.environ.get("SMARTPDF_TEST_FIXTURES"),"External image fixtures not provided")
class PictureChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.folder=Path(os.environ["SMARTPDF_TEST_FIXTURES"])

    def check_operations(self,kind,point):
        files=[self.folder/(kind+".pdf"),self.folder/"first.png",self.folder/"second.jpg"]
        before=list(map(checksum,files))
        run(files[0],kind,point,*files[1:])
        self.assertEqual(before,list(map(checksum,files)))

    def test_scanned_operations(self):
        self.check_operations("scan",(85,65))

    def test_native_operations(self):
        self.check_operations("native",(50,45))

