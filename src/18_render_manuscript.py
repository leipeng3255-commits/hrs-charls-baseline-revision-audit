"""Generate submission files exclusively from frozen statistics and verify the written products."""
import hashlib,os,platform,stat,sys,time,subprocess,tempfile
from importlib.metadata import version
from xml.etree import ElementTree
from zipfile import ZipFile
import step8_citations as refstyle
import pymupdf
from docx import Document
from step6_documents import *
from step6_evidence import evidence,js,audit,out,load_workbook,names,D,cn
def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def dump(path,data):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    tmp.replace(path)
def visible(p):
    return p.is_file() and not any(s.startswith('.') or s=='__pycache__' for s in p.relative_to(root).parts) and p.suffix!='.pyc'

def compare_tables(ev):
    checks=[]
    def compare(key,text,locator):
        assert text==ev[key]['text'],(key,text,ev[key],locator)
        checks.append(dict(key=key,cell=locator,rendered=text))
    def book(i):return load_workbook(next(pub.glob(f'Table{i}*.xlsx')),read_only=True,data_only=True)
    withbook=book(1)
    for sheet,tag in zip(withbook,'hwc'):
        row=list(sheet.values)[1]
        total=sum(int(x.replace(',','')) for c in row if c for x in re.findall(r'N=([\d,]+)',str(c)))
        compare(tag+'N',f'{total:,}',sheet.title+' group headers')
    withbook.close()
    b=book(2)
    for sheet,tag in zip(['HRS 2010','HRS 2004','China official','China extended'],'hwce'):
        for i,row in enumerate(b[sheet].values,1):
            for ds in D:
                if names[ds]!=row[0]:continue
                for z,col in [('ref',3),('harm',4)]:compare(tag+ds+z,row[col],f'{sheet}/{i}/{col+1}')
                for z,v in zip(['r','lo','hi'],re.findall(r'[\d.]+',row[5])):compare(tag+ds+z,v,f'{sheet}/F{i}')
    for sheet,tag in [('HRS 2010','h'),('HRS 2004','w')]:
        shared_names={names[d] for d in D}
        ratios=[float(row[5].split()[0]) for row in b[sheet].values if row[0] in shared_names]
        assert len(ratios)==len(shared_names)
        compare(tag+'MinRHR',format(min(ratios),'.3f'),sheet+'/shared diseases/minimum')
        compare(tag+'MaxRHR',format(max(ratios),'.3f'),sheet+'/shared diseases/maximum')
    for sheet,tag in [('Directions 2','c'),('Directions 3','e')]:
        for i,row in enumerate(b[sheet].values,1):
            for ds in D:
                if names[ds]!=row[0]:continue
                for z,col in [('up',1),('dn',2),('can',4)]:
                    compare(tag+ds+z,str(row[col]).split(' ')[0],f'{sheet}/{i}/{col+1}')
    for ds in ['heart','hibp']:
        row=next(r for r in b['Directions 2'].values if r[0]==names[ds])
        compare('c'+ds+'can_pct',str(row[4])+'%','Table 2/cancellation/'+ds)
    b.close()
    b=book(3)
    for i,row in enumerate(b['B3'].values,1):
        if row[0] in ('FI ≥0.30','Binary FI ≥0.25') and row[1] in cn[:3]:
            tag='hwc'[cn.index(row[1])]
            compare(tag+('fi30' if row[0]=='FI ≥0.30' else 'fibin'),row[4].split(' ')[0],f'Table3 D/E{i}')
    assert any(x['cell'].startswith('Table3') for x in checks)
    b.close()
    figure=out/'figures/FigureS2_sensitivity_and_bug_forensics.svg'
    labels=[''.join(node.itertext()) for node in ElementTree.parse(figure).iter('{http://www.w3.org/2000/svg}text')]
    pattern=r'W5/W6 proxy status unknown for (\d+\.\d%) / (\d+\.\d%) of live interviews'
    matches=[match for label in labels for match in re.finditer(pattern,label)]
    assert len(matches)==1,figure
    for wave,shown in zip(('5','6'),matches[0].groups()):
        compare('proxy'+wave+'_pct',shown,'Figure S2A/proxy status unknown/W'+wave)
    return checks

