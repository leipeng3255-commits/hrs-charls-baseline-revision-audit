"""Validate the shipped XML, vector pages, rendered tables and published numbers."""
from step5_common import *
from pathlib import Path
import re, sys, subprocess
from collections import Counter
from zipfile import ZipFile
from lxml import etree as ET
from openpyxl import load_workbook
from PIL import Image
import pymupdf
from tempfile import TemporaryDirectory
qcname=audit/'step5_visual_qc.json';manifest=audit/'step5_manifest_sha256.json'
report=out/'step5_figures_tables_report.md'
preview=root/'data_cache/step5_preview';preview.mkdir(exist_ok=True)
def sha(p):
    with p.open('rb') as fh:return hashlib.file_digest(fh,'sha256').hexdigest()
def visible(p):return all(not v.startswith(('._','.DS_Store')) for v in p.parts)
def verify_inputs():
    result={}
    for stage in (1,2,3,4):
        m=js(audit/f'step{stage}_manifest_sha256.json')
        subset={k:v for k,v in m.items() if k==f'01_audit/step1_audit_metrics.json'} if stage==1 else m
        # The entry point verifies the public code manifest. Verify private scientific inputs here.
        subset={k:v for k,v in subset.items() if not k.startswith('src/') and not Path(k).name.startswith('._')}
        assert subset and all(sha(root/k)==v for k,v in subset.items())
        result[str(stage)]=len(subset)
    return result
def figures():
    from itertools import combinations
    pymupdf.TOOLS.set_small_glyph_heights(True)
    res={};sci=re.compile(r'\d+[eE][+-]?\d+')
    for path in sorted(fig.glob('Figure*.svg')):
        tree=ET.parse(path);svg=tree.getroot();ns={'s':svg.nsmap[None]}
        nodes=tree.xpath('//s:text',namespaces=ns);assert nodes and not tree.xpath('//s:image',namespaces=ns)
        sizes=[];texts=[]
        for t in nodes:
            tx=''.join(t.itertext());texts.append(tx);assert not sci.search(tx),(path.name,tx)
            mat=re.search(r'font-size:\s*([\d.]+)px',t.get('style',''));assert mat is not None
            sizes.append(float(mat[1]))
        width=float(svg.get('width')[:-2]);height=float(svg.get('height')[:-2]);box=list(map(float,svg.get('viewBox').split()))
        assert abs(width*25.4/72-180)<.001 and abs(box[2]-width)<.001
        assert min(sizes)>=8 and width>0 and height>0
        pdf=path.with_suffix('.pdf');png=path.with_suffix('.png')
        doc=pymupdf.open(pdf);page=doc[0];assert len(doc)==1 and not page.get_images() and abs(page.rect.width-width)<.001
        spans=[s for b in page.get_text('dict')['blocks'] for l in b.get('lines',[]) for s in l['spans']]
        assert spans and all(page.rect.contains(pymupdf.Rect(s['bbox'])) for s in spans),path.name
        for left,right in combinations(spans,2):
            overlap=pymupdf.Rect(left['bbox']) & pymupdf.Rect(right['bbox'])
            assert overlap.width<.1 or overlap.height<.1,(path.name,left['text'],right['text'])
        assert min(s['size'] for s in spans)>=7.99
        with Image.open(png) as im:
            dpi=im.info['dpi'];px=im.size;assert max(abs(x-600) for x in dpi)<.1 and abs(px[0]-width/72*600)<1.1;im.verify()
        byte={p.suffix:p.stat().st_size for p in (path,pdf,png)};assert min(byte.values())>1000
        res[path.stem]={'width_mm':round(width*25.4/72,4),'height_mm':round(height*25.4/72,4),'minimum_pt':min(sizes),'svg_text_nodes':len(nodes),'scientific_notation_strings':0,'out_of_page_text':0,'colliding_text_pairs':0,'png_pixels':px,'png_dpi':dpi,'bytes':byte}
    assert len(res)==6;return res
