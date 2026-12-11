"""Render article paragraphs and check every evidence insertion in the saved files."""
import json,re
import step8_citations as citations
from pathlib import Path
from string import digits
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Inches, RGBColor
from step5_common import root, pub

templates=root/'config/manuscript_templates'
dest=root/'manuscript'
meta=json.loads((root/'config/manuscript_meta.json').read_text())
authors = meta['authors']
institutions = meta['affiliations']
superscripts = str.maketrans(digits,'⁰¹²³⁴⁵⁶⁷⁸⁹')
author_names = [a['given']+' '+a['family'] for a in authors]
byline = ', '.join(name+a['affiliation'].translate(superscripts)+('*' if 'email' in a else '')
                   for name,a in zip(author_names,authors))
contacts = [f"{name}, {institutions[a['affiliation']]}. Email: {a['email']}".rstrip()
            for name,a in zip(author_names,authors) if 'email' in a]
def sections(name):
    text=(templates/name).read_text().strip()
    if name in ('article.md.in','letters.md.in','legends.md.in'):
        remainder=re.sub(r'{{\w+}}|\b1\.0\b|\bCES-D-(?:8|10)\b|\b(?:Figure|Table|Box) S?\d+|\b(?:2004|2010|2011|2018|2022|2023)\b','',text)
        assert not re.search(r'\d',remainder),'Unregistered numeric literal in '+name
    return [(s.split('\n',1)[0],s.split('\n',1)[1].strip().split('\n\n')) for s in re.split(r'^# ',text,flags=re.M) if s.strip()]

def words(text):
    return len(re.findall(r"(?<!\w)\d+(?:,\d{3})*(?:\.\d+)?%?|\b[\w]+(?:[’'\-][\w]+)*\b",re.sub(r'\[[A-Z_]+\]','',text)))

def document(lines=False):
    doc=Document()
    for key in ['Normal','Title','Subtitle','Heading 1','Heading 2','List Bullet']:
        style=doc.styles[key]
        style.font.name='Times New Roman';style.font.size=Pt(12)
        style.font.color.rgb=RGBColor.from_string('000000')
        style.paragraph_format.line_spacing=2
        style.paragraph_format.space_after=Pt(3)
        style.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Times New Roman')
    lang=OxmlElement('w:lang');lang.set(qn('w:val'),'en-US');doc.styles['Normal'].element.get_or_add_rPr().append(lang)
    sec=doc.sections[0]
    sec.left_margin=sec.right_margin=Inches(1.05);sec.top_margin=sec.bottom_margin=Inches(.85)
    if lines:
        node=OxmlElement('w:lnNumType')
        for k,v in {'countBy':'1','restart':'continuous','distance':'260'}.items():node.set(qn('w:'+k),v)
        sec._sectPr.insert_element_before(node,'w:cols','w:docGrid')
    p=sec.footer.paragraphs[0];p.alignment=2
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');p._p.append(field)
    return doc
class Writer:
    def __init__(self,registry,numbered=False):
        self.citation_order=[];self.registry=registry;self.doc=document(numbered);self.md=[];self.rows=[];self.events=[]
    def add(self,template,style='Normal',section=''):
        template=template.replace('**','')
        md_prefix={'Title':'# ','Heading 1':'## ','Heading 2':'### ','List Bullet':'- '}.get(style,'')
        row='';end=0
        for m in re.finditer(r'{{(\w+)}}',template):
            row+=template[end:m.start()];key=m[1]
            val=self.registry.get(key)
            if val is not None:
                self.events.append(dict(section=section,paragraph=len(self.rows),offset=len(row),key=key))
                row+=val['text']
            else:row+=meta[key]
            end=m.end()
        row+=template[end:];assert '{{' not in row
        parts,deltas=citations.segments(row,self.citation_order)
        for event in self.events:
            if event['paragraph']==len(self.rows):
                event['offset']+=sum(change for end,change in deltas if end<=event['offset'])
        plain=''.join(text for text,sup in parts)
        self.rows.append(plain)
        self.md.append(md_prefix+''.join('<sup>'+t+'</sup>' if sup else t for t,sup in parts))
        para=self.doc.add_paragraph(style=style)
        for text,sup in parts:
            if text:
                run=para.add_run(text)
                if sup:run.font.superscript=True
        return plain
    def save(self,file,markdown=False):
        self.doc.core_properties.author=', '.join(author_names)
        self.doc.save(file)
        actual=[p.text for p in Document(file).paragraphs]
        assert actual==self.rows,file
        if markdown:
            md=file.with_suffix('.md')
            md.write_text('\n\n'.join(self.md)+'\n')
            stored=md.read_text().strip().split('\n\n')
            assert [re.sub(r'^(?:#{1,3} |- )','',v).replace('<sup>','').replace('</sup>','') for v in stored]==actual
        for e in self.events:
            v=self.registry[e['key']];k=e['offset'];t=actual[e['paragraph']][k:k+len(v['text'])]
            assert t==format(v['value'],v['format'])
            e.update(rendered=t,source=v['source'])
        return self.events