def ancillary(reg):
    s=(templates/'disclosure.md.in').read_text()
    if meta.get("zenodo_doi"):
        s=s.replace("Sincerely,",meta["code_availability"]+"\n\nSincerely,")
    seen=[]
    def subst(m):
        k=m[1]
        if k=='correspondence':return '\n\n'.join(contacts)
        if k not in reg:return meta[k]
        seen.append((k,reg[k]['text']));return reg[k]['text']
    f=dest/'Gateway_Dissemination_Bug_Note.md';f.write_text(re.sub(r'{{(\w+)}}',subst,s))
    for k,t in seen:assert t in f.read_text(),k
    env=js(audit/'env_check.json')
    rversions=subprocess.check_output(['Rscript','--vanilla','-e','for (p in c("survival","mice","data.table","Rcpp","jsonlite")) cat(p,as.character(packageVersion(p)),"\\n")'],text=True).strip()
    deps=['numpy','scipy','pandas','pyarrow','openpyxl','matplotlib','python-docx','pymupdf']
    info=f'Python {platform.python_version()}. '+', '.join(n+' '+version(n) for n in deps)+'.\n\n'+env['R'][0].strip()+'\n\n'+'; '.join(rversions.splitlines())+'.'
    (dest/'README_ZENODO.md').write_text((templates/'README.md.in').read_text().replace('{{code_availability}}',meta['code_availability']).replace('{{environment}}',info).replace('{{title}}',meta['title']))
    return seen

def preview():
    folder=root/'data_cache/step6_preview';folder.mkdir(exist_ok=True)
    files=sorted(p for p in dest.rglob('*.docx') if visible(p))
    with tempfile.TemporaryDirectory(dir=folder) as profile:
        subprocess.run(['soffice','-env:UserInstallation='+Path(profile).as_uri(),'--headless','--convert-to','pdf','--outdir',str(folder),*[str(p) for p in files]],check=True,stdout=subprocess.DEVNULL)
    stats={}
    for p in files:
        pdf=folder/(p.stem+'.pdf')
        with pymupdf.open(pdf) as doc:
            for i,page in enumerate(doc):
                assert len(page.get_text().strip())>8,(p,i)
                assert all(page.rect.contains(pymupdf.Rect(w[:4])) for w in page.get_text('words')),(p,i)
            stats[p.stem]=len(doc)
        with ZipFile(p) as z:
            assert z.testzip() is None
            if p.stem.startswith('Manuscript'):
                assert b'w:lnNumType' in z.read('word/document.xml')
                assert b'w:line="480"' in z.read('word/styles.xml')
                assert b'Times New Roman' in z.read('word/styles.xml')
    return stats

def audit_saved_articles(stats):
    expected={line.split('\t')[0] for line in (templates/'references.tsv').read_text().splitlines()}
    citations={}
    for stem,counts in stats.items():
        doc=Document(dest/(stem+'.docx'))
        lines=[p.text for p in doc.paragraphs]
        assert lines[0]==meta['title']
        body=lines[lines.index('Introduction')+1:lines.index('Declaration of artificial intelligence (AI) use')]
        md=(dest/(stem+'.md')).read_text()
        ordered,groups=refstyle.validate(dest/(stem+'.docx'),md,refstyle.records())
        assert len(ordered)==len(expected) and set(ordered)==expected
        msgs=lines[lines.index('Key Messages')+1:lines.index('Introduction')]
        assert len(msgs)==4 and all(msgs)
        assert sum('OpenAI Codex' in line for line in lines)==1
        box=lines[lines.index('Box 1. Practical checklist for prospective analyses of harmonized aging cohorts'):lines.index('Figure legends')]
        assert not re.search(r'\bx_(?:harm(?:_k)?|pre|raw|excl|prosp_cum)\b',' '.join(box))
        assert 'r{w}{cond}e' in ' '.join(box) and 'da007_*' in ' '.join(box)
        for front in (False,True):
            lo=lines.index('Abstract') if front else lines.index('Introduction')
            hi=next(i for i,v in enumerate(lines) if v.startswith('Keywords:')) if front else lines.index('Declaration of artificial intelligence (AI) use')
            measured=sum(words("".join(r.text for r in p.runs if not r.font.superscript)) for p in doc.paragraphs[lo+1:hi] if p.style.name=='Normal')
            assert measured==counts['Abstract' if front else 'Body'],(stem,front,measured)
        citations[stem]={'cited_keys':ordered,'orphan_keys':[],'superscript_groups':groups,'key_messages':len(msgs)}
    for f in (dest/'cover_letters').glob('Cover_Letter_*.docx'):
        text='\n'.join(p.text for p in Document(f).paragraphs)
        assert meta['title'] in text
        if f.stem=='Cover_Letter_IJE':
            counts=stats['Manuscript_Main_IJE']
            assert f"{counts['Abstract']} words" in text and f"{counts['Body']:,} words" in text
    assert (dest/'README_ZENODO.md').read_text().splitlines()[0]=='# '+meta['title']
    return citations

