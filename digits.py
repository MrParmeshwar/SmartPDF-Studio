# SPDX-License-Identifier: AGPL-3.0-only
"""Keep original font operators and spacing for fixed-length numeric edits."""
import re

# Only consider simple, contiguous strings in text-showing operators.
TOKEN = re.compile(rb'(?<!\S)[qQ](?!\S)|/([A-Za-z0-9_.+-]+)\s+[-+.\d]+\s+Tf\b|'
                   rb'(\[(?:\([^()\\]*\)|<[\da-fA-F]+>|[-+.\d\s])*\])\s*TJ\b|'
                   rb'(\([^()\\]*\)|<[\da-fA-F]+>)\s*Tj\b')
STRING = re.compile(rb'\([^()\\]*\)|<[\da-fA-F]+>')


def codes(doc, ref, wide):
    kind, value = doc.xref_get_key(ref, "ToUnicode")
    if kind != "xref":
        return {} if wide else {n:chr(n) for n in range(48,58)}
    cmap = doc.xref_stream(int(value.split()[0]))
    mapping = {}
    for block in re.findall(rb'beginbfchar(.*?)endbfchar', cmap, re.S):
        for a,b in re.findall(rb'<(\w+)>\s*<([0-9a-fA-F]{4})>',block):
            mapping[int(a,16)] = chr(int(b,16))
    for block in re.findall(rb'beginbfrange(.*?)endbfrange', cmap, re.S):
        for a,b,v in re.findall(rb'<(\w+)>\s*<(\w+)>\s*(<\w+>|\[[^]]*\])',block):
            lo,hi = int(a,16),int(b,16)
            if v.startswith(b'['):
                for i,unit in enumerate(re.findall(rb'<([0-9A-Fa-f]{4})>',v)):
                    mapping[lo+i] = chr(int(unit,16))
            else:
                start = int(v[1:-1],16)
                for n in range(48,58):
                    if 0 <= n-start <= hi-lo:
                        mapping[lo+n-start] = chr(n)
    return {k:v for k,v in mapping.items() if v in "0123456789"}


def locations(data, fonts):
    current = None
    stack = []
    for op in TOKEN.finditer(data):
        if op[0] == b'q':
            stack.append(current)
            continue
        if op[0] == b'Q':
            current = stack.pop() if stack else None
            continue
        if op[1]:
            current = fonts.get(op[1])
            continue
        if not current:
            continue
        wide, table = current
        field = 2 if op[2] else 3
        for item in STRING.finditer(op[field]):
            encoded = item[0].startswith(b'<')
            width = (2 if wide else 1)*(2 if encoded else 1)
            raw = item[0][1:-1]
            if len(raw)%width:
                continue
            for n in range(0,len(raw),width):
                unit = raw[n:n+width]
                code = int(unit,16) if encoded else int.from_bytes(unit,'big')
                pos = op.start(field)+item.start()+1+n
                yield table.get(code,' '),pos,width,encoded,current


def patch(page, span, new, spans, normalize):
    old = span["text"]
    if len(old)!=len(new) or old==new:
        return False
    changes = [i for i,(a,b) in enumerate(zip(old,new)) if a!=b]
    if any(old[i] not in "0123456789" or new[i] not in "0123456789" for i in changes):
        return False
    doc = page.parent
    expected = list(spans(page))
    if expected.count(span)!=1:
        return False
    expected[expected.index(span)] = dict(span,text=new)
    fonts = {}
    for ref,_,kind,name,key,enc,owner in page.get_fonts(full=True):
        if ref and normalize(name)==normalize(span["font"]):
            wide = kind=="Type0"
            if wide and enc!="Identity-H":
                continue
            table = codes(doc,ref,wide)
            if table:
                fonts.setdefault(owner,{})[key.encode()] = wide,table
    if not fonts:
        return False
    # Never patch a stream referenced by another page.
    shared = set()
    for other in doc:
        if other.number!=page.number:
            shared.update(other.get_contents())
            shared.update(x[0] for x in other.get_xobjects())
    digits = re.sub("[^0-9]"," ",old).strip()
    left = len(old)-len(re.sub("[^0-9]"," ",old).lstrip())
    streams = [(x,0) for x in page.get_contents()]+[(x,x) for x in fonts if x]
    for ref,owner in streams:
        if ref in shared or owner not in fonts:
            continue
        data = doc.xref_stream(ref)
        if not data or re.search(rb'\bBI\s',data):
            continue
        items = list(locations(data,fonts[owner]))
        decoded = ''.join(item[0] for item in items)
        for match in list(re.finditer(re.escape(digits),decoded))[:64]:
            updated = bytearray(data)
            for n in changes:
                _,pos,width,encoded,(_,table) = items[match.start()+n-left]
                code = next((k for k,v in table.items() if v==new[n]),None)
                if code is None or not encoded and not 48<=code<=57:
                    break
                value = f"{code:0{width}X}".encode() if encoded else bytes([code])
                if len(value)!=width:
                    break
                updated[pos:pos+width] = value
            else:
                doc.update_stream(ref,bytes(updated))
                if list(spans(page))==expected:
                    return True
                doc.update_stream(ref,data)
    return False
