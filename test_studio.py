# SPDX-License-Identifier: AGPL-3.0-only
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import main
import ocr
import pdfcore as core
from pdfcore import pdf


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = main.QApplication.instance() or main.QApplication([])

    def test_edit(self):
        for face in ("hebo","embedded"):
            with pdf.open() as doc:
                page = doc.new_page()
                page.draw_rect(page.rect,fill=(.2,.5,.6))
                if face == "embedded":
                    page.insert_font(fontname=face,fontfile=r"C:\Windows\Fonts\arialbi.ttf")
                page.insert_text((50,90),"123.45",fontname=face,fontsize=14,color=(1,0,0))
                page.insert_text((140,90),"Nearby")
                original = next(core.spans(page))
                font, fallback = core.resolve(page,original,"678.99",[])
                self.assertFalse(fallback)
                core.replace(page,original,"678.99",font)
                with pdf.open(stream=doc.tobytes()) as saved:
                    texts = {s["text"]:s for s in core.spans(saved[0])}
                    self.assertEqual(set(texts),{"678.99","Nearby"})
                    for k in ("origin","size","color"):
                        self.assertEqual(original[k],texts["678.99"][k])
                    self.assertEqual(original["flags"] & 18,texts["678.99"]["flags"] & 18)
                    self.assertEqual(saved[0].get_pixmap().pixel(52,92),saved[0].get_pixmap().pixel(30,30))

    def test_subset_and_multiline(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_font(fontname="Invoice",fontfile=r"C:\Windows\Fonts\arial.ttf")
            page.insert_text((25,60),"1234",fontname="Invoice")
            doc.subset_fonts()
            with pdf.open(stream=doc.tobytes(garbage=4)) as saved:
                page = saved[0]
                source = next(core.spans(page))
                font, fallback = core.resolve(page,source,"4321",
                    main.dialogs.candidates(source,main.dialogs.fonts()))
                self.assertIn("Arial",font.name)
                core.replace(page,source,"4321",font)
                core.draw(page,(100,200),"First\nSecond",pdf.Font("helv"),12,(0,0,0))
                self.assertIn("4321",page.get_text())
                self.assertIn("Second",page.get_text())

    def test_operations(self):
        with TemporaryDirectory() as folder, pdf.open() as doc:
            for i in range(3):
                doc.new_page().set_rotation(i*90)
            core.stamp(doc,"2-3",["","","","","{page} of {total}",""],11,(0,0,0),24,7)
            core.stamp(doc,"",["Test {date}","","","","",""],12,(0,0,1),18)
            dest = core.split(doc,core.groups("2-3,1",3),folder,"sample")
            with core.combine(sorted(dest.glob("*.pdf"))) as merged:
                path = Path(folder)/"merged.pdf"
                core.save(merged,path)
                with pdf.open(path) as check:
                    self.assertEqual(len(check),3)
                    for i in range(3):
                        self.assertIn("Test",check[i].get_text())
                    self.assertIn("7 of 3",check[0].get_text())
                    self.assertIn("8 of 3",check[1].get_text())
                    self.assertNotIn("of",check[2].get_text())
            with self.assertRaises(ValueError):
                core.groups("0-2",3)

    def test_viewer(self):
        window = main.Studio()
        window.show()
        doc = pdf.open()
        doc.new_page()
        window.viewer.load(doc,True)
        window.viewer.thumbnail()
        window.viewer.zoom(1.2)
        self.assertFalse(window.viewer.canvas.pixmap().isNull())
        self.assertFalse(window.viewer.side.item(0).icon().isNull())
        window.close()

    def test_headers_and_numbers(self):
        with pdf.open() as doc:
            for rotation in (0,90,180,270):
                doc.new_page().set_rotation(rotation)
            core.stamp(doc,"",["A","B","C","D","E","F"],12,(1,0,0),24)
            for page in doc:
                self.assertEqual(set(page.get_text().split()),set("ABCDEF"))
            core.stamp(doc,"1,3-4",["Page {page}","","","","",""],10,(0,0,1),60,10)
            for i,expected in enumerate(("Page 10",None,"Page 11","Page 12")):
                text=doc[i].get_text()
                if expected:
                    self.assertIn(expected,text)
                else:
                    self.assertNotIn("Page",text)

    def test_split_each_and_merge_order(self):
        with TemporaryDirectory() as tmp, pdf.open() as doc:
            for i in range(3):
                doc.new_page().insert_text((40,60),f"Item {i}")
            dest=core.split(doc,[[0],[1],[2]],tmp,"each")
            with core.combine(sorted(dest.glob("*.pdf"),reverse=True)) as merged:
                self.assertEqual([p.get_text().strip() for p in merged],["Item 2","Item 1","Item 0"])

    def test_preserve_numeric(self):
        with pdf.open() as doc:
            page = doc.new_page()
            for y in (90,120):
                page.insert_text((55,y),"30/11/2026",fontname="hebo",fontsize=12)
            before = list(core.spans(page))
            self.assertTrue(core.exact_digits(page,before[1],"29/11/2026"))
            self.assertEqual(list(core.spans(page)),[before[0],dict(before[1],text="29/11/2026")])

    def test_edit_workflow(self):
        from PySide6.QtCore import QTimer
        with TemporaryDirectory() as folder:
            path = Path(folder)/"input.pdf"
            with pdf.open() as doc:
                doc.new_page().insert_text((70,90),"Existing heading",fontsize=17)
                doc.save(path)
            window=main.Studio()
            window.open_pdf(path)
            self.assertTrue(window.edit.isChecked())
            def apply_change():
                dialog=self.app.activeModalWidget()
                dialog.edit.setText("Revised heading")
                dialog.commit()
                if not dialog.result_data:
                    dialog.reject()
            QTimer.singleShot(50,apply_change)
            window.click(90*window.viewer.scale,86*window.viewer.scale)
            self.assertIn("Revised heading",window.viewer.doc[0].get_text())
            window.history(True)
            self.assertIn("Existing heading",window.viewer.doc[0].get_text())
            window.history(False)
            window.search.setText("Revised")
            window.find_next()
            self.assertEqual(len(window.hits),1)
            output=Path(folder)/"export.pdf"
            core.save(window.viewer.doc,output)
            with pdf.open(output) as saved:
                self.assertNotIn("Existing",saved[0].get_text())
                self.assertIn("Revised",saved[0].get_text())
            window.dirty=False
            window.close()

    def test_ocr(self):
        try:
            ocr.engine()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        with TemporaryDirectory() as folder, pdf.open() as doc:
            page = doc.new_page()
            page.insert_text((45,120),"Invoice number 12345",fontsize=32)
            pix = page.get_pixmap(matrix=pdf.Matrix(2,2))
            doc.new_page().insert_image(pdf.Rect(0,0,595,842),pixmap=pix)
            rotated = doc.new_page(width=842,height=595)
            rotated.insert_image(rotated.rect,pixmap=pix,rotate=90)
            rotated.set_rotation(90)
            doc.delete_page(0)
            src, dest = Path(folder)/"in.pdf",Path(folder)/"out.pdf"
            doc.save(src)
            job = main.Recognition(src.read_bytes(),dest)
            progress = []
            job.progress.connect(progress.append,main.Qt.DirectConnection)
            job.start()
            job.wait()
            self.assertFalse(job.error,job.error)
            self.assertEqual(progress,[1,2])
            with pdf.open(dest) as result:
                for i in range(2):
                    matches = result[i].search_for("12345")
                    self.assertTrue(matches)
                    rect = matches[0]*result[i].rotation_matrix
                    self.assertLess(abs(rect.y1-120),12)
                    self.assertEqual(result[i].get_pixmap().samples,doc[i].get_pixmap().samples)



if __name__ == "__main__":
    unittest.main()