def main(manuscript_only=False):
    dest.mkdir(exist_ok=True);(dest/'cover_letters').mkdir(exist_ok=True)
    m5=js(audit/'step5_manifest_sha256.json')
    for name,digest in m5.items():assert sha(root/name)==digest,(name,'Rebuild the publication cache first')
    if manuscript_only:
        previous=js(audit/'final_release_manifest_sha256.json')
        inputs=[audit/'step1_audit_metrics.json',audit/'file_inventory.json',root/'config/codebook_locked.json',*[out/f'step{i}_metrics.json' for i in (2,3,4)]]
        for p in inputs:assert sha(p)==previous[str(p.relative_to(root))],p
    reg=evidence();stats={};events={}
    for expanded,stem in [(False,'Manuscript_Main_IJE'),(True,'Manuscript_Expanded_Review')]:
        stats[stem],events[stem]=article(reg,expanded)
    events.update(letters(reg,stats['Manuscript_Main_IJE']))
    refstyle.export(refstyle.records(),dest)
    if not manuscript_only:
        checklist()
    standalone_box()
    disclosure=ancillary(reg);cross=compare_tables(reg)
    citations=audit_saved_articles(stats)
    pages=preview();qc=js(audit/'step5_visual_qc.json');smoke=js(audit/'synthetic_smoke_test.json')
    assert smoke['status']=='PASS' and smoke['elapsed_seconds']<30
    assert len(qc['figures'])==6 and all(z['minimum_pt']>=8 and not any(z[k] for k in ['out_of_page_text','scientific_notation_strings','colliding_text_pairs']) for z in qc['figures'].values())
    assert all(t['docx_xlsx_cells_identical'] and t['maximum_absolute_rounding_difference']<=.001 for t in qc['tables'].values())
    keys={e['key'] for lst in events.values() for e in lst}
    rawdiff={}
    percent_errors={}
    for k in keys:
        item=reg[k]
        shown=item['text'].replace(',','')
        if item['format']=='.1%':
            assert re.fullmatch(r'\d+\.\d%',shown), (k,shown)
            percent=float(shown[:-1])
            percent_errors[k]=abs(percent-100*item['value'])
            assert percent_errors[k]<=0.05+1e-12, (k,percent_errors[k])
            rawdiff[k]=abs(percent/100-item['value'])
        else:
            rawdiff[k]=abs(float(shown)-item['value'])
    expected_rates={c+group+'Rate' for c in 'hwc' for group in ('early','survivor')}
    assert set(percent_errors)==expected_rates|{'chibpcan_pct','cheartcan_pct','proxy5_pct','proxy6_pct'}
    assert max(rawdiff.values())<=.001,rawdiff
    ma='Manuscript_Main_IJE';ex='Manuscript_Expanded_Review';main=stats[ma];expanded=stats[ex]
    checks={'status':'PASS','mismatches':0,'orphan_reference_count':0,'article_citation_audit':citations,'word_counts':stats,'word_count_rule':'Text tokens with internal hyphens or apostrophes count once; headings, reference keys, legends, checklist, title page and declarations excluded from abstract/body.', 'word_preview_pages':pages,'serialized_injections':events,'injection_counts':{k:len(v) for k,v in events.items()},'release_specific_disclosure_fields':disclosure,'evidence_used':{k:reg[k] for k in sorted(keys)},'table_cell_cross_checks':cross,'publication_table_readback':qc['tables'],'maximum_display_normalized_difference':0,'raw_rounding_difference_by_key':rawdiff,'maximum_raw_rounding_difference':max(rawdiff.values()),'percentage_rounding_difference_in_percentage_points':percent_errors,'percentage_rounding_rule':'Compare the full one-decimal percentage string with the table or figure. Raw differences use the source proportion scale; percentage-point differences are recorded separately.','non_result_numbers':'Release calendar years, figure/table/checklist indices, variable syntax, field codes, cited publication years and title-page word counts are structural. Box 1 uses the reader-facing manuscript checklist template; it contains coding examples and no effect estimates.'}
    number=audit/'manuscript_number_audit.json';dump(number,checks)
    report=out/'step6_final_delivery_report.md'
    manifest=audit/'final_release_manifest_sha256.json'
    tree=sorted(str(p.relative_to(dest)) for p in dest.rglob('*') if visible(p))
    sumchecks=sum(t['checked_numeric_values'] for t in qc['tables'].values())
    elapsed=time.time()-float(os.environ['STEP6_CACHE_START']) if 'STEP6_CACHE_START' in os.environ else None
    notes=['# Step 6 收官交付报告','','## 6A 图表定稿','','| 核验项 | 结果 |','|---|---|','| Figure 1B | 轴标题、图例和脚注分行留白 |','| Figure 1C | 标明后续访谈次数和自答／代答切换调整 |','| Figure 2B | 已使用 Dyslipidemia (official) 和 Dyslipidemia (corrected) |','| Figure 4C2 | 增大四图间距，白色中心 1.00，刻度 0.85 至 1.10 |','| Figure S2A | 左侧累计病史标签落在页内 |','| Table 1 | 三组锚点均从冻结基线底表重取 28 项非疾病衰弱指数，更新分组标题、阈值及显示精度 |','| Table 2、3 及补表 | 近零分母的相对对数变化标为 —†，百分比按一位小数，子表编号及调整集名称已统一 |','',f'6 张图的可编辑文字最小 8 pt，无科学计数法、越界或检测到的文字碰撞。主表 Word 与 Excel 单元格一致，已按规定显示精度复核 {sumchecks:,} 个数值。','','## 6B 复现与测试','',f"合成数据冒烟测试 {smoke['status']}，总耗时 {smoke['elapsed_seconds']:.2f} 秒。两种估计引擎均完成拟合、配对家庭方差、Shapley 闭合及 CSV 回读。最大闭合误差 {max(float(v['closure_error']) for v in smoke['verified']):.3g}。",'','完整真实数据模式已提供；本次只运行合成验证及缓存渲染。原始数据和 Step 1–4 模型未重算。','','## 6C 投稿材料与数字一致性','',f"IJE 主稿摘要 {main['Abstract']} 词，正文 {main['Body']:,} 词，4 条 Key Messages。扩展审阅稿摘要 {expanded['Abstract']} 词，正文 {expanded['Body']:,} 词，4 条 Key Messages，分节词数分别为 "+' / '.join(str(expanded[h]) for h in ['Introduction','Methods','Results','Discussion'])+'。',f"主稿有 {len(events[ma])} 处研究数字注入，包含摘要、正文、要点和图注。正文、Word 与 Markdown 的注入值逐项回读；图表重叠指标独立核对 {len(cross)} 项，显示不匹配 0。两稿正文的每条文末参考文献均有实际引文，孤儿文献 0 条。Box 1 使用官方字段模式及通用术语。",f"按指定显示精度，稿件注入值与来源格式化值之差为 0。对未舍入原数，文稿最大数值差为 {max(rawdiff.values()):.6f}。正文和图注以一位小数百分比呈现抵消率及代理状态缺失率，与 Table 2、Figure S2A 的显示值逐项一致。百分比换回原始比例后参与 ≤0.001 的误差校验，显示舍入误差另以百分点记录。",'','引文已编号；仓库发布状态见当次发布回执。Gateway 函为待审草稿。','']
    if elapsed is not None:notes+=['缓存复现从入口至完成文稿及质检约 '+f'{elapsed:.1f} 秒；终端另计全程。','']
    notes+=['## 投稿目录','', '~~~~text','manuscript/',*[('  cover_letters/' if item=='cover_letters' else '    '+item.split('/')[-1] if '/' in item else '  '+item) for item in sorted(tree+['cover_letters'])],'~~~~','','最终发布清单位于 01_audit/final_release_manifest_sha256.json。清单排除自身、系统侧车文件与大型受限工作副本。各阶段清单保留原始与中间文件的哈希引用。']
    report.write_text('\n'.join(notes)+'\n')
    bundle=out/'Step6_Submission_Review.zip'
    members=[report,number,*[dest/item for item in tree],*sorted(p for p in (out/'figures').glob('Figure*') if p.suffix in ('.pdf','.png')),*sorted(p for p in pub.iterdir() if visible(p) and not p.name.startswith('Box1_')),*sorted(p for p in (root/'tools/extract_prospective_baseline').iterdir() if visible(p))]
    temp=bundle.with_suffix('.tmp')
    from zipfile import ZIP_DEFLATED
    with ZipFile(temp,'w',compression=ZIP_DEFLATED) as z:
        for p in members:z.write(p,str(p.relative_to(root)))
    with ZipFile(temp) as z:
        assert z.testzip() is None and len(z.namelist())==len(members)
        for p in members:assert hashlib.sha256(z.read(str(p.relative_to(root)))).hexdigest()==sha(p)
    temp.replace(bundle)
    files={root/'run_all.sh',root/'AGENTS.md'}
    for folder in [root/'src',root/'tests',root/'tools',root/'config',out,dest,audit]:
        files.update(p for p in folder.rglob('*') if visible(p) and p!=manifest)
    hashes={str(p.relative_to(root)):sha(p) for p in sorted(files)}
    assert all(any(k.startswith(f'src/{i:02d}_') for k in hashes) for i in range(1,19))
    # macOS maps the user-immutable bit to the read-only attribute on this volume.
    # Only an explicit release replay replaces the manifest, via a complete temporary file.
    dump(manifest,hashes)

    assert all(sha(root/k)==v for k,v in js(manifest).items())
    print(report.read_text(),flush=True);print('SHA-256 verified:',len(hashes))
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--from-cache',action='store_true',help='Polish manuscripts using the verified existing publication cache')
    main(parser.parse_args().from_cache)