WNS={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
def docvals(path):
    with ZipFile(path) as z:
        assert z.testzip() is None
        tree=ET.fromstring(z.read('word/document.xml'))
    tables=[]
    for t in tree.xpath('//w:tbl',namespaces=WNS):
        def val(k):return t.xpath('string(w:tblPr/w:tblBorders/w:'+k+'/ @w:val)',namespaces=WNS)
        for edge in ['top','bottom']:
            assert val(edge)=='single' and t.xpath('string(w:tblPr/w:tblBorders/w:'+edge+'/@w:sz)',namespaces=WNS)=='12'
        assert all(val(k)=='nil' for k in ['left','right','insideH','insideV'])
        assert set(t.xpath('w:tr[1]/w:tc/w:tcPr/w:tcBorders/w:bottom/@w:sz',namespaces=WNS))=={'6'}
        tables.append([[''.join(tc.xpath('.//w:t/text()',namespaces=WNS)) for tc in tr.xpath('w:tc',namespaces=WNS)] for tr in t.xpath('w:tr',namespaces=WNS)])
    return tables
def asnumbers(cell):return [float(n.replace(',','')) for n in re.findall(r'-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?',str(cell))]
def metrics_check():
    stats={};md=pd.DataFrame(s3['mortality']).query("model=='A' and engine in ['PE','Cox']")
    tables=s4['tables'];cs=pd.DataFrame(tables['step4a_competing_risk_decomp']).query("contrast=='total'")
    sens=pd.DataFrame(tables['step4d_sensitivity_stress_matrix']).query("contrast=='total'")
    for n in (1,2,3):
        p=next(pub.glob(f'Table{n}_*.xlsx'));wb=load_workbook(p,read_only=True,data_only=True);docs=docvals(p.with_suffix('.docx'))
        assert len(docs)==len(wb.worksheets);errors=[]
        def chk(cell,*truth):
            if all(pd.isna(y) for y in truth):assert cell=='—';return
            vals=asnumbers(cell);assert len(vals)==len(truth),(cell,truth)
            errors.extend(abs(x-y) for x,y in zip(vals,truth))
        for j,(ws,rows) in enumerate(zip(wb,docs)):
            excel=list(ws.values);assert [list(map(str,x)) for x in excel[1:-1]]==rows,(p.name,ws.title)
            data=rows[1:]
            if n==1:
                t=publication_baseline()[['H10','H7','C1'][j]];gs=t['group_N'];assert len(data)==len(t['rows'])
                for row,r in zip(data,t['rows']):
                    for i,g in enumerate(gs,1):
                        h=r[g];keys=('median','p25','p75') if 'median' in h else ('n','valid','pct');chk(row[i],*[float(f'{h[a]:.1f}') if a=='pct' or ('median' in h and r['variable']!='fi') else h[a] for a in keys])
                    chk(row[-2],r['max_pairwise_SMD'])
                    if row[-1]=='P < 0.001':assert 0<=r['p']<.001
                    else:chk(row[-1],r['p'])
            elif n==2:
                k=K[[0,1,2,2,3,3][j]];q=pick(md,k)
                for row,ds in zip(data,D,strict=True):
                    assert row[0]==names[ds];v=q[q.disease==ds].set_index('contrast');t=v.loc['total']
                    if ws.title.startswith('Directions'):
                        u,b=v.loc['shapley01'],v.loc['shapley10']
                        for i,r in [(1,u),(2,b)]:chk(row[i],r.estimate,r.lo,r.hi)
                        chk(row[3],t.estimate);chk(row[4],round(100*(1-abs(u.estimate+b.estimate)/(abs(u.estimate)+abs(b.estimate))),1))
                    else:
                        for i,y in enumerate([t.N,t.events,v.loc['beta_ref'].ratio,v.loc['beta_harm'].ratio],1):chk(row[i],y)
                        chk(row[5],t.ratio,t.ratio_lo,t.ratio_hi);
                        if abs(t.beta_reference)<.10:assert row[6]=='—†'
                        else:chk(row[6],round(t.beta_shift_pct,1))
                        e=v.loc['exclusion'];chk(row[7],e.ratio,e.ratio_lo,e.ratio_hi)
            elif j==0:
                for row in data:
                    k=K[cn.index(row[0])];o=O[on.index(row[1])];v=cs[(cs.cohort==k)&(cs.outcome==o)]
                    for idx,prefix in enumerate(['FG','CSevent','CSdeath'],2):
                        g=v.loc[v.engine.str.startswith(prefix),'ratio'];assert len(g)==8;chk(row[idx],*g.quantile([.5,.25,.75]))
            else:
                mapping={'Survey weights':'survey','Verified self-response':'self_only','Prospective cumulative reference':'cumulative','Adjustment set':'adjustment','Early baseline':'early_wave','Age interaction':'age','Sex interaction':'sex','Education interaction':'education','Age ≥45 years':'age45','FI ≥0.30':'fi30','Binary FI ≥0.25':'fibin'}
                for row in data:
                    test=mapping[row[0].split(' ·')[0]]
                    k=K[cn.index(row[1])] if row[1] in cn else ('hrs_w4' if '1998' in row[1] else 'hrs_w8')
                    v=pick(sens,k);v=v[(v.test==test)&(v.level==('interaction' if test in ['age','sex','education'] else 'all'))]
                    if test!='early_wave':v=v[v.model.map(adjustment)==row[2]]
                    assert len(v)==8;chk(row[3],v.N.min(),v.N.max());chk(row[4],*v.ratio.quantile([.5,.25,.75]));chk(row[5],(v.ratio>1).sum(),len(v))
        wb.close();assert max(errors)<=.001,(p.name,max(errors));stats[p.stem]={'checked_numeric_values':len(errors),'maximum_absolute_rounding_difference':float(max(errors)),'docx_xlsx_cells_identical':True}
    return stats
def wordpages():
    result={}
    for p in sorted(pub.glob('[A-Z]*.docx')):
        target=preview/(p.stem+'.pdf')
        if not target.exists() or target.stat().st_mtime<p.stat().st_mtime:
            with TemporaryDirectory(dir=preview) as profile:
                subprocess.run(['soffice','-env:UserInstallation='+Path(profile).as_uri(),'--headless','--convert-to','pdf','--outdir',str(preview),str(p)],check=True,capture_output=True)
        doc=pymupdf.open(target);tables=docvals(p);sizes=[];clipped=[]
        for j,page in enumerate(doc):
            assert len(page.get_text().strip())>10,(p,j)
            for b in page.get_text('dict')['blocks']:
                for l in b.get('lines',[]):
                    for s in l['spans']:
                        sizes.append(s['size'])
                        if not page.rect.contains(pymupdf.Rect(s['bbox'])):clipped.append((j+1,s['text']))
        assert not clipped,(p,clipped[:3])
        assert min(sizes)>=8.95,(p,min(sizes))
        result[p.stem]={'rendered_pages':len(doc),'tables':len(tables),'minimum_rendered_pt':min(sizes),'out_of_page_text':0}
    assert len(result)==5;return result
def dump(p,obj):
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n');t.replace(p)
def main():
    inputs=verify_inputs();f=figures();numbers=metrics_check();pages=wordpages()
    data={'source_digests_verified':inputs,'figures':f,'tables':numbers,'word_render':pages,'threshold_pt_warning':7.5,'warnings':[]}
    from step7_table_qc import numeric_snapshot
    snapshot=numeric_snapshot(pub)
    assert snapshot==js(root/'config/supplement_numeric_baseline.json'),"Supplement numerical content changed"
    data['supplement_numeric_readback']={'status':'PASS','locations':sum(v['cells'] for v in snapshot.values()),'mismatches':0,'reference':'SHA-verified pre-edit Word and Excel cells; workbook estimates retain their frozen source precision.'}
    dump(qcname,data)
    artifacts=[*(fig/(stem+'.'+e) for stem in f for e in ('pdf','svg','png')),*sorted(p for p in pub.iterdir() if visible(p) and p.suffix in ('.xlsx','.docx','.md')),qcname,*[root/'src'/n for n in ('13_make_main_figures.py','14_make_supp_figures.py','15_make_publication_tables.py','16_step5_visual_qc.py','step5_common.py','step5_supplement.py')]]
    assert len(artifacts)==35 and all(p.exists() and visible(p) for p in artifacts)
    total=sum(r['checked_numeric_values'] for r in numbers.values());err=max(r['maximum_absolute_rounding_difference'] for r in numbers.values())
    lines=['# Gate 5 出版图表验收报告','','## 质检摘要','',f'6 张图均为 180 mm 宽。PDF 和 SVG 保留矢量元素与可编辑文本，PNG 为 600 DPI。SVG 文本中科学计数法字符串为 0 个，最小字号为 {min(r["minimum_pt"] for r in f.values()):g} pt。已逐页检查矢量文字边界。','',f'主表 1–3 在 DOCX 与 XLSX 中的所有表头和数据单元格一致。按锁定指标独立核对 {total:,} 个数值，最大绝对舍入差 {err:.6f}。五份 Word 文件共 {sum(r["rendered_pages"] for r in pages.values())} 页，已渲染并核验正文、三线表和页边界。','','Figure 1B 使用 Gate 1 全年龄基线受访者的八病标志统计；A 和 C 使用 Gate 2 的主分析队列。按实际队列对应关系呈现早死与存活比例。表 1 按冻结底表更新 28 项衰弱指数。数值审计按指定显示精度比较，一位小数栏的原始舍入差可达 0.05。','','Figure 4C 将模拟作为机制概念验证。DGM 改变后的方向按各锚点实测呈现。Figure S2 与 Table 3 单列 CHARLS 延长窗的代理状态缺失与有效人数。','','## 文件清单','']
    for p in [*artifacts,report,manifest]:
        import os
        lines.append(f'- [{p.name}]({os.path.relpath(p,report.parent)})')
    report.write_text('\n'.join(lines)+'\n')
    hashes={str(p.relative_to(root)):sha(p) for p in [*artifacts,report]};dump(manifest,hashes)
    assert all(visible(Path(k)) and sha(root/k)==v for k,v in js(manifest).items())
    print(report.read_text(),flush=True);print(f'Gate 5 SHA-256: {len(hashes)} / {len(hashes)}')
if __name__=='__main__':main()

