# SPDX-License-Identifier: AGPL-3.0-only
from collections import Counter
from datetime import date
import os
from pathlib import Path
import re
import tempfile
import pymupdf as pdf

pdf.TOOLS.set_small_glyph_heights(True)


def groups(spec, count):
    if not spec.strip():
        return [list(range(count))]
    result = []
    for part in spec.split(","):
        match = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", part)
        if not match:
            raise ValueError("Use ranges like 1-3, 5, 7-9.")
        a, b = match.groups()
        if not 1 <= int(a) <= int(b or a) <= count:
            raise ValueError(f"Expected ascending page numbers from 1 to {count}.")
        result.append(list(range(int(a)-1, int(b or a))))
    return result


def save(doc, target):
    target = Path(target)
    fd, temp = tempfile.mkstemp(dir=target.parent, suffix=".pdf")
    os.close(fd)
    try:
        doc.save(temp, garbage=3, deflate=True)
        with pdf.open(temp) as check:
            if len(check) != len(doc):
                raise ValueError("Output page count mismatch.")
        os.replace(temp, target)
    finally:
        Path(temp).unlink(missing_ok=True)


def combine(paths):
    out = pdf.open()
    for path in paths:
        with pdf.open(path) as src:
            if src.needs_pass or not src.is_pdf:
                raise ValueError(f"Select an unlocked PDF instead of {path}.")
            out.insert_pdf(src)
    return out


def split(doc, ranges, folder, stem):
    dest = Path(folder) / (stem + "_split")
    dest.mkdir(exist_ok=False)
    for n, pages in enumerate(ranges, 1):
        with pdf.open() as out:
            out.insert_pdf(doc, from_page=pages[0], to_page=pages[-1])
            save(out, dest / f"{stem}_{n:03}.pdf")
    return dest


