"""Vancouver references, manuscript citation runs, and importable bibliographies."""
import json
from pathlib import Path
import re
from docx import Document

BASE=Path(__file__).resolve().parents[1]
KEY=re.compile(r"\[([A-Z][A-Z_]+)\]")
GROUP=re.compile(r" *((?:\[[A-Z][A-Z_]+\] *)+)([.,;:]?)")
def records():return json.loads((BASE/"config/manuscript_templates/references_verified.json").read_text())
def compact(numbers):
    spans=[]
    for n in sorted(set(numbers)):
        if spans and spans[-1][-1]==n-1:spans[-1].append(n)
        else:spans.append([n])
    return ",".join(str(a[0])+"–"+str(a[-1]) if len(a)>=3 else ",".join(map(str,a)) for a in spans)
def segments(text,order):
    parts=[];deltas=[];end=0
    for m in GROUP.finditer(text):
        nums=[]
        for k in KEY.findall(m[1]):
            if k not in order:order.append(k)
            nums.append(order.index(k)+1)
        normal=text[end:m.start()]+m[2];sup=compact(nums)
        suffix=" " if not m[2] and m[1].endswith(" ") else ""
        parts.extend([(normal,False),(sup,True),(suffix,False)])
        deltas.append((m.end(),len(m[2]+sup+suffix)-len(m[0])))
        end=m.end()
    parts.append((text[end:],False))
    return parts,deltas
def initials(name):
    if ", " not in name:return name
    family,given=name.split(", ",1)
    return family+" "+"".join(t[0] for t in re.findall(r"[^\W\d_]+",given))
def pages(p):
    m=re.fullmatch(r"(\d+)[–-](\d+)",p)
    if not m:return p
    a,b=m.groups()
    if len(a)==len(b):
        while len(b)>1 and a[0]==b[0]:a,b=a[1:],b[1:]
    return m[1]+"–"+b
def formatted(r):
    names=[initials(a) for a in r["authors"]]
    authors=", ".join(names[:6])+(", et al" if len(names)>6 else "")
    if r["kind"]=="article":
        publication=f"{r['journal']} {r['year']};{r['volume']}:{pages(r['pages'])}."
    else:
        publication=(r["location"]+": " if r.get("location") else "")+r["publisher"]+", "+r.get("date",r["year"])+"."
    if r['key']=="RAND_HRS":
        publication+=" HRS public-use dataset distributed by the University of Michigan, Ann Arbor, May 2025."
    return f"{authors}. {r['title']}. {publication} {r['url']}"
def validate(docpath,md,db):
    doc=Document(docpath)
    lines=[p.text for p in doc.paragraphs];idx=lines.index("References")
    assert not KEY.search("\n".join(lines)) and not KEY.search(md) and "HUMAN_POLISH_NOTES" not in md
    assert "[REF_KEY]" not in md and not doc.comments
    numbered=lines[idx+1:]
    matches=[(int(x),v) for x,v in (re.fullmatch(r"(\d+)\. (.+)",line).groups() for line in numbered)]
    by_row={formatted(r):k for k,r in db.items()}
    assert [n for n,v in matches]==list(range(1,len(db)+1)) and {v for n,v in matches}==set(by_row)
    groups=[r.text for p in doc.paragraphs[:idx] for r in p.runs if r.font.superscript]
    assert groups==re.findall(r"<sup>([0-9,–]+)</sup>",md)
    first=[]
    for group in groups:
        for item in group.split(","):
            ns=list(map(int,item.split("–")))
            for n in range(ns[0],ns[-1]+1):
                if n not in first:first.append(n)
    assert first==list(range(1,len(db)+1))
    return [by_row[v] for n,v in matches],len(groups)

def export(db,directory):
    bib=[];ris=[]
    for key,r in db.items():
        au=r["authors"];kind=r["kind"]
        fields=dict(author=" and ".join(a if ", " in a else "{"+a+"}" for a in au),title="{"+r["title"]+"}",year=r["year"])
        for src,target in [("journal","journal"),("volume","volume"),("issue","number"),("pages","pages"),("publisher","publisher"),("location","address"),("doi","doi"),("url","url")]:
            if r.get(src):fields[target]=r[src]
        if "pages" in fields:fields["pages"]=re.sub("[-–]","--",fields["pages"])
        if r.get("isbn"):fields["isbn"]=r["isbn"][0]
        bib.append("@"+kind+"{"+key+",\n"+",\n".join("  "+k+" = {"+v+"}" for k,v in fields.items())+"\n}")
        rows=[("TY",{"article":"JOUR","book":"BOOK","misc":"DATA"}[kind]),("ID",key),("TI",r["title"]),*[("AU",a) for a in au],("PY",r["year"])]
        for src,tag in [("journal","JO"),("volume","VL"),("issue","IS"),("publisher","PB"),("location","CY"),("doi","DO"),("url","UR")]:
            if r.get(src):rows.append((tag,r[src]))
        if r.get("pages"):
            limits=re.split("[-–]",r["pages"]);rows.append(("SP",limits[0]))
            if len(limits)>1:
                last=limits[-1]
                if len(last)<len(limits[0]):last=limits[0][:len(limits[0])-len(last)]+last
                rows.append(("EP",last))
        rows.extend(("SN",i) for i in r.get("isbn",[]))
        ris.append("\n".join(k+"  - "+v for k,v in rows)+"\nER  -")
    (directory/"references_verified.bib").write_text("\n\n".join(bib)+"\n")
    (directory/"references_verified.ris").write_text("\n\n".join(ris)+"\n")
