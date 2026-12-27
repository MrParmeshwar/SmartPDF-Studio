# SPDX-License-Identifier: AGPL-3.0-only
"""Offline transformations used by SmartPDF Studio."""
import difflib
import io
import os
from pathlib import Path
import re
import tempfile
from contextlib import contextmanager
from pdfcore import pdf, spans, draw, groups, save


@contextmanager
def destination(path):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=path.suffix)
    os.close(fd)
    try:
        yield Path(tmp)
        if not Path(tmp).stat().st_size:
            raise ValueError("Output was empty.")
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def selected(spec,count):
    return list(dict.fromkeys(i for r in groups(spec,count) for i in r))


def label_stream(page,kind):
    ref=page.get_contents()[-1]
    stream=page.parent.xref_stream(ref)
    page.parent.update_stream(ref,b"/SmartPDF"+kind.encode()+b" BMC\n"+stream+b"\nEMC\n")
    page.parent.xref_set_key(ref,"StudioRole","/"+kind)


def marked(page,kind):
    return [x for x in page.get_contents()
            if page.parent.xref_get_key(x,"StudioRole")[1]=="/"+kind]


def remove_marks(doc,indices,kind):
    removed=0
    for i in indices:
        page=doc[i]
        refs=marked(page,kind)
        keep=[]
        count=0
        marker=re.compile(rb"/SmartPDF"+kind.encode()+rb"\s+BMC\b.*?\bEMC\b",re.S)
        for x in page.get_contents():
            if x in refs:
                count+=1
                continue
            data=doc.xref_stream(x)
            if data and b"/SmartPDF" in data:
                replacement,n=marker.subn(b" ",data)
                if n:
                    # A content stream may be shared between pages. Copy on write.
                    x=doc.get_new_xref()
                    doc.update_object(x,"<<>>")
                    doc.update_stream(x,replacement)
                    count+=n
            keep.append(str(x)+" 0 R")
        if count:
            doc.xref_set_key(page.xref,"Contents","["+" ".join(keep)+"]")
            removed+=count
    if not removed:
        raise ValueError("No tagged items found. For older files choose Review existing text.")
    return removed


def remove_legacy(doc,items):
    for i in sorted(set(i for i,s in items)):
        p=doc[i]
        if any(p.annots(types=[pdf.PDF_ANNOT_REDACT])):
            raise ValueError("Resolve pending redaction annotations first.")
        keep=list(spans(p))
        for j,s in items:
            if j!=i:
                continue
            keep.remove(s)
            r=pdf.Rect(s['bbox'])
            r.y0=r.y0+r.height*.4
            r.y1=r.y0+s["size"]*.12
            if any(r.intersects(a["from"]*p.derotation_matrix) for a in p.get_links()):
                raise ValueError("Selection overlaps a link.")
            p.add_redact_annot(r,fill=False,cross_out=False)
        p.apply_redactions(images=0,graphics=0)
        def signature(seq):
            return sorted((s["text"],tuple(round(v,2) for v in s["origin"])) for s in seq if s["text"].strip())
        if signature(keep)!=signature(spans(p)):
            raise ValueError("Neighboring text would change. Select fewer items.")


def watermark(doc,indices,text,size,color,opacity):
    font=pdf.Font('hebo')
    for i in indices:
        p=doc[i]
        w=font.text_length(text,fontsize=size)
        if w>p.rect.width-20 or size>p.rect.height*.8:
            raise ValueError("Reduce the watermark size.")
        pt=pdf.Point((p.rect.width-w)/2,p.rect.height/2+size*.32)
        draw(p,pt*p.derotation_matrix,text,font,size,color,p.rotation,opacity)
        label_stream(p,'Watermark')


def move_pages(doc,indices,action,before=1,source=None):
    if action=="Rotate right" or action=="Rotate left":
        for n in indices:
            p=doc[n]
            p.set_rotation(p.rotation+(90 if action=="Rotate right" else -90))
    elif action=="Delete":
        if len(indices)>=len(doc):
            raise ValueError("Keep at least one page.")
        doc.delete_pages(sorted(indices))
    elif action=="Insert PDF":
        with pdf.open(source) as src:
            doc.insert_pdf(src,start_at=before-1)
    elif action=="Insert blank":
        dim=doc[indices[0]].rect
        doc.new_page(pno=before-1,width=dim.width,height=dim.height)
    elif action=="Duplicate":
        for i in sorted(indices,reverse=True):
            doc.fullcopy_page(i,to=i+1 if i<len(doc)-1 else -1)
    elif action=="Reorder":
        if sorted(indices)!=list(range(len(doc))):
            raise ValueError("Include every page once, for example 3,1-2.")
        doc.select(indices)


