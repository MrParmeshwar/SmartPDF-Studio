# SPDX-License-Identifier: AGPL-3.0-only
import os
os.environ["QT_QPA_PLATFORM"]="offscreen"
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import main,office,pdfcore as c
from pdfcore import pdf

class OfficeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=main.QApplication.instance() or main.QApplication([])

    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
        self.source=self.folder/"a.pdf"
        self.doc=pdf.open()
        self.addCleanup(self.doc.close)
        for n in range(3):
            self.doc.new_page().insert_text((80,140),"Trial "+str(n))
        self.doc.save(self.source)

    def test_removal(self):
        c.stamp(self.doc,"",["Heading","","","","Bottom",""],10,(0,0,0),15)
        c.stamp(self.doc,"",["","","","","","Page {page}"],10,(0,0,0),35,1)
        office.watermark(self.doc,[0,1,2],"TEST",32,(1,0,0),.25)
        first=list(c.spans(self.doc[0]))[0]
        c.replace(self.doc[0],first,"Trial 5",pdf.Font("helv"))
        f=self.folder/"tag.pdf"
        c.save(self.doc,f)
        with pdf.open(f) as d:
            office.remove_marks(d,[0],"Header")
            office.remove_marks(d,[1,2],"Footer")
            office.remove_marks(d,[0,1,2],"Number")
            office.remove_marks(d,[1],"Watermark")
            with pdf.open(stream=d.tobytes()) as read:
                for i,page in enumerate(read):
                    text=page.get_text()
                    self.assertEqual("Heading" in text,i!=0)
                    self.assertEqual("Bottom" in text,i==0)
                    self.assertNotIn("Page",text)
                    self.assertEqual("TEST" in text,i!=1)
                    self.assertIn("Trial",text)

    def test_documents(self):
        w=main.Studio()
        w.recovery_dir=self.folder/"recovery"
        w.open_pdf(self.source)
        w.quick.setChecked(True)
        w.mode()
        scale=w.viewer.scale
        w.click(85*scale,136*scale)
        w.entry.setText("Changed")
        w.apply_inline()
        w.checkpoint()
        self.assertTrue(w.recovery.exists())
        w.open_pdf(w.recovery)
        self.assertEqual(w.tabs.count(),2)
        w.tabs.setCurrentIndex(0)
        self.assertIn("Changed",w.doc[0].get_text())
        self.assertTrue(w.save_now())
        with pdf.open(self.source) as d:
            self.assertIn("Changed",d[0].get_text())
        w.close()

    def test_manage(self):
        for op in ["Rotate left","Rotate right","Duplicate","Delete"]:
            office.move_pages(self.doc,[1],op)
        self.assertEqual(len(self.doc),3)
        office.move_pages(self.doc,[2,1,0],"Reorder")
        self.assertIn("Trial 2",self.doc[0].get_text())
        office.move_pages(self.doc,[0],"Insert blank",4)
        office.move_pages(self.doc,[0],"Insert PDF",1,self.source)
        self.assertEqual(len(self.doc),7)

    def test_exports(self):
        from docx import Document
        from openpyxl import load_workbook
        docx=self.folder/"a.docx"
        xlsx=self.folder/"a.xlsx"
        office.export_office(self.doc,docx)
        office.export_office(self.doc,xlsx,True)
        self.assertIn('Trial',Document(docx).paragraphs[0].text)
        self.assertEqual(len(load_workbook(xlsx).sheetnames),3)
        for q in [0,65]:
            office.compress(self.doc,self.folder/"small.pdf",q)
        office.protected(self.doc,self.folder/"locked.pdf","demo-password")
        with pdf.open(self.folder/"locked.pdf") as d:
            self.assertTrue(d.needs_pass)
            self.assertFalse(d.authenticate("wrong"))
            self.assertTrue(d.authenticate("demo-password"))
        office.scrub(self.doc,[(0,pdf.Rect(50,100,200,180))],self.folder/"flat.pdf")
        with pdf.open(self.folder/"flat.pdf") as d:
            self.assertEqual(d[0].get_text(),"")
            self.assertEqual(d[0].get_pixmap().pixel(80,140),(0,0,0))
            self.assertIn("Page 1",office.compare(self.doc,d))

    def test_graphics(self):
        p=self.doc[0]
        rect=pdf.Rect(80,200,180,250)
        data=p.get_pixmap().tobytes()
        office.image_change(p,rect,data)
        new=pdf.Rect(80,200,200,260)
        office.image_change(p,new,data,rect)
        office.image_change(p,new,None,new)
        self.assertFalse(p.get_image_info())
        p.add_highlight_annot([pdf.Rect(80,120,120,145)])
        p.add_underline_annot([pdf.Rect(80,120,120,145)])
        p.add_text_annot((170,175),"Note")
        p.add_ink_annot([[(50,30),(105,80)]])
        field=pdf.Widget()
        field.field_name="Name"
        field.field_type=pdf.PDF_WIDGET_TYPE_TEXT
        field.rect=pdf.Rect(60,300,250,335)
        p.add_widget(field)
        with pdf.open(stream=self.doc.tobytes()) as doc:
            page=doc[0]
            self.assertEqual(len(list(page.annots())),4)
            widget=next(page.widgets())
            widget.field_value="Test"
            widget.update()
            self.assertEqual(next(page.widgets()).field_value,"Test")

    def test_layered_pictures(self):
        p=self.doc[0]
        background=p.get_pixmap().tobytes()
        p.insert_image(p.rect,stream=background)
        image=p.get_pixmap(clip=pdf.Rect(10,10,75,55)).tobytes()
        first=pdf.Rect(10,10,75,55)
        second=pdf.Rect(100,100,165,145)
        office.image_change(p,first,image)
        office.image_change(p,second,image)
        office.image_change(p,first,None,first)
        self.assertEqual([pdf.Rect(i["bbox"]) for i in self.doc[0].get_image_info()],[p.rect,second])
        with self.assertRaises(ValueError):
            office.image_change(p,p.rect,None,p.rect)

    def test_certificate(self):
        import datetime,logging
        from cryptography import x509
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives import hashes,serialization
        from cryptography.hazmat.primitives.serialization import pkcs12
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,"SmartPDF temporary test")])
        now=datetime.datetime.now(datetime.timezone.utc)
        cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
              .serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(days=1))
              .not_valid_after(now+datetime.timedelta(days=1)).sign(key,hashes.SHA256()))
        file=self.folder/"temp.p12"
        file.write_bytes(pkcs12.serialize_key_and_certificates(b"QA",key,cert,None,serialization.BestAvailableEncryption(b"trial")))
        target=self.folder/"signed.pdf"
        office.sign_file(self.source,target,file,"trial")
        logging.disable(logging.CRITICAL)
        try:
            result=office.verify_file(target)
        finally:
            logging.disable(logging.NOTSET)
        self.assertIn("Integrity True",result)
        self.assertIn("Trusted chain False",result)