def article(registry,expanded):
    sections0=sections('article.md.in');parts=[]
    for i,(heading,ps) in enumerate(sections0):
        parts.append((heading,[p.removeprefix('+') for p in ps if expanded or not p.startswith('+')]))
    def count(ps):
        return sum(words(re.sub(r'{{(\w+)}}',lambda m:registry[m[1]]['text'],p)) for p in ps)
    stat={h:count(ps) for h,ps in parts[5:]}
    stat['Abstract']=sum(count(ps) for h,ps in parts[:4]);stat['Body']=sum(stat[h] for h in ['Introduction','Methods','Results','Discussion'])
    assert stat['Abstract']<=250 and len(meta['running_title'])<=50
    if expanded:
        for h,lo,hi in [('Introduction',550,650),('Methods',1100,1300),('Results',1200,1400),('Discussion',1100,1300)]:assert lo<=stat[h]<=hi,(h,stat)
    else:assert 2700<=stat['Body']<=2950 and 220<=stat['Abstract']<=250,stat
    wr=Writer(registry,True)
    wr.add('{{title}}','Title');wr.add('Running title: {{running_title}}')
    wr.add('Authors: '+byline)
    for number, affiliation in institutions.items():
        wr.add(number.translate(superscripts)+' '+affiliation)
    wr.add('Corresponding authors*')
    for contact in contacts:wr.add(contact)
    wr.add(f"Abstract: {stat['Abstract']} words. Main text: {stat['Body']:,} words.")
    for h,v in [('Ethics','{{ethics}}'),('Data availability','HRS and CHARLS data are available from the respective study portals under their access terms. The code archive contains no participant records.'),('Code availability','{{code_availability}}'),('Funding','{{funding}}'),('Conflicts of interest','{{conflicts}}'),('Author contributions (CRediT)','{{contributions}}'),('Acknowledgments','{{acknowledgments}}')]:
        wr.add(h+': '+v)
    wr.add('Abstract','Heading 1')
    for i,(h,ps) in enumerate(parts):
        if i==4:wr.add('Keywords: {{keywords}}')
        tag=('Abstract / ' if i<4 else '')+h
        wr.add(h,'Heading 2' if i<4 else 'Heading 1')
        for j,p in enumerate(ps):
            wr.add(p,'List Bullet' if i==4 else 'Normal',tag)
            if i==4:
                para=wr.doc.paragraphs[-1]
                border=OxmlElement('w:pBdr')
                edges=['left','right']+(['top'] if j==0 else [])+(['bottom'] if j==len(ps)-1 else [])
                for edge in edges:
                    b=OxmlElement('w:'+edge)
                    for attr,v in [('val','single'),('sz','4'),('space','4'),('color','555555')]:b.set(qn('w:'+attr),v)
                    border.append(b)
                para._p.get_or_add_pPr().append(border)
                para.paragraph_format.keep_with_next=j<len(ps)-1
    wr.add('Declaration of artificial intelligence (AI) use','Heading 1');wr.add('{{ai_declaration}}')
    for line in (templates/'box1.md.in').read_text().splitlines():
        if line.strip():wr.add(line.lstrip('# '),'Heading 1' if line.startswith('# ') else 'Heading 2' if line.startswith('## ') else 'Normal','Box 1')
    wr.add('Figure legends','Heading 1')
    for h,ps in sections('legends.md.in'):
        wr.add(h,'Heading 2')
        for p in ps:wr.add(p,section=h)
    wr.add('References','Heading 1')
    db=citations.records()
    assert set(wr.citation_order)==set(db)
    for index,key in enumerate(wr.citation_order,1):
        wr.add(f'{index}. '+citations.formatted(db[key]))
    stem='Manuscript_Expanded_Review' if expanded else 'Manuscript_Main_IJE'
    f=dest/(stem+'.docx')
    events=wr.save(f,True)
    return stat,events