def _isolated_image(page,old,images,selected):
    """Recognize a dedicated q/cm/Do/Q image placement, not a whole page."""
    doc=page.parent
    xref=selected['xref']
    if not xref:
        return None
    names={x[7] for x in page.get_images(full=True) if x[0]==xref and not x[-1]}
    matched=[]
    for index,ref in enumerate(page.get_contents()):
        if doc.xref_get_key(ref,"Length")[1].isdigit() and int(doc.xref_get_key(ref,"Length")[1])>1024:
            continue
        data=doc.xref_stream(ref)
        match=re.fullmatch(rb'\s*q\s+((?:[-+.0-9]+\s+){6})cm\s+/([a-zA-Z0-9_.-]+)\s+Do\s+Q\s*',data)
        if not match or match[2].decode('ascii') not in names:
            continue
        matrix=pdf.Matrix(*map(float,match[1].split()))
        box=pdf.Rect(0,0,1,1)*matrix*page.transformation_matrix
        if max(abs(a-b) for a,b in zip(box,old))<.04 or (
                page.rotation and sum(i['xref']==xref for i in images)==1):
            matched.append(index)
    return matched[0] if len(matched)==1 else None


def _private_resources(page):
    # Never remove a name from a resource dictionary shared by other pages.
    doc=page.parent
    for key in ("Resources","Resources/XObject"):
        kind,value=doc.xref_get_key(page.xref,key)
        if kind=="xref":
            doc.xref_set_key(page.xref,key,doc.xref_object(int(value.split()[0])))
        elif kind!="dict":
            break


def image_change(page,rect,source=None,old=None,resize=False):
    """Edit one placement. Never alter a shared image object in place."""
    doc=page.parent
    bounds=page.rect*page.derotation_matrix
    if source or resize:
        if rect.is_empty or not bounds.contains(rect):
            raise ValueError("Image would exceed the page.")
    if old is None:
        if source:
            _private_resources(page)
            original=page.get_contents()
            page.insert_image(rect,stream=source,keep_proportion=False,rotate=page.rotation)
            refs=page.get_contents()
            # MuPDF may isolate earlier graphics with a new q/Q pair. Keep
            # track of precisely the pair we added, restoring the original
            # graphics state if the last placed image is later removed.
            if (original and len(refs)==len(original)+3 and refs[1:-2]==original
                    and doc.xref_stream(refs[0]).strip()==b'q'
                    and doc.xref_stream(refs[-2]).strip()==b'Q'):
                doc.xref_set_key(refs[0],"StudioWrapperEnd",f"{refs[-2]} 0 R")
                doc.xref_set_key(refs[0],"StudioOriginalCount",str(len(original)))
        return
    if (old & bounds).get_area()>=bounds.get_area()*.92:
        raise ValueError("The full-page scan is protected. Click a separate picture placed over it.")
    entries=doc[page.number].get_image_info(xrefs=True,hashes=True)
    hits=[i for i in entries if pdf.Rect(i["bbox"])==old]
    if len(hits)!=1:
        raise ValueError("Cannot identify a single picture at this position.")
    selected=hits[0]
    index=_isolated_image(page,old,entries,selected)
    if index is None:
        if resize:
            source=doc.extract_image(selected["xref"])["image"]
        _change_unlayered(page,rect,source,old)
    else:
        # Preserve drawing order and keep the background, OCR and annotations.
        refs=page.get_contents()
        _private_resources(page)
        removed=doc.xref_stream(refs.pop(index))
        name=re.search(rb"/([a-zA-Z0-9_.-]+)\s+Do",removed)[1]
        if source or resize:
            args={"xref":selected["xref"]} if resize else {"stream":source}
            page.insert_image(rect,keep_proportion=False,rotate=page.rotation,**args)
            refs.insert(index,page.get_contents()[-1])
        elif (len(refs)>2 and doc.xref_get_key(refs[0],"StudioWrapperEnd")==("xref",f"{refs[-1]} 0 R")
              and doc.xref_get_key(refs[0],"StudioOriginalCount")[1]==str(len(refs)-2)
              and doc.xref_stream(refs[0]).strip()==b'q'
              and doc.xref_stream(refs[-1]).strip()==b'Q'):
            refs=refs[1:-1]
        doc.xref_set_key(page.xref,"Contents","["+" ".join(f"{r} 0 R" for r in refs)+"]")
        if (re.fullmatch(rb"fzImg[0-9]+",name) and b"/"+name not in doc[page.number].read_contents()
                and b"#" not in doc[page.number].read_contents() and not page.get_xobjects()
                and doc.xref_get_key(page.xref,"Resources/XObject")[0]=="dict"):
            doc.xref_set_key(page.xref,"Resources/XObject/"+name.decode(),"null")
    remaining=[(i["bbox"],i["digest"]) for i in doc[page.number].get_image_info(hashes=True)]
    for image in entries:
        if image is selected:
            continue
        item=(image["bbox"],image["digest"])
        if item not in remaining:
            raise ValueError("Another image would be affected. No changes applied.")
        remaining.remove(item)
    if len(remaining)!=int(bool(source or resize)):
        raise ValueError("Could not verify this image change.")
    if remaining and max(abs(a-b) for a,b in zip(remaining[0][0],rect))>.05:
        raise ValueError("Could not verify the new placement.")


