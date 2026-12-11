"""Step 1 only. macOS runtime: Python 3.13, pyreadstat, pandas, PyMuPDF, rarfile."""
import csv
import hashlib
import importlib.metadata
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT/'00_isolated_raw'
OUT = ROOT/'01_audit'

H = RAW/'hrs/randhrs1992_2022v1.dta'
C = RAW/'h_charls/H_CHARLS_D_Data.dta'
E = RAW/'h_charls/H_CHARLS_EOL_a.dta'
DO = RAW/'h_charls/H_CHARLS_D_do_file.do'
D = ['hibp','diab','cancr','lung','heart','strok','psych','arthr']
ITEMS = dict(zip(['hibp','dyslip','diab','cancr','lung','liver','heart','strok','kidney','digest','psych','memry','arthr','asthma'],range(1,15)))
MEM = ['memry','alzhe','demen']
def write(path, text):
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
        f.write(text)
    os.replace(f.name,path)
def dump(path,obj):
    write(path,json.dumps(obj,ensure_ascii=False,indent=1,allow_nan=False,default=lambda x:x.item())+'\n')
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(*args):
    return subprocess.check_output(list(map(str,args)),text=True,errors='replace')
from portable_sources import stage_one as stage

def environment():
    rp='c("survival","cmprsk","mice","nlme","survey","brglm2","nnet","data.table","writexl")'
    rexpr='cat(R.version.string,"\\n"); for (p in '+rp+') cat(p,if(requireNamespace(p,quietly=TRUE)) as.character(packageVersion(p)) else "missing","\\n")'
    env={'python':sys.version,'executable':sys.executable,'R':run('Rscript','--vanilla','-e',rexpr).splitlines(),'packages':{}}
    for name in ['pyreadstat','pandas','pyarrow','statsmodels','scipy','openpyxl','pypdf','PyMuPDF','pdfplumber','rarfile']:
        try:env['packages'][name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:env['packages'][name]=None
    scientific=Path(sys.executable)
    if scientific.exists():
        inspect="import sys,json,importlib.metadata as m; ds={d.metadata['Name'].lower():d.version for d in m.distributions() if d.metadata['Name']}; print(json.dumps({'python':sys.version,'executable':sys.executable,'packages':{k:ds.get(k.lower()) for k in sys.argv[1:]}}))"
        env['existing_scientific_python']=json.loads(run(scientific,'-B','-c',inspect,*env['packages']))
    dump(OUT/'env_check.json',env)

def forensics():
    lines=DO.read_text(encoding='utf-8-sig',errors='strict').splitlines()
    findings=['# Harmonized CHARLS D 构建取证',
       '版本和输入见 L5–95。常规波为 2011、2013、2015、2018，另用 2014 生命历程；W5/W6 没有进入该版。ID 构造见 L807–814。',
       'W1 的 14 个病种按 da007 题号建值，1→1、2→0，保留拒答与不知道。W2 对预载阴性被否认的旧 0 可回填 1，对预载阳性被否认的旧 1 可改 0（高血压 L6543–6560）。W3 对 W1 和 W2 分别执行条件更新（L8428–8442）。W4 的否认题变化，高血压以 da010_w2_2_1_=99 为触发，对 W1–W3 的旧阳性置 0（L10403–10424）。逐病种条件以下列代码为准。',
       '基线 f=5/6 只在此前 f=0 时写入；后续 e 再变动时 f 未必重置，故以原始 W1 与最终 e 的配对差值计净改写，另列 f。上述回写条件针对旧值 0/1，不直接改写缺失值。L58、1651–1652 是原始 W2 Exit 合并入口；死亡日期使用 Exit 与另行发布的 H_CHARLS_EOL_a 参与慢病回填是两个问题。慢病构建块的操作数来自常规健康问卷、预载及前波值，没有调用该 EOL 发布文件。',
       f'源码 SHA-256 `{digest(DO)}`。以下保留发布文件的原行号及完整慢病块。']
    for a,b in [(5,100),(802,815),(1648,1654),(4177,4183),(4826,5037),(6525,7029),(8394,9086),(10382,10990)]:
        findings.append('~~~~stata\n'+'\n'.join(f'{i:05d}  {lines[i-1]}' for i in range(a,b+1))+'\n~~~~')
    write(OUT/'charls_do_forensics.md','\n\n'.join(findings)+'\n')
    p=H.with_suffix('.pdf')
    sections=['# RAND HRS 1992–2022 V1 机制取证',f'本地外层官方说明 PDF，SHA-256 `{digest(p)}`。页码为 PDF 物理页，从 1 起算。',
              '§2.1.4 与第 395–397 页说明无后缀列的题干依赖于预载、代理人与是否首访。可作为截止当波可见的编码回答，不能等同于逐字原答或统一的“曾经患病”。第 438–439 页说明后波争议可回写所有先前阳性的 ever 值；f=6 是对旧波阳性改阴性的标注。f=1 指本波接受预载/既往资料冲突，不能当作后波回写旧阴性为阳性。第 438 页及 DTA 字典还列出 f=5 的缺失→否。']
    pages=[17,395,396,397,438,439,461,462,484]
    try:
        import pymupdf
    except ImportError:
        py=Path(sys.executable)
        extract="import sys,json,pymupdf; doc=pymupdf.open(sys.argv[1]); print(json.dumps([doc[int(n)-1].get_text() for n in sys.argv[2:]]))"
        contents=json.loads(run(py,'-B','-c',extract,p,*pages))
    else:
        with pymupdf.open(p) as doc:contents=[doc[n-1].get_text() for n in pages]
    for n,content in zip(pages,contents):
        sections.append(f'## 第 {n} 页\n\n'+content)
    write(OUT/'hrs_pdf_forensics.md','\n\n'.join(sections))

def metadata(p):
    import pyreadstat
    return pyreadstat.read_dta(p,metadataonly=True,user_missing=True)[1]

def map_fields(m):
    groups={
       'ID':r'^(id|id_w1|householdid|hhidpn|hhid|pn|communityid)$',
       'mortality_interview':r'^(?:ra(?:dyear|dmonth|xyear|xmonth)|r(?:exit|ep?exit)|inw\d|r\d+(?:iwstat|iwend[ym]|iwy|iwm|pexit))',
       'proxy':r'proxy', 'function_frailty':r'\badl|iadl|dress|bath|toilet|walking|walk speed|gait|grip|cesd|depres|self.report of health|shlt|pain|sleep|body mass|\bbmi|cognit|recall|imrc|dlrc|serial 7',
       'demographics_weights':r'age in years|age \(years\)|gender|sex of|educat|marital|race|urban|rural|strat|\bpsu|weight|sampling unit|sampling cluster'}
    names=m.column_names_to_labels
    out={k:{} for k in groups}
    mat={}
    for k,v in names.items():
        for group,pat in groups.items():
            if re.search(pat,k if group in ['ID','mortality_interview'] else k+' '+str(v),re.I):
                out[group][k]=v
        hit=re.fullmatch(r'r(\d+)('+'|'.join(sorted(set(ITEMS)|set(MEM)|{'stomach'}))+r')(e2|e|f|q|d|s)?',k.lower())
        if hit:mat.setdefault(hit[2],{}).setdefault(hit[1],{})[k]=v
    out['diseases']=mat
    return {'n':m.number_rows,'p':m.number_columns,**out}

def selected(p,m,cols,idcol):
    import pyreadstat
    use=[k for k in dict.fromkeys([idcol,*cols]) if k in m.column_names]
    import pandas as pd
    # ReadStat's dictionary output preserves both None and letter-tagged missing codes.
    cols,_=pyreadstat.read_dta(p,usecols=use,user_missing=True,apply_value_formats=False,
                              disable_datetime_conversion=True,output_format="dict")
    x=pd.DataFrame(cols)
    assert x[idcol].notna().all() and x[idcol].is_unique, f'nonunique {p.name} {idcol}'
    return x.set_index(idcol)

def canon(x):
    """Printable Stata codes. Structural absence (NA column) is handled separately."""
    import pandas as pd
    if pd.isna(x):return '.'
    if isinstance(x,str):return '.'+x if len(x)==1 and x.isalpha() else x
    return str(int(x)) if float(x).is_integer() else str(x)

def codecol(s):
    import numpy as np
    from pandas import factorize
    ix,vals=factorize(s)
    lookup=[-(ord(v.lower())-96) if isinstance(v,str) else int(v) for v in vals]
    return np.asarray(lookup+[-99],dtype='int16')[ix]

def decode(v):
    if v==-99:return '.'
    return '.'+chr(96-int(v)) if v<0 else str(int(v))

def xt(*columns):
    """Lossless sparse contingency table; compact integer keys before counting."""
    import numpy as np
    if not len(columns[0]):return {}
    packed=np.zeros(len(columns[0]),dtype=np.int64)
    for col in columns:packed=packed*128+(col.astype(np.int64)+99)
    values,counts=np.unique(packed,return_counts=True)
    out={}
    for val,n in zip(values.tolist(),counts.tolist()):
        cells=[]
        for _ in columns:cells.append(decode(val%128-99));val//=128
        out['|'.join(reversed(cells))]=n
    return out

def load_frames():
    import pandas as pd
    paths={'HRS':H,'CHARLS':C,'EOL':E,'health2011':RAW/'charls2011/health_status_and_functioning.dta','demographics2011':RAW/'charls2011/demographic_background.dta'}
    metas={k:metadata(p) for k,p in paths.items()}
    mapping={k:map_fields(m) for k,m in metas.items()}
    dump(ROOT/'config/var_map_draft.json',mapping)
    data={}
    for k,N,ds in [('HRS',16,D+MEM),('CHARLS',4,list(ITEMS))]:
        base=['radyear','radmonth']
        for t in range(1,N+1):
            base += [f'inw{t}',*[f'r{t}{s}' for s in ('proxy','iwstat','iwendy','iwendm','iwy','iwm','agey_e','agey')]]
            base += [f'r{t}{d}{s}' for d in ds for s in ('','e','f')]
        data[k]=selected(paths[k],metas[k],base,'hhidpn' if k=='HRS' else 'ID')
    data['EOL']=selected(E,metas['EOL'],['raxyear','raxmonth'],'ID')
    for k in ['health2011','demographics2011']:
        x=selected(paths[k],metas[k],['householdID','proxy']+([f'da007_{j}_' for j in ITEMS.values()] if k=='health2011' else []),'ID')
        assert x.index.str.fullmatch(r'\d{11}').all() and (x.householdID==x.index.str[:9]).all()
        x.index=x.index.str[:9]+'0'+x.index.str[-2:]
        assert x.index.is_unique
        data[k]=x
    return data,metas,mapping

def n(mask):return int(mask.sum())
def rate(a,b):return round(100*a/b,4) if b else None
def contrasts(p,e,mask):
    import numpy as np
    ok=mask & np.isin(p,[0,1]) & np.isin(e,[0,1])
    neg=n(ok & (p==0));pos=n(ok & (p==1))
    up=n(ok & (p==0)&(e==1));down=n(ok & (p==1)&(e==0))
    return dict(N=n(mask),prospective_yes=n(mask&(p==1)),revised_yes=n(mask&(e==1)),
                matched_negative=neg,matched_positive=pos,up=up,down=down,
                up_pct=rate(up,neg),down_pct=rate(down,pos),net_change_pct=rate(up+down,neg+pos),
                missing_to_binary=n(mask&(p<0)&np.isin(e,[0,1])))

def audited_codes(x):
    return {k:codecol(x[k]) for k in x if re.fullmatch(r'r\d+(?:'+'|'.join(set(ITEMS)|set(MEM))+r')(?:e|f)?',k)}

def timing(k,x,t,N,eol):
    import numpy as np
    import pandas as pd
    idx=x.index
    def num(col):return pd.to_numeric(x[col],errors='coerce')
    def ym(y,m):
        return (12*y+m).where(y.between(1900,2035)&m.between(1,12))
    def when(w):
        return ym(num(f'r{w}iwendy'),num(f'r{w}iwendm')) if k=='HRS' else ym(num(f'r{w}iwy'),num(f'r{w}iwm'))
    start=when(t)
    end_wave=when(N).max()
    dy=num('radyear');dm=num('radmonth')
    if k=='CHARLS':
        ey=pd.to_numeric(eol.raxyear.reindex(idx),errors='coerce')
        em=pd.to_numeric(eol.raxmonth.reindex(idx),errors='coerce')
        conflict=(dy.notna()&ey.notna()&dy.ne(ey))|(dy.eq(ey)&dm.notna()&em.notna()&dm.ne(em))
        dm=dm.combine_first(em.where(dy.isna()|dy.eq(ey))).mask(conflict)
        dy=dy.combine_first(ey).mask(conflict)
    dd=ym(dy,dm)
    respond=x[f'inw{t}'].eq(1)
    risk=respond & ~num(f'r{t}iwstat').eq(3) & ~(dd<start)
    death_status=pd.Series(False,index=idx)
    contacts=[]
    nw=pd.Series(0,index=idx)
    for w in range(t,N+1):
        st=num(f'r{w}iwstat')
        death_status |= st.isin([2,3,5,6])
        # Only dates of interviews with living respondents give exact live contact.
        alive=x[f'inw{w}'].eq(1)&st.isin([1,2])
        contacts.append(when(w).where(alive))
        if w>t:nw+=alive.astype(int)
    last=pd.concat(contacts,axis=1).max(axis=1)
    death_by_date=dd.between(start,end_wave)
    year_only=dy.gt((start-1)//12)&dy.lt((end_wave-1)//12)&dd.isna()
    died=death_status | death_by_date | year_only
    after_cut=dd.gt(end_wave)
    died &= ~after_cut
    endpoint=last.where(~died,dd)
    duration=(endpoint-start).where(risk & endpoint.ge(start)&endpoint.le(end_wave))
    delta=dd-start
    early=risk & died & delta.between(0,24)
    later=risk & ((died & delta.gt(24))|((last-start).gt(24) & ~early))
    assert not (early&later).any()
    age=num(f'r{t}agey_e' if k=='HRS' else f'r{t}agey')
    summary=dict(respondents=n(respond),age50=n(respond&age.ge(50)),age45=n(respond&age.ge(45)),age_missing=n(respond&age.isna()),
                 baseline_risk_set=n(risk),deaths=n(risk&died),death_pct=rate(n(risk&died),n(risk)),
                 date_missing_among_deaths=n(risk&died&dd.isna()),followup_n=int(duration.count()),followup_median_years=round(float(duration.median()/12),3),
                 available_future_waves=N-t,observed_future_wave_counts={str(i):int(v) for i,v in nw[risk].value_counts().sort_index().items()},
                 early_deaths=n(early),survived_gt24m=n(later),unknown_24m=n(risk&~early&~later),
                 end_wave_month=f'{int((end_wave-1)//12)}-{int((end_wave-1)%12+1):02d}')
    return summary,risk.to_numpy(),early.to_numpy(),later.to_numpy()

def forward_ever(codes,d,t,size):
    """Observable history up to T0, not a reconstructed vintage of the RAND file."""
    import numpy as np
    out=np.full(size,-99,dtype='int16')
    for w in range(1,t+1):
        a=codes.get(f'r{w}{d}')
        if a is None:continue
        # Only explicit negative evidence establishes a negative observed history.
        negative=np.isin(a,[0,4]) | ((a==7) if d=='alzhe' else False)
        out[(out<0)&negative]=0
        yes=np.isin(a,[1,3,-25]) # .y verified prior positive via preload
        if d=='strok':yes |= a==2
        if d=='heart' and w==4:yes |= a==6 # prior heart disease / no new report
        if d=='demen' and f'r{w}alzhe' in codes:yes |= (a==-19)&(codes[f'r{w}alzhe']==1)
        out[yes]=1
    return out

def audit_data(data,metas):
    import numpy as np
    import pandas as pd
    metrics={'definitions':{},'matching':{},'flags':{},'flag_labels':{},'raw_labels':{},'hrs_cross':{},'charls_cross':{},'T0':{},'traces':{}}
    health=data['health2011'];demo=data['demographics2011']
    c=data['CHARLS'];base=c.index[c.inw1.eq(1)]
    for label,x in [('health',health),('demography',demo)]:
        joined=base.intersection(x.index)
        assert len(joined)==len(x) and len(joined)/len(base)>.99
        metrics['matching'][label]=dict(raw=len(x),harm_w1=len(base),matched=len(joined),raw_to_harm_pct=rate(len(joined),len(x)),harm_to_raw_pct=rate(len(joined),len(base)))
    for k,N,ds,baselines in [('HRS',16,D+MEM,[4,7,8,10]),('CHARLS',4,list(ITEMS),[1])]:
        x=data[k]; codes=audited_codes(x);size=len(x)
        none=np.full(size,-99,dtype='int16')
        times={}
        for t in baselines:
            label=f'{k}_W{t}'
            summary,*masks=timing(k,x,t,N,data['EOL'])
            metrics['T0'][label]={'population':summary,'disease':{}}
            times[t]=masks
        metrics['flags'][k]={};metrics['flag_labels'][k]={};metrics['raw_labels'][k]={}
        samples=[]
        proxy={w:(codecol(x[f'r{w}proxy']) if f'r{w}proxy' in x else (codecol(health.proxy.reindex(x.index)) if w==1 and k=='CHARLS' else none)) for w in range(1,N+1)}
        changed_proxy=np.zeros(size,dtype=bool); prev=np.full(size,-99)
        for a in proxy.values():
            valid=np.isin(a,[0,1,2,3]);changed_proxy|=valid&(prev>=0)&((prev==0)!=(a==0));prev[valid]=a[valid]
        rng=np.random.default_rng(20261211)
        for d in ds:
            if k=='CHARLS':
                raw=codecol(health[f'da007_{ITEMS[d]}_'].reindex(x.index));p=raw.copy()
                assert set(np.unique(raw)).issubset(set(range(-26,0))|{-99,1,2})
                p[raw==2]=0
                raw_sample=x.index.isin(health.index)&x.inw1.eq(1).to_numpy()
            for t in range(1,N+1):
                nm=f'r{t}{d}';f=codes.get(nm+'f',none);e=codes.get(nm+'e')
                if e is None:
                    if t in baselines:metrics['T0'][f'{k}_W{t}']['disease'][d]={'available':False}
                    continue
                raw_now=codes.get(nm,none)
                if nm+'f' in codes:
                    metrics['flags'][k][nm+'f']=xt(f)
                    metrics['flag_labels'][k][nm+'f']={canon(i):v for i,v in metas[k].variable_value_labels.get(nm+'f',{}).items()}
                if k=='HRS' and nm in codes:
                    metrics['raw_labels'][k][nm]={canon(i):v for i,v in metas[k].variable_value_labels.get(nm,{}).items()}
                if k=='HRS' and d in D:
                    valid=np.isin(raw_now,[0,1]) & np.isin(e,[0,1])
                    mismatch=valid & (raw_now!=e)
                    rec={'all_raw_e_f':xt(raw_now,e,f),'paired_binary':n(valid),'unequal_binary':n(mismatch),'by_future_wave':{}}
                    for j in range(t+1,N+1):
                        later=codes[f'r{j}{d}f']
                        rec['by_future_wave'][str(j)]=xt(raw_now[mismatch],e[mismatch],f[mismatch],later[mismatch])
                        special=(raw_now!=e)&~mismatch
                        rec.setdefault('other_unequal_by_future_wave',{})[str(j)]=xt(raw_now[special],e[special],f[special],later[special])
                    # Current-wave dispute codes 3–5 in a future raw recode can mark a trigger;
                    # multiple interviews can qualify, so retain the full pattern.
                    changed=f==6
                    if changed.any():
                        bits=np.zeros(n(changed),dtype='int32')
                        for j in range(t+1,N+1):
                            bits |= np.isin(codes[f'r{j}{d}'][changed],[3,4,5]).astype('int32') << (j-1)
                        patterns,ct=np.unique(bits,return_counts=True)
                        rec['future_dispute_waves_for_backflag6']={','.join(str(j) for j in range(t+1,N+1) if int(b)&(1<<(j-1))) or 'none':int(c) for b,c in zip(patterns,ct)}
                    if mismatch.any():
                        series=[raw_now,e,f,*[codes[f'r{j}{d}f'] for j in range(t+1,N+1)]]
                        seq,counts=np.unique(np.column_stack([a[mismatch] for a in series]),axis=0,return_counts=True)
                        rec['binary_mismatch_joint_future_f']={'|'.join(map(decode,row)):int(ct) for row,ct in zip(seq,counts)}
                    metrics['hrs_cross'][nm]=rec
                    # Draw candidates for each stratum; choose distinct individuals below.
                    for kind,cond in [('down',(f==6)&(e==0)&(raw_now==1)),('up',(raw_now==0)&(e==1)&(f>0)&np.logical_or.reduce([codes[f'r{w}{d}f']==6 for w in range(1,17)])),('proxy',(f==6)&changed_proxy&(raw_now==1))]:
                        loc=np.flatnonzero(cond)
                        for pos in rng.choice(loc,min(12,len(loc)),replace=False):samples.append((kind,int(pos),d,t))
                if k=='CHARLS' and t==1:
                    flags=[codes[f'r{j}{d}f'] for j in range(1,5)]
                    # Preserve full joint distribution including missing raw question codes.
                    triples=np.stack([p[raw_sample],e[raw_sample],*[a[raw_sample] for a in flags]],axis=1)
                    vals,counts=np.unique(triples,axis=0,return_counts=True)
                    metrics['charls_cross'][d]={'matched':contrasts(p,e,raw_sample),'raw_absent_harm_w1':n(x.inw1.eq(1).to_numpy()&~raw_sample),
                        'joint_raw01_e_f1_f2_f3_f4':{'|'.join(map(decode,row)):int(cnt) for row,cnt in zip(vals,counts)}}
                    for kind,mask in [('up',(p==0)&(e==1)),('down',(p==1)&(e==0))]:
                        loc=np.flatnonzero(raw_sample&mask)
                        for pos in rng.choice(loc,min(24,len(loc)),replace=False):samples.append((kind,int(pos),d,t))
                if t not in baselines:continue
                risk,early,later=times[t]
                pred=forward_ever(codes,d,t,size) if k=='HRS' else p
                rec=contrasts(pred,e,risk)
                rec['available']=True
                if k=='HRS' and nm in codes:rec['same_wave_binary']=contrasts(raw_now,e,risk)
                flag_available=nm+'f' in codes
                back_defined=flag_available and (k=='CHARLS' or d in D)
                if k=='CHARLS':
                    verified=contrasts(p,e,risk & raw_sample)
                elif d in D:
                    # Release-documented inversion is a retrospective diagnostic only.
                    before=e.copy()
                    before[f==6]=1
                    before[f==5]=-99
                    verified=contrasts(before,e,risk & (f>=0))
                else:
                    verified=None
                rec['verified_backfill']=verified
                rec['nonzero_f']=n(risk&(f>0)) if flag_available else None
                rec['valid_f']=n(risk&(f>=0)) if flag_available else None
                rec['any_flag_pct']=rate(rec['nonzero_f'],rec['valid_f']) if flag_available else None
                for tag,mask in [('all',risk),('early',early),('survivor',later)]:
                    eligible=mask&np.isin(pred,[0,1])&np.isin(e,[0,1])
                    count=n(eligible&(pred!=e))
                    # Only marker 6 (or 5,6 in CHARLS) documents change to this wave.
                    eligible_f=mask&(f>=0);back=np.isin(f,[5,6]) if k=='CHARLS' else (f==6)
                    rec[tag]={'known_pair':n(eligible),'different':count,'pct':rate(count,n(eligible)),
                              'known_f':n(eligible_f) if back_defined else None,'backflag':n(eligible_f&back) if back_defined else None,
                              'backflag_pct':rate(n(eligible_f&back),n(eligible_f)) if back_defined else None}
                metrics['T0'][f'{k}_W{t}']['disease'][d]=rec
        for t,masks in times.items():
            risk,early,later=masks
            present=np.stack([codes[f'r{t}{d}f'] for d in D],axis=1)
            usable=(present>=0).all(axis=1)
            edited=np.isin(present,[5,6] if k=='CHARLS' else [6]).any(axis=1)
            rec={}
            for tag,mask in [('all',risk),('early',early),('survivor',later)]:
                den=n(usable&mask);cases=n(edited&usable&mask)
                rec[tag]={'known8':den,'backflag_any':cases,'pct':rate(cases,den)}
            metrics['T0'][f'{k}_W{t}']['shared8_person']=rec
            for missing_d in MEM:
                metrics['T0'][f'{k}_W{t}']['disease'].setdefault(missing_d,{'available':False})
        # Stratified reproducible random examples. Output public case numbers only.
        rng.shuffle(samples);chosen=set();trajectories=[]
        targets=(['up','down','proxy']*5 if k=='HRS' else ['up','down']*7+['up'])
        for kind in targets:
            pick=next((s for s in samples if s[0]==kind and s[1] not in chosen),None)
            if pick is None:continue
            typ,i,d,t=pick;chosen.add(i)
            tr={'case':f'{k}-{len(chosen):02d}','stratum':typ,'disease':d,'index_wave':t,'waves':[]}
            if k=='CHARLS':tr['raw_da007']=canon(health.loc[x.index[i],f'da007_{ITEMS[d]}_'])
            for j in range(1,N+1):
                name=f'r{j}{d}'
                tr['waves'].append({'wave':j,'iwstat':canon(x[f'r{j}iwstat'].iat[i]),'proxy':decode(proxy[j][i]) if k=='HRS' or j==1 else 'NA',
                                    'raw':decode(codes.get(name,none)[i]) if k=='HRS' else 'NA','e':decode(codes[name+'e'][i]),'f':decode(codes[name+'f'][i])})
            trajectories.append(tr)
        assert len(chosen)==15,k
        metrics['traces'][k]=trajectories
    return metrics

def tab(header,rows):
    def line(cells):return '| '+' | '.join(str(a).replace('|',' / ') for a in cells)+' |'
    return '\n'.join([line(header),line(['---']*len(header)),*map(line,rows)])
def pct(x):return '—' if x is None else f'{x:.2f}%'
def report(m,inv,mapping):
    combined=Counter()
    for rec in m['hrs_cross'].values():combined.update(rec['all_raw_e_f'])
    tally=lambda a,b:sum(v for key,v in combined.items() if key.split('|')[:2]==[a,b])
    disease_names={'hibp':'高血压','diab':'糖尿病','cancr':'癌症','lung':'慢性肺病','heart':'心脏病','strok':'卒中','psych':'精神问题','arthr':'关节炎','dyslip':'血脂异常','liver':'肝病','kidney':'肾病','digest':'消化系统疾病','asthma':'哮喘','memry':'记忆相关疾病','alzhe':'阿尔茨海默病','demen':'痴呆'}
    cn=m['charls_cross']
    summary=['# Step 1 双队列慢病回溯修订审计','## 核心摘要',
        f"CHARLS 原始基线健康表的 {m['matching']['health']['matched']:,} 名受访者全部匹配到 2011 访谈名册。消化系统疾病有 {cn['digest']['matched']['up']} 人从原报阴性变为阳性，{cn['digest']['matched']['down']} 人从原报阳性变为阴性。这里的单位是人，逐病种不可相加为人数。",
        f"RAND HRS 的八病、16 波共出现 {tally('1','0'):,} 个“当波明确是、最终 ever 否”的人×病×波观测，其中 {combined['1|0|6']:,} 个标为 f=6（后波争议将本波阳性改为阴性）。反方向有 {tally('0','1'):,} 个“当波否、最终 ever 是”，包括 f=0 的 {combined['0|1|0']:,} 个和 f=10 的 {combined['0|1|10']:,} 个。这是当波答复与累积病史的差异，单凭它不能认定发生了后波回填阳性。",
        '中国端 2011 原表提供可直接验证的基线值；美国端的无后缀列保留当波问卷重编码，存在预载、转换题干和拒答。两国的 f 代码不能共用一套解释。']
    def sr(g):
        return '—' if g['known8']==0 else f"{g['backflag_any']}/{g['known8']} ({pct(g['pct'])})"
    summary.append(tab(['候选 T0','基线受访','观察到死亡/风险集','随访中位年','早死组任一回写¹','存活 >2 年组任一回写¹'],
      [[key,v['population']['respondents'],f"{v['population']['deaths']}/{v['population']['baseline_risk_set']}",v['population']['followup_median_years'],sr(v['shared8_person']['early']),sr(v['shared8_person']['survivor'])] for key,v in m['T0'].items()]))
    summary.append('¹ 仅纳入八病基线 f 均有效者，每人计一次。HRS 为任一 f=6，CHARLS 为任一 f=5/6。两组按观察到的死亡月或存活证据划分，机会差异、失访和选择均可产生差异。本阶段仅作原始计数。')
    body=['## 原始资产及环境',
          '目标卷挂载与空间检查通过。00_isolated_raw 挂载项目内 APFS 稀疏映像；已执行 chmod -R a-w，并验证挂载层为只读。完整原始路径、字节数、容器 SHA-256、成员目录及隔离副本哈希均列于 file_inventory.json。成员目录记录字节数和 CRC；未展开 W4–W6 数据。软件版本见 env_check.json。原始文件数包含盘内 AppleDouble 等附属文件。',
          tab(['来源','盘内文件','包内目录条目','主要范围'],[[g,sum(a['group']==g for a in inv['original']),sum(a['group']==g for a in inv['members']),scope] for g,scope in zip(['HRS','H_CHARLS','W1','W2','W3','W4','W5','W6'],['RAND 1992–2022 V1','D 数据、do 和 EOL A','2011，健康及人口学','2013','2015','2018 压缩包','2020 压缩包','2021、2022、2023 三包'])]),
          tab(['数据集','行','列'],[[k,v['n'],v['p']] for k,v in mapping.items()]),
          '## 机制、值标签与频数',
          'RAND PDF 第 395–397、438–439 页区别当波问答与考虑后续争议的 ever 序列。W3–4 争议后不追问当波有无病，W5–13 区分现在有无病，W14 起还有本次访谈内的追问题修码。故无后缀列可作当波可得信息，不能宣称它是未经访员处理的原始答卷。RAND 未提供逐次发行的冻结文件；仅当字典明示且轨迹支持时归因。第 461–462、484 页另述记忆病、痴呆及连续两报版本。完整来源见 hrs_pdf_forensics.md。',
          'CHARLS do L4826–5037 由原答生成 14 病基线。L6554–6560 展示 W2 对 W1 的双向更新，L8428–8442 展示 W3 对 W1/W2 的更新，L10408–10424 展示 W4 否认后将 W1/W2/W3 阳性更为阴性。完整逐病逻辑和注释见 charls_do_forensics.md。独立 EOL A 未作为这些慢病修订块的输入；官方 D 构建另用原始 W2 Exit 获取死亡信息。W5/W6 只作资产盘点。',
          '标签取自现场 DTA 元数据。系统缺失记 .，Stata 扩展缺失保留字母；NA 表示本版无该列。未观察到的合法标签仍列示。']
    detailed_flags=[]
    for k,diseases in [('HRS',D),('CHARLS',list(ITEMS))]:
        labs={}
        for nm,labels in m['flag_labels'][k].items():
            if any(re.fullmatch(r'r\d+'+d+'f',nm) for d in diseases):labs.update(labels)
        body.append('### '+k+' 争议标志')
        body.append(tab(['值','DTA 标签'],sorted(labs.items(),key=lambda z:(not z[0].isdigit(),int(z[0]) if z[0].isdigit() else z[0]))))
        cols=sorted(set().union(*(v.keys() for nm,v in m['flags'][k].items() if any(re.fullmatch(r'r\d+'+d+'f',nm) for d in diseases))),key=lambda a:(not a.isdigit(),int(a) if a.isdigit() else a))
        rows=[]
        for d in diseases:
            ag=Counter()
            for w in range(1,17 if k=='HRS' else 5):
                nm=f'r{w}{d}f';freq=m['flags'][k][nm];ag.update(freq)
                detailed_flags.append(f'{k} {nm} '+', '.join(f'{c}={freq[c]}' for c in cols if c in freq))
            rows.append([d,*[ag[c] for c in cols]])
        body.append(tab(['病种（跨波频数）',*cols],rows))
    body+=['### HRS 当波二元答复与最终 ever 的精确交叉',
           '下列均为人×病×波计数。完整四维分层（当波原码、e、f、指定未来波 f）见 JSON hrs_cross；每个未来波独立分层，不能跨列求和。f=6 表示被修改的旧波；有多次争议时，不把所有未来争议都当成唯一触发访谈。JSON 还保留每个旧波 f=6 对应的未来原答争议波次组合，none 表示未匹配到指定原答码。',
           tab(['病种','0→1','其中 f=0','其中 f=10','1→0','其中 f=6'],[
               [d,*[sum(sum(v for key,v in m['hrs_cross'][f'r{w}{d}']['all_raw_e_f'].items() if key.startswith(prefix)) for w in range(1,17)) for prefix in ('0|1|','0|1|0','0|1|10','1|0|','1|0|6')]] for d in D]),
           '### CHARLS 2011 原答配对',
           tab(['原表','原表人数','W1 人数','匹配','原表匹配率','W1 覆盖率'],[[k,v['raw'],v['harm_w1'],v['matched'],pct(v['raw_to_harm_pct']),pct(v['harm_to_raw_pct'])] for k,v in m['matching'].items()]),
           '匹配键按 do L807–814 由 9 位 householdID + 0 + 个人 ID 最后两位构成。原答 1=是、2=否。下表限两表可链接者；基线名册无相应原表记录者单列于 JSON，不能当作原答缺失后被补填。',
           tab(['病种','基线前瞻阳性','最终 W1 阳性','0→1','1→0','原答缺失→0/1'],[[d,*[v['matched'][field] for field in ('prospective_yes','revised_yes','up','down','missing_to_binary')]] for d,v in cn.items()]),
           '## 候选基线 T0 对比',
           '基线受访采用 inw=1，年龄为实际访谈年龄。结局风险集排除访谈前已死亡及死亡代理访谈。死亡使用死亡年月和波次状态证据。随访端点为死亡月或最后一次确认存活的实际访谈月；死亡已知而月份缺失者保留在死亡人数中，随访时长不补值。以末波实际最晚访谈月为观察窗上界。比例为观察死亡人数/风险集，不是生存估计。',
           tab(['基线（名义年）','N','≥50','≥45（中国）','死亡比例','死亡缺年月','随访有效 N','可继续波数','末访窗','≤24月死亡','证实>24月存活','两年状态未定'],
              [[f'{key} ({yr})',s['respondents'],s['age50'],s['age45'] if key.startswith('CHARLS') else '—',pct(s['death_pct']),s['date_missing_among_deaths'],s['followup_n'],s['available_future_waves'],s['end_wave_month'],s['early_deaths'],s['survived_gt24m'],s['unknown_24m']] for (key,v),yr in zip(m['T0'].items(),[1998,2004,2006,2010,2011]) for s in [v['population']]]),
           '前瞻口径：HRS 仅用截至 T0 的无后缀回答，任一次明确肯定即算曾报告；有否定而无肯定记 0，证据不足记缺失。并入明确的争议后仍患病、预载既往阳性 .y、卒中 TIA 及字典指明的 W4 心脏病既往阳性。它估计“截至该波是否有过阳性报告”，与最终 ever 的差异可能还包含基线前否认、缺失处理和题干差异。JSON 另给严格当波 0/1 对照。CHARLS 前瞻口径直接取 2011 原始问卷。',
           '前瞻/修订阳性各用本列有效观测。方向百分比限二元可配对者，以前瞻阴性或阳性为分母。净变化率为两种方向合计/二元可配对数，任一争议率另用非零 f/有效 f。两年分层表报告同口径净差异及字典支持的旧波回写。记忆相关病与阿尔茨海默病、痴呆分别列示。中国端只有 memry，缺列不能计零。']
    for key,v in m['T0'].items():
        rows=[]; signals=[]; verified_rows=[]
        for d,r in v['disease'].items():
            if not r['available']:
                rows.append([d,'无该波字段',*['—']*7]);continue
            rows.append([d,r['prospective_yes'],r['revised_yes'],f"{r['up']}/{r['matched_negative']} ({pct(r['up_pct'])})",f"{r['down']}/{r['matched_positive']} ({pct(r['down_pct'])})",pct(r['net_change_pct']),r['nonzero_f'] if r['nonzero_f'] is not None else '—',r['valid_f'] if r['valid_f'] is not None else '—',pct(r['any_flag_pct'])])
            b=r['verified_backfill']
            if b:
                verified_rows.append([d,b['prospective_yes'],b['revised_yes'],f"{b['up']}/{b['matched_negative']} ({pct(b['up_pct'])})",f"{b['down']}/{b['matched_positive']} ({pct(b['down_pct'])})",pct(b['net_change_pct'])])
            sig=[d]
            for g in ['early','survivor']:
                a=r[g];sig+=[f"{a['different']}/{a['known_pair']} ({pct(a['pct'])})",f"{a['backflag']}/{a['known_f']} ({pct(a['backflag_pct'])})" if a['known_f'] is not None else '—']
            signals.append(sig)
        body+=['### '+key,tab(['病种','前瞻阳性','修订阳性','0→1/前瞻阴性','1→0/前瞻阳性','净变化率','非零 f','有效 f','争议率'],rows),
               '有直接依据的基线净回写。中国用原答与定稿值直接配对；美国八病仅在有效 f 内按官方规则逆推后波争议发生前的基线 e（f=6 还原为 1，f=5 还原为缺失）。这是对发生方向的事后核验，独立于上表的严格前瞻计数。美国的记忆病采用另一套标志，不能用八病规则逆推。',
               tab(['病种','改写前阳性','最终阳性','确证 0→1/前阴性','确证 1→0/前阳性','确证净改写率'],verified_rows),
               tab(['病种','早死：净变化','早死：回写标志','存活：净变化','存活：回写标志'],signals)]
    body+=['## 匿名跨波轨迹','固定种子 20261211，按方向与代理切换分层抽取，不用于估计比例。美国 up 表示当波 0 而 ever 1，该人同病另有 f=6 记录；美国 down 以 f=6 定义。proxy 案例另有观察到的自答与代理切换。中国 up/down 以 W1 原表配对判定。中国 D 未发布代理列，W1 使用原健康表 proxy，W2–4 标 NA。']
    matrices=[]
    for k,ts in m['traces'].items():
        rows=[]
        for a in ts:
            cells=['/'.join(w[field] for field in ('iwstat','proxy','raw','e','f')) for w in a['waves']]
            rows.append([a['case'],a['disease'],a['stratum'],a['index_wave'],a.get('raw_da007','—'),*cells])
        matrices.append(tab(['匿名号','病种','抽样层','指标波','原始 DA007',*[f'W{j+1}' for j in range(len(cells))]],rows))
        body.extend(['### '+k+'（状态/代理/无后缀原码/e/f）',matrices[-1]])
    hrs_cases=m['traces']['HRS']
    example=None
    for tr in hrs_cases:
        for old in tr['waves']:
            if old['raw']=='1' and old['e']=='0' and old['f']=='6':
                future=[w['wave'] for w in tr['waves'] if w['wave']>old['wave'] and w['raw'] in ('3','4','5')]
                if len(future)==1:
                    example=(tr['case'],tr['disease'],old['wave'],future[0]);break
        if example:break
    if example:
        ident,d,t,j=example
        body.append(f'轨迹定位实例：{ident}（{d}）W{t} 原答=1、最终 e=0、f=6；随后 W{j} 是其唯一出现无后缀争议回答 3/4/5 的波次。这定位了被改写的旧波与观测到的后波争议；其余病例允许多个或零个可见触发候选。')
    body+=['## 波次逐列实测频数','以下为本病种全部人、全部波的 f 值频数，系统及扩展缺失原样分列。每个变量的完整值标签见 JSON flag_labels。','~~~~text\n'+'\n'.join(detailed_flags)+'\n~~~~',
           '## 阶段门禁','本次只完成来源核验、字段比对、计数及匿名轨迹。T0 选择待人工验收。']
    full='\n\n'.join(summary+body)+'\n'
    write(OUT/'step1_mechanism_audit_report.md',full)
    return '\n\n'.join(summary),matrices,detailed_flags

def main():
    import datetime,traceback,resource
    start=time.monotonic()
    log={'start':datetime.datetime.now().astimezone().isoformat(),'stage':'Step 1','script_sha256':digest(Path(__file__)),
         'user_missing':True,'metadata_first':True,'data_read':'pyreadstat usecols, dict output','state':'running'}
    try:
        assert RAW.is_dir()
        environment();inv=stage();forensics()
        data,metas,mapping=load_frames();metrics=audit_data(data,metas)
        metrics['definitions']={'xt_key':'raw|ever|current_f[|future_wave_f]; actual Stata tags .a-.z, system missing .',
            'early':'0–24 actual months; survivor positive evidence strictly >24 months',
            'HRS_forward':'ever positively reported using only interview information at or before T0; see report for code exceptions',
            'CHARLS_forward':'2011 raw da007 1=yes 2=no; excluded unlinked people from raw pair counts',
            'T0_risk':'baseline respondent alive at interview; no age restriction in primary count',
            'CHARLS proxy':'W1 raw health proxy only; W2–4 not available in Harmonized D'}
        dump(OUT/'step1_audit_metrics.json',metrics)
        summary,matrices,freq=report(metrics,inv,mapping)
        log.update(state='complete',id_assertions='passed',readonly_inputs=True,elapsed_seconds=round(time.monotonic()-start,2),
                   peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        dump(OUT/'step1_run_log.json',log)
        files=[ROOT/'AGENTS.md',Path(__file__).resolve(),ROOT/'config/var_map_draft.json',
               *[OUT/s for s in ('env_check.json','file_inventory.json','step1_run_log.json','step1_audit_metrics.json','step1_mechanism_audit_report.md','hrs_pdf_forensics.md','charls_do_forensics.md')]]
        hashes={str(p.relative_to(ROOT)):digest(p) for p in files}
        hashes.update({r['path']:r['sha256'] for r in inv['isolated']})
        dump(OUT/'step1_manifest_sha256.json',hashes)
        print('\n'.join(freq));print('\n\n'.join(matrices));print(summary,flush=True)
    except BaseException:
        log.update(state='failed',error=traceback.format_exc());dump(OUT/'step1_run_log.json',log);raise
if __name__=='__main__':main()