def standalone_box():
    # Keep the original Word typography and paragraph styles in the submission copy.
    source=next(pub.glob('Box1*.docx'))
    d=Document(source)
    md=(templates/'box1.md.in').read_text()
    lines=[line.lstrip('# ').replace('**','') for line in md.splitlines() if line.strip()]
    for paragraph,line in zip(d.paragraphs,lines,strict=True):
        runs=paragraph.runs
        prefix=''.join(r.text for r in runs[:-1])
        assert line.startswith(prefix)
        runs[-1].text=line[len(prefix):]
    path=dest/'Box1_checklist.docx'
    d.save(path)
    path.with_suffix('.md').write_text(md)
    assert [p.text for p in Document(path).paragraphs]==lines

def letters(reg,counts):
    answer={}
    for name,pars in sections('letters.md.in'):
        w=Writer(reg)
        for p in pars:
            if p=='{{correspondence}}':
                for contact in contacts:w.add(contact)
                continue
            if meta.get("zenodo_doi"):
                p=p.replace("are ready for archiving on GitHub and Zenodo","are available at "+meta["repository_url"]+"/releases/tag/v1.0.0 and https://doi.org/"+meta["zenodo_doi"])
            p=p.replace('{{abstractWords}}',str(counts['Abstract'])).replace('{{bodyWords}}',format(counts['Body'],',d'))
            w.add(p,section=name+' cover letter')
        f=dest/'cover_letters'/('Cover_Letter_'+name+'.docx');answer[f.stem]=w.save(f)
    return answer
def checklist():
    doc=document();doc.add_heading('STROBE cohort and RECORD reporting checklist',0)
    doc.add_paragraph('Cross-references apply to the journal-length manuscript and its accompanying tables. RECORD entries address secondary use of harmonized surveys. The data sources are interview studies. The title page reports the original study approvals, participant consent, and the exemption for this secondary analysis.')
    rows=(templates/'checklist.tsv').read_text().strip().splitlines()
    for group in ['STROBE','RECORD']:
        doc.add_heading(group,1);table=doc.add_table(rows=0,cols=3);table.style='Table Grid';table.autofit=False
        for col,width in zip(table.columns,[1,1.65,3.65]):col.width=Inches(width)
        for line in ['Item\tReporting topic\tLocation and applicability',*[r for r in rows if r.startswith(group+' ')]]:
            row=table.add_row()
            for cell,width,t in zip(row.cells,[1,1.65,3.65],line.split('\t')):
                cell.width=Inches(width);cell.text=t
            row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        table.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
    f=dest/'STROBE_RECORD_Checklist.docx';doc.save(f)
    assert sum(len(t.rows)-1 for t in Document(f).tables)==len(rows)
def bibliography():
    entries=[]
    for row in (templates/'references.tsv').read_text().splitlines():
        key,kind,auth,title,year,pubname,url=row.split('\t')
        fields={'author':auth,'title':title,'year':year,'journal' if kind=='article' else 'publisher':pubname,'url':url,'note':'[VERIFY_BEFORE_SUBMISSION] Confirm final release, year, pagination and journal style.'}
        items=',\n'.join('  '+k+' = {'+v+'}' for k,v in fields.items() if v)
        entries.append('@'+kind+'{'+key+',\n'+items+'\n}')
    (dest/'references_seed.bib').write_text('\n\n'.join(entries)+'\n')