def _change_unlayered(page,rect,source=None,old=None):
    if old is not None:
        if any(page.annots(types=[pdf.PDF_ANNOT_REDACT])):
            raise ValueError("Resolve pending redactions first.")
        others=[pdf.Rect(i['bbox']) for i in page.get_image_info()]
        others.remove(old)
        if any(old.intersects(r) for r in others):
            raise ValueError("Overlapping images cannot be isolated safely.")
        page.add_redact_annot(old,fill=False,cross_out=False)
        page.apply_redactions(images=1,graphics=0,text=1)
        if len(page.get_image_info())!=len(others):
            raise ValueError("Could not isolate the image.")
    if source:
        if not (page.rect*page.derotation_matrix).contains(rect):
            raise ValueError("Image would exceed the page.")
        page.insert_image(rect,stream=source,keep_proportion=False,rotate=page.rotation)


def scrub(doc,regions,target):
    # Rebuild only from visible pixels. No source objects, hidden layers or metadata.
    with pdf.open() as clean:
        for i,page in enumerate(doc):
            r=page.rect
            zoom=min(3,(32000000/r.get_area())**.5)
            pix=page.get_pixmap(matrix=pdf.Matrix(zoom,zoom),alpha=False,annots=True)
            for idx,rect in regions:
                if idx==i:
                    area=(rect*page.rotation_matrix*zoom).irect & pix.irect
                    if area.is_empty or not pix.set_rect(area,(0,0,0)):
                        raise ValueError("Invalid redaction rectangle.")
            clean.new_page(width=r.width,height=r.height).insert_image(r,pixmap=pix)
        save(clean,target)


def protected(doc,target,password):
    if not password or len(password.encode())>40:
        raise ValueError("Use between 1 and 40 UTF-8 bytes for the PDF password.")
    with destination(target) as tmp:
        doc.save(tmp,garbage=3,deflate=True,encryption=pdf.PDF_ENCRYPT_AES_256,
                 owner_pw=password,user_pw=password,permissions=-1)
        with pdf.open(tmp) as check:
            if not check.needs_pass or not check.authenticate(password):
                raise ValueError("Password verification failed.")


def compress(doc,target,quality):
    if quality:
        from PIL import Image
        # Size shared image resources for their largest placement. Preserve
        # transparency, colour-managed images, masks and small artwork.
        sizes={}
        for page in doc:
            for item in page.get_image_info(xrefs=True):
                ref=item["xref"]
                if ref:
                    rect=pdf.Rect(item["bbox"])
                    sizes[ref]=max(sizes.get(ref,0),max(rect.width,rect.height)*150/72)
        for ref,edge in sizes.items():
            if any(doc.xref_get_key(ref,k)[0]!="null" for k in
                   ("SMask","Mask","ImageMask","Decode","Alternates")):
                continue
            if doc.xref_get_key(ref,"ColorSpace")[1] not in ("/DeviceRGB","/DeviceGray"):
                continue
            raw=doc.extract_image(ref)
            if not raw or raw["width"]*raw["height"]>50000000 or max(raw["width"],raw["height"])<400:
                continue
            with Image.open(io.BytesIO(raw["image"])) as im:
                if im.mode not in ("RGB","L"):
                    continue
                side=max(1,round(edge))
                im.thumbnail((side,side),Image.Resampling.LANCZOS)
                data=io.BytesIO()
                im.save(data,format="JPEG",quality=quality,optimize=True)
                if data.tell()>=len(doc.xref_stream_raw(ref)):
                    continue
                doc.update_stream(ref,data.getvalue(),compress=False)
                for key,value in {"Filter":"/DCTDecode","Width":str(im.width),
                                  "Height":str(im.height),"BitsPerComponent":"8",
                                  "DecodeParms":"null","ColorSpace":"/DeviceRGB" if im.mode=="RGB" else "/DeviceGray"}.items():
                    doc.xref_set_key(ref,key,value)
    with destination(target) as tmp:
        doc.save(tmp,garbage=4,deflate=True,deflate_images=True,deflate_fonts=True,use_objstms=1)
        with pdf.open(tmp) as check:
            if len(check)!=len(doc):
                raise ValueError("Compression failed.")