def spans(page):
    flags = pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES
    for block in page.get_text("dict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                yield dict(span, direction=line["dir"])


def normalize(name):
    return re.sub("[^a-z0-9]", "", re.sub(r"^[A-Z]{6}\+", "", name).lower()).removesuffix("mt").removesuffix("regular")


def supports(font, text):
    return all(font.has_glyph(ord(c)) for c in text if c != "\n")


def resolve(page, span, text, installed):
    name = normalize(span["font"])
    for xref, _, _, base, *_ in page.get_fonts(full=True):
        if normalize(base) != name or not xref:
            continue
        try:
            data = page.parent.extract_font(xref)[3]
            if data:
                font = pdf.Font(fontbuffer=data)
                if supports(font, text):
                    return font, False
        except Exception:
            continue
    for alias, base in pdf.Base14_fontdict.items():
        if normalize(base) == name:
            font = pdf.Font(fontname=alias)
            if supports(font, text):
                return font, False
    for path in installed:
        try:
            font = pdf.Font(fontfile=str(path))
            if supports(font, text):
                return font, True
        except Exception:
            continue
    raise ValueError("No available font covers these characters.")


def draw(page, point, text, font, size, color, rotate=0, opacity=1):
    if not text.strip():
        return
    if not supports(font, text):
        raise ValueError(f"{font.name} lacks a requested character.")
    key = "Studio" + str(page.parent.xref_length())
    if font.name.lower() in pdf.Base14_fontdict and font.name in pdf.Base14_fontdict.values():
        key = font.name
    else:
        page.insert_font(fontname=key, fontbuffer=font.buffer)
    lines = page.insert_text(point, text, fontname=key, fontsize=size, color=color,
                             rotate=rotate, fill_opacity=opacity, lineheight=1.25)
    if lines < len(text.splitlines()):
        raise ValueError("Text exceeds the page. Reduce size or move it.")


def exact_digits(page, span, new):
    import digits
    if not span.get("alpha",255) or not (span.get("char_flags",8) & 24):
        return False
    return digits.patch(page, span, new, spans, normalize)


def comparable(text):
    return text.replace("\xa0"," ").replace("\xad","-")


def replace(page, span, new, font, requested_size=None):
    if span["direction"] != (1., 0.) or not span.get("alpha",255) or not (span.get("char_flags",8) & 24):
        raise ValueError("Only horizontal visible source text can be replaced safely.")
    if any(page.annots(types=[pdf.PDF_ANNOT_REDACT])):
        raise ValueError("Resolve pending redactions on this page first.")
    box = pdf.Rect(span["bbox"])
    origin, size = pdf.Point(span["origin"]), span["size"]
    others = list(spans(page))
    others.remove(span)
    before = Counter((s["text"], s["origin"]) for s in others if s["text"].strip())
    output_size = requested_size or size
    if new.strip():
        end = origin.x + font.text_length(new, fontsize=output_size)
        if requested_size and requested_size > size:
            area = pdf.Rect(origin.x,origin.y-output_size*.82,end,origin.y+output_size*.2)
            if not (page.rect*page.derotation_matrix).contains(area) or any(
                    area.intersects(s["bbox"]) for s in others if s["text"].strip()):
                raise ValueError("Larger text would overlap another line or exceed the page.")
        if end > (page.rect * page.derotation_matrix).x1:
            raise ValueError("Replacement extends beyond the page.")
        extra = pdf.Rect(box.x1+.2, box.y0+size*.25, end, box.y1-size*.25)
        if any(extra.intersects(s["bbox"]) and s["text"].strip() for s in others):
            raise ValueError("Longer replacement would overlap neighboring text.")
    # Remove only glyphs. Preserve the original paint underneath them.
    strip = pdf.Rect(box.x0+.01, origin.y-size*.35, box.x1-.01, origin.y-size*.25)
    affected = [link for link in page.get_links()
                if strip.intersects(link["from"]*page.derotation_matrix)]
    if any(link["kind"] != pdf.LINK_URI for link in affected):
        raise ValueError("This text contains a special link that cannot be safely restored.")
    page.add_redact_annot(strip, fill=False, cross_out=False)
    page.apply_redactions(images=0, graphics=0, text=0)
    if before != Counter((s["text"], s["origin"]) for s in spans(page) if s["text"].strip()):
        raise ValueError("This span cannot be isolated safely. No changes applied.")
    for link in affected:
        if not any(a.get("uri")==link["uri"] and a["from"]==link["from"] for a in page.get_links()):
            page.insert_link(dict(kind=pdf.LINK_URI,uri=link["uri"], **{"from":link["from"]*page.derotation_matrix}))
    draw(page, origin, new, font, output_size, pdf.sRGB_to_pdf(span["color"]),
         opacity=span.get("alpha",255)/255)
    if new.strip() and not any(comparable(s["text"]) == comparable(new) and abs(pdf.Point(s["origin"])-origin) < .05
                               for s in spans(page)):
        raise ValueError("The replacement did not round-trip correctly. No changes applied.")


def stamp(doc, spec, slots, size, color, margin, start=None):
    indices = list(dict.fromkeys(i for r in groups(spec, len(doc)) for i in r))
    font = pdf.Font("helv")
    for offset, index in enumerate(indices):
        page = doc[index]
        w, h = page.rect.width, page.rect.height
        occupied = []
        for slot, template in enumerate(slots):
            if not template:
                continue
            number = index+1 if start is None else start+offset
            value = (template.replace("{page}", str(number)).replace("{total}", str(len(doc)))
                     .replace("{date}", date.today().isoformat()))
            width = font.text_length(value, fontsize=size)
            x = (margin, (w-width)/2, w-margin-width)[slot % 3]
            y = margin+size*font.ascender if slot < 3 else h-margin+size*font.descender
            rect = pdf.Rect(x, y-size*font.ascender, x+width, y-size*font.descender)
            if not page.rect.contains(rect) or any(rect.intersects(r) for r in occupied):
                raise ValueError(f"Slots overlap or exceed page {index+1}. Adjust text or margins.")
            occupied.append(rect)
            draw(page, pdf.Point(x,y)*page.derotation_matrix, value, font, size, color, page.rotation)
            from office import label_stream
            label_stream(page,"Number" if start is not None else "Header" if slot<3 else "Footer")
