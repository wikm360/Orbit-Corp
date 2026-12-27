import unicodedata, ctypes
import pypdfium2 as pdfium, pypdfium2.raw as c

def upright(rot):
    return {0:lambda x,y:(x,y),90:lambda x,y:(y,-x),180:lambda x,y:(-x,-y),270:lambda x,y:(-y,x)}[rot%360]

def cluster(vals,tol):
    out=[]
    for v in sorted(vals):
        if out and v-out[-1][-1]<=tol: out[-1].append(v)
        else: out.append([v])
    return [sum(g)/len(g) for g in out]

def merge(segs):
    """join collinear pieces: [(pos,start,end)] -> same, long ones only"""
    out=[]; segs.sort()
    groups=[]
    for s in segs:
        if groups and s[0]-groups[-1][-1][0]<=1.0: groups[-1].append(s)
        else: groups.append([s])
    for g in groups:
        pos=sum(x[0] for x in g)/len(g); iv=sorted((a,b) for _,a,b in g); a,b=iv[0]
        for a2,b2 in iv[1:]:
            if a2<=b+1.5: b=max(b,b2)
            else: out.append((pos,a,b)); a,b=a2,b2
        out.append((pos,a,b))
    return [s for s in out if s[2]-s[1]>6]

def grid(page,vis=()):
    T=upright(page.get_rotation())
    V,H=[],[]
    for o in page.get_objects(filter=[c.FPDF_PAGEOBJ_PATH]):
        l,b,r,t=o.get_bounds(); (x1,y1),(x2,y2)=T(l,b),T(r,t)
        l,r=sorted((x1,x2)); b,t=sorted((y1,y2))
        if r-l<2 and t-b>0.5: V.append(((l+r)/2,b,t))
        if t-b<2 and r-l>0.5: H.append(((b+t)/2,l,r))
    V,H=merge(V),merge(H)
    if len(V)<4 or len(H)<2: return None
    tp=page.get_textpage(); n=tp.count_chars()
    chars=[]
    for i in range(n):
        u=c.FPDFText_GetUnicode(tp.raw,i); ch=chr(u)
        if ch.isspace() or u<32: continue
        l,b,r,t=tp.get_charbox(i,loose=True); x,y=T((l+r)/2,(b+t)/2)
        chars.append((i,ch,x,y,(round(l,2),round(r,2),round(b,2))))
    # lam-alef ligatures come out as alef,lam sharing one box
    for k in range(len(chars)-1):
        a,b=chars[k],chars[k+1]
        if a[1] in "اأإآ" and b[1]=="ل" and a[4]==b[4]:
            chars[k],chars[k+1]=(a[0],"ل")+a[2:],(b[0],a[1])+b[2:]
    full={i:chr(c.FPDFText_GetUnicode(tp.raw,i)) for i in range(n)}
    xs=cluster([v[0] for v in V],2.0)
    ys=cluster([h[0] for h in H],1.2)[::-1]
    cover=[sum(e-s for p,s,e in V if abs(p-x)<=2) for x in xs]
    gx=[x for x,cv in zip(xs,cover) if cv>=0.25*max(cover)]
    import re as _re
    def visual(items):
        # cells holding latin letters: rebuild reading order from x (right to left, latin/digit runs left to right)
        seq=sorted(items,key=lambda ch:-ch[2])
        ltr=lambda ch: ch[1].isascii() and (ch[1].isalnum() or ch[1] in ".,/=+")
        order=[]; k=0
        while k<len(seq):
            j=k
            while j<len(seq) and ltr(seq[j]): j+=1
            if j>k: order+=seq[k:j][::-1]; k=j
            else: order.append(seq[k]); k+=1
        out=""; prev=None
        for ch in order:
            if prev is not None:
                (l1,r1,_),(l2,r2,_)=prev[4],ch[4]
                if max(l1-r2,l2-r1)>1.0: out+=" "
            out+=ch[1]; prev=ch
        return " ".join(unicodedata.normalize("NFKC",out).replace("ي","ی").replace("ك","ک").split())
    def join(items):
        if any(ch[1].isascii() and ch[1].isalpha() for ch in items): return visual(items)
        out=""; prev=None
        for it in items:
            i=it[0]
            if prev is not None and i!=prev+1: out+=" "
            out+=it[1]; prev=i
        return " ".join(unicodedata.normalize("NFKC",out).replace("ي","ی").replace("ك","ک").split())
    def ckey(t): return "".join(sorted(t.replace(" ","").replace("\u200c","")))
    vmap={}
    for vx,vy,vt in vis:
        if sum(ch.isalpha() for ch in vt)>=2: vmap.setdefault(ckey(vt),[]).append((vy,vt))
    def fix(text,y):
        for vy,vt in vmap.get(ckey(text),[]):
            if abs(vy-y)<=5: return " ".join(vt.split())
        return text
    rows=[]; bands_out=[]
    for top,bot in zip(ys,ys[1:]):
        inside=[ch for ch in chars if bot<=ch[3]<top]
        if not inside: continue
        mid=(top+bot)/2
        edges=[x for x in xs if any(abs(p-x)<=2 and s-1.5<=mid<=e+1.5 for p,s,e in V)]
        if len(edges)<2: edges=[min(ch[2] for ch in inside)-1,max(ch[2] for ch in inside)+1]
        def col(ch): return next((k for k,(lo,hi) in enumerate(zip(edges,edges[1:])) if lo<=ch[2]<hi),None)
        lines=[]
        for ch in sorted(inside,key=lambda ch:-ch[3]):
            if lines and lines[-1][0]-ch[3]<=2.0: lines[-1][1].append(ch)
            else: lines.append((ch[3],[ch]))
        dense=[y for y,l in lines if len({col(ch) for ch in l})>=4]   # a data row of its own
        bands={}
        for y,l in lines:
            txt={}
            for ch in l: txt.setdefault(col(ch),[]).append(ch[1])
            numeric=any(all(x.isdigit() or x in ",./" for x in v) for v in txt.values())
            if dense and y not in dense and numeric and min(abs(d-y) for d in dense)>6:
                bands.setdefault(len(dense)+len(bands),[]).extend(l); continue   # stray number on its own line
            key=min(range(len(dense)),key=lambda d:abs(dense[d]-y)) if len(dense)>1 else 0
            bands.setdefault(key,[]).extend(l)
        for key_ in sorted(bands,key=lambda k:-max(ch[3] for ch in bands[k])):
            cells=[[] for _ in edges[1:]]
            for ch in bands[key_]:
                k=col(ch)
                if k is not None: cells[k].append(ch)
            row=[]
            for items in cells:
                # multi-line cell: read line by line, pdfium index order within a line
                ls=[]
                for ch in sorted(items,key=lambda ch:-ch[3]):
                    if ls and ls[-1][0]-ch[3]<=2.0: ls[-1][1].append(ch)
                    else: ls.append((ch[3],[ch]))
                row.append(" ".join(fix(join(sorted(l)),ly) for ly,l in ls) or None)
            fixed=[None]*max(1,len(gx)-1)
            for items,val in zip(cells,row):
                if not val: continue
                cx=(min(ch[2] for ch in items)+max(ch[2] for ch in items))/2
                g=next((k for k,(lo,hi) in enumerate(zip(gx,gx[1:])) if lo<=cx<hi),None)
                if g is not None: fixed[g]=val if fixed[g] is None else val+" "+fixed[g]
            if any(fixed):
                rows.append(fixed[::-1]); ys_=[ch[3] for ch in bands[key_]]
                bands_out.append((max(ys_)+5,min(ys_)-5,list(gx)))
    return rows,bands_out