def export_office(doc,target,excel=False):
    if excel:
        from openpyxl import Workbook
        from openpyxl.utils import get_column_letter
        book=Workbook()
        book.remove(book.active)
    else:
        from docx import Document
        from docx.shared import Pt
        book=Document()
    count=0
    for n,page in enumerate(doc):
        if excel:
            sheet=book.create_sheet(f"Page {n+1}")
            rows=[]
            try:
                tables=page.find_tables().tables
                for table in tables:
                    rows.extend(table.extract())
                    rows.append([])
            except (ValueError,RuntimeError,AttributeError):
                rows=[]
            if not rows:
                lines=[]
                for x,y,_,_,word,*_ in sorted(page.get_text('words'),key=lambda w:(round(w[1],0),w[0])):
                    if not lines or abs(lines[-1][0]-y)>3:
                        lines.append((y,[]))
                    lines[-1][1].append((x,word))
                rows=[[v for _,v in sorted(words)] for _,words in lines]
            for row in rows:
                sheet.append([str(c or '') for c in row])
                for cell in sheet[sheet.max_row]:
                    cell.data_type='s'
                count+=len(row)
            for col in sheet.columns:
                sheet.column_dimensions[get_column_letter(col[0].column)].width=min(55,max([11]+[len(str(c.value or ""))+3 for c in col]))
        else:
            if n:
                book.add_page_break()
            for block in page.get_text('dict',flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES,sort=True)['blocks']:
                para=book.add_paragraph()
                for i,line in enumerate(block.get('lines',[])):
                    if i:
                        para.add_run().add_break()
                    for span in line['spans']:
                        run=para.add_run(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',span['text']))
                        run.font.size=Pt(max(1,min(100,span['size'])))
                        run.bold=bool(span['flags'] & 16)
                        run.italic=bool(span['flags'] & 2)
                        count+=1
    if not count:
        raise ValueError("No text detected. Run OCR first.")
    with destination(target) as tmp:
        book.save(tmp)


def compare(doc,other):
    changes=[]
    for i in range(max(len(doc),len(other))):
        if i>=min(len(doc),len(other)):
            changes.append(f"Page {i+1} "+("added" if i>=len(doc) else "removed"))
            continue
        a,b=doc[i],other[i]
        lines=list(difflib.unified_diff(a.get_text(sort=True).splitlines(),
                 b.get_text(sort=True).splitlines(),fromfile="Current",tofile="Other",lineterm=""))
        if lines:
            changes.append(f"Page {i+1}\n"+'\n'.join(lines))
        elif a.rect!=b.rect or a.get_pixmap().samples!=b.get_pixmap().samples:
            changes.append(f"Page {i+1} has visual differences with matching extracted text.")
    return '\n\n'.join(changes) or 'No text or rendered page differences detected.'


def sign_file(source,target,cert,password):
    from pyhanko.sign import signers
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    import uuid
    signer=signers.SimpleSigner.load_pkcs12(str(cert),passphrase=password.encode())
    if not signer:
        raise ValueError("Could not unlock the certificate. Check the file and password.")
    with destination(target) as tmp,open(source,'rb') as stream,tmp.open('wb') as output:
        writer=IncrementalPdfFileWriter(stream)
        meta=signers.PdfSignatureMetadata(field_name='Signature_'+uuid.uuid4().hex)
        signers.sign_pdf(writer,meta,signer=signer,output=output)


def verify_file(path):
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext
    with open(path,'rb') as stream:
        reader=PdfFileReader(stream,strict=False)
        results=[]
        for signature in reader.embedded_signatures:
            status=validate_pdf_signature(signature,signer_validation_context=ValidationContext(allow_fetching=False))
            results.append(f"{signature.field_name}\n{signature.signer_cert.subject.human_friendly}\n{status.summary()}\n"
                           f"Integrity {status.intact and status.valid}    Trusted chain {status.trusted}")
        return "\n\n".join(results) or "No digital signatures found."
