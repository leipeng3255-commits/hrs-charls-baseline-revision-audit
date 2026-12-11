from step2_common import *
ADL='dressa batha eata beda toilta'.split()
IADL='moneya medsa shopa mealsa'.split()
MOB='walksa walk1a chaira lifta'.split()
MOOD='depres effort sleepr whappy flone going'.split()
COG='imrc dlrc mo yr dy dw slfmem ser7'.split()
FI=ADL+IADL+MOB+MOOD+['shlt']+[k for k in COG if k not in ('dy','dw')]+['phonea','eyefr','eyenr','personal_help']
assert len(FI)==30
def missing(idx):return pd.Series(float('nan'),index=idx)
def val(a,k):return a[k] if k in a else missing(a.index)
def num(a,k):return pd.to_numeric(val(a,k),errors='coerce')
def cut(s,low,high,threshold,reverse=False):
    return (s.le(threshold) if reverse else s.ge(threshold)).astype(float).where(s.between(low,high))
def source(c,s):
    if c and s in MOOD:return s+'l'
    return {'walksa':'walk1kma','walk1a':'walk100a'}.get(s,s) if c else s
def make_items(a,w,c):
    def get(s):
        prefix=f'r{w}'+source(c,s)
        v=num(a,prefix)
        if not c and s in COG:
            for suf in ('p','w','_p','_w'):v=v.combine_first(num(a,prefix+suf))
        return v
    result={}
    for s in ADL+IADL+MOB:result[s]=get(s).map({0:0.,1:1.,**({} if c else {2:1.})})
    for s in MOOD:
        v=get(s)
        result[s]=cut(v,1,4,2,True) if c and s=='whappy' else cut(v,1,4,3) if c else (1-v if s=='whappy' else v).where(v.isin([0,1]))
    for s in ['shlt','slfmem']:result[s]=cut(get(s),1,5,4)
    for s in ['imrc','dlrc']:result[s]=cut(get(s),0,10,3,True)
    for s in ['mo','yr','dy','dw']:result[s]=get(s).map({0:1.,1:0.})
    result['ser7']=cut(get('ser7'),0,5,2,True)
    if not c:
        result['phonea']=get('phonea').map({0:0.,1:1.,2:1.})
        for k in ('eyefr','eyenr'):result[k]=cut(get(k),1,5,2,True)
        hh=pd.DataFrame({k:num(a,f'r{w}'+k[:-1]+'h').map({0:0.,1:1.,2:1.}).mask(pd.Series(result[k]).eq(0),0) for k in ADL})
        result['personal_help']=hh.max(axis=1).where(hh.eq(1).any(axis=1)|hh.notna().all(axis=1))
    else:
        path=RAW/'charls2011/health_status_and_functioning.dta' if w==1 else NEW/f'W{w}_health_status_and_functioning.dta'
        early=[f'db{i:03}' for i in range(10,15)]
        raw=read(path,['ID','da033','da034','db035',*early],'ID')
        if w==1:raw.index=raw.index.str[:9]+'0'+raw.index.str[-2:]
        b=align(raw,a.index)
        for k,col in [('eyefr','da033'),('eyenr','da034')]:result[k]=cut(num(b,col),1,5,4)
        result['phonea']=cut(num(b,'db035'),1,4,2) if w!=1 else missing(a.index)
        result['personal_help']=need_help(b,early)
    return pd.DataFrame(result,index=a.index)[FI]

def functional(items,cesd,c):
    count=items.count(axis=1);fi=items.mean(axis=1).where(count>=24)
    def disability(cols):
        x=items[cols];return x.max(axis=1).where(x.eq(1).any(axis=1)|x.notna().all(axis=1))
    return pd.DataFrame(dict(fi_valid=count,fi=fi,frail=cut(fi,0,1,.25),adl=disability(ADL),iadl=disability(IADL),cesd=cesd,dep=cut(cesd,0,30 if c else 8,10 if c else 3),dep_sens=cut(cesd,0,30 if c else 8,12 if c else 4)),index=items.index)
def need_help(a,cols):
    h=a[cols].where(a[cols].ge(1)&a[cols].le(4))
    return h.max(axis=1).ge(3).astype(float).where(h.ge(3).any(axis=1)|h.notna().all(axis=1))
def raw_function(w,year,idx):
    stem='W5' if w==5 else f'W6_{year}'
    path=NEW/(stem+'_health_status_and_functioning.dta')
    cp=path if w==5 else NEW/(stem+'_cognition_depression.dta')
    names=meta(cp).column_names_to_labels
    keys={};mapping=dict(zip(ADL+IADL,[1,3,5,7,9,22,20,16,14]))
    hc=['da001','proxy_5' if w==5 else 'dproxy',*[f'db{i:03}' for i in mapping.values()]]
    hc+=['db018','da057','da058'] if w==6 else ['db018']
    a=align(read(path,['ID',*hc],'ID'),idx)
    out=pd.DataFrame(np.nan,index=idx,columns=FI)
    for s,i in mapping.items():out[s]=cut(num(a,f'db{i:03}'),1,4,2)
    out['phonea']=cut(num(a,'db018'),1,4,2)
    out['personal_help']=need_help(a,[f'db{i:03}' for i in (1,3,5,7,9)])
    if w==6:
        for k,col in [('eyefr','da057'),('eyenr','da058')]:out[k]=cut(num(a,col),1,5,4)
    out['shlt']=cut(num(a,'da001'),1,5,3)
    def lookup(label):
        return next((k for k,v in names.items() if v==label),'__absent')
    orientation={s:lookup('Checking '+label) for s,label in [('mo','Month'),('yr','Year'),('dy','Date'),('dw','Day')]}
    ckeys=[*orientation.values(),lookup('Self-Rated Memory'),'xscorewr','xscoredr']
    first=16 if w==5 else 51
    depkeys=[f'dc{i:03}' for i in range(first,first+10)]
    mathkeys=[f'dc007_{i}_1' for i in range(1,6)] if w==5 else [f'dc{i:03}_1' for i in range(17 if 'dc017_1' in names and names.get('dc017')=='Result for 100-7' else 128,(17 if names.get('dc017')=='Result for 100-7' else 128)+5)]
    wordkeys=[f'dc{i}_s{k}' for i in ('012','028') for k in range(1,13)] if w==5 else []
    b=align(read(cp,['ID',*ckeys,*depkeys,*mathkeys,*wordkeys],'ID'),idx)
    labels=meta(cp).variable_value_labels
    for s,k in orientation.items():
        rules={j:(0. if 'correct' in t.lower() and 'incorrect' not in t.lower() else 1.) for j,t in labels.get(k,{}).items() if 'correct' in t.lower() or 'error' in t.lower()}
        out[s]=num(b,k).map(rules)
    out['slfmem']=cut(num(b,lookup('Self-Rated Memory')),1,5,4)
    math=pd.DataFrame({k:num(b,k).where(num(b,k).between(-100,200)) for k in mathkeys})
    prev=math.shift(1,axis=1);prev.iloc[:,0]=100
    score=math.eq(prev-7).sum(axis=1).where(math.notna().all(axis=1));out['ser7']=cut(score,0,5,2,True)
    for i,s in enumerate(['imrc','dlrc']):
        if w==5:
            stem2='dc'+['012','028'][i]+'_s'
            words=b[[stem2+str(j) for j in range(1,11)]]
            v=words.gt(0).sum(axis=1).where(words.notna().all(axis=1))
            v=v.mask(num(b,stem2+'11').eq(11),0).mask(num(b,stem2+'12').eq(12))
        else:v=num(b,['xscorewr','xscoredr'][i])
        out[s]=cut(v,0,10,3,True)
    ds=b[depkeys].where(b[depkeys].ge(1)&b[depkeys].le(4))-1
    for pos in (4,7):ds[depkeys[pos]]=3-ds[depkeys[pos]]
    for s,pos in zip(MOOD,(2,3,6,7,8,9)):out[s]=cut(ds[depkeys[pos]],0,3,2)
    func=functional(out[FI],ds.sum(axis=1,min_count=10),True)
    func['proxy']=num(a,hc[1]).map({1:1.,2:0.})
    return func
