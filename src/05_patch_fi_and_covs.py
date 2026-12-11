"""Step 3A. Rebuild FI independently at every available follow-up; preserve Step 2 files."""
from step2_fi import *
from step2_survival import incidence
import math
WORK=CACHE/'step3_work'
SEED=20261211
removed=['phonea','personal_help','mo','yr']
base=[s for s in FI if s not in removed]
candidates=['climsa','stoopa','armsa','dimea']
anchors={'hrs_w10_2010':10,'hrs_w7_2004':7,'charls_w1_2011':1}
def grade(s,reverse=False):
    z=(s.where(s.between(1,5))-1)/4
    return 1-z if reverse else z
def word(s):
    return 1-s.where(s.between(0,10))/10
def health(c,w,idx,official):
    if not c:return grade(official),{}
    path=RAW/'charls2011/health_status_and_functioning.dta' if w==1 else NEW/f'W{w}_health_status_and_functioning.dta'
    p=read(path,['ID','da001','da002','da080'],'ID')
    if w==1:p.index=p.index.str[:9]+'0'+p.index.str[-2:]
    p=align(p,idx);v=grade(num(p,'da001'));alt=grade((num(p,'da002')+1).clip(upper=5).where(num(p,'da002').between(1,5)))
    # Published scale is excellent--poor; collapse poor/very poor at its lower endpoint.
    result=grade(official).combine_first(v).combine_first(alt)
    if w!=1:return grade(official),{}
    sources=pd.DataFrame({'official':official.notna(),'da001':v.notna(),'da002':alt.notna()},index=idx)
    return result,sources
def late(w,year,idx):
    # All shared action tests are unavailable in W5/W6. Reuse the verified
    # binary domains, then replace the ordinal and recall fields at item level.
    # Reuse Step 2 raw questionnaire extraction; intercept its item frame
    # before aggregation without changing the released Step 2 source file.
    import types,step2_fi
    keep=lambda items,cesd,c:items.copy()
    raw=types.FunctionType(step2_fi.raw_function.__code__,{**vars(step2_fi),'functional':keep})
    items=raw(w,year,idx)
    stem='W5' if w==5 else f'W6_{year}'
    p=NEW/(stem+'_health_status_and_functioning.dta');cp=p if w==5 else NEW/(stem+'_cognition_depression.dta')
    a=align(read(p,['ID','da001','da057','da058'],'ID'),idx)
    items['shlt']=grade((a.da001+1).clip(upper=5).where(a.da001.between(1,5)))
    for col,v in [('eyefr','da057'),('eyenr','da058')]:items[col]=grade(num(a,v)) if w==6 else np.nan
    cols=['ID','dc006','dc011','xscorewr','xscoredr']+([f'dc{s}_s{i}' for s in ['012','028'] for i in range(1,13)] if w==5 else [])
    b=align(read(cp,cols,'ID'),idx)
    items['slfmem']=grade(num(b,'dc006' if w==5 else 'dc011'))
    for s,col,n in [('imrc','xscorewr','012'),('dlrc','xscoredr','028')]:
        if w==5:
            k='dc'+n+'_s';words=b[[k+str(i) for i in range(1,11)]]
            v=words.gt(0).sum(axis=1).where(words.notna().all(axis=1)).mask(b[k+'11'].eq(11),0).mask(b[k+'12'].eq(12))
        else:v=num(b,col)
        items[s]=word(v)
    return items
def main():
    WORK.mkdir(exist_ok=True); matrices={};covlog={};audit={'seed':SEED,'removed':removed,'cohorts':{},'candidate_missing':{},'scale':'Excellent 0, very good .25, good .5, fair .75, poor/very poor 1. In CHARLS use observed official first, then da001 then label-aligned da002. Recall = 1 - correct/10.'}
    for c in [True,False]:
        waves=list(range(1,5) if c else range(7,17))
        key='ID' if c else 'hhidpn'
        names=list(set([source(c,s) for s in FI+candidates]+[k[:-1]+'h' for k in ADL]+[s+x for s in COG for x in ['p','w','_p','_w']]))
        a=read(C if c else H,[key,*[f'r{w}{s}' for w in waves for s in names]],key)
        for label,t in anchors.items():
            if (t==1)!=c:continue
            x=pd.read_parquet(CACHE/(label+'.parquet'));idx=x.index;assert idx.is_unique
            z=align(a,idx);rows={};main=x.analysis50
            for w in range(t,waves[-1]+1):
                it=make_items(z,w,c)
                for s in candidates:it[s]=num(z,f'r{w}'+s).map({0:0,1:1,**({} if c else {2:1})})
                for s in ['imrc','dlrc','slfmem']:
                    val0=num(z,f'r{w}'+s)
                    for suf in ['p','w','_p','_w']:val0=val0.combine_first(num(z,f'r{w}'+s+suf))
                    it[s]=grade(val0) if s=='slfmem' else word(val0)
                if c:
                    path=RAW/'charls2011/health_status_and_functioning.dta' if w==1 else NEW/f'W{w}_health_status_and_functioning.dta'
                    b=read(path,['ID','da033','da034'],'ID')
                    if w==1:b.index=b.index.str[:9]+'0'+b.index.str[-2:]
                    b=align(b,idx);it['eyefr']=grade(b.da033);it['eyenr']=grade(b.da034)
                else:
                    for s in ['eyefr','eyenr']:it[s]=grade(num(z,f'r{w}'+s),True)
                it['shlt'],sources=health(c,w,idx,num(z,f'r{w}shlt'))
                if w==t:
                    x['self_health_v2']=it.shlt
                    if c:
                        audit['w1_health']={'main_N':int(main.sum()),'official_missing':int((main&x.self_health.isna()).sum()),'merged_missing':int((main&it.shlt.isna()).sum()),'form_patterns':{'/'.join(map(str,k)):int(n) for k,n in sources.loc[main].value_counts().items()},'official_source':'do lines 4248–4256 use da001 or da080; alternate da002 is omitted'}
                rows[w]=it.where(x[f'live_month_w{w}'].notna(),axis=0)
            if c:
                sy=align(read(NEW/'W6_2023_sample_infor.dta',['ID','res_wave'],'ID'),idx).res_wave
                rows[5]=late(5,2020,idx)
                rows[6]=pd.concat([late(6,y,idx[sy.eq(y)]) for y in [2021,2022,2023]],verify_integrity=True).reindex(idx)
            matrices[label]=(x,rows)
            audit['candidate_missing'][label]={s:float(rows[t].loc[main,s].isna().mean()) for s in candidates}
    added=[s for s in candidates if all(v[s]<.1 for v in audit['candidate_missing'].values())][:2]
    assert added
    chosen=base+added;required=math.ceil(.8*len(chosen));audit.update(items=chosen,required=required)
    for label,(x,rows) in matrices.items():
        t=anchors[label];main=x.analysis50;c=t==1;main_n=int(main.sum());fw={};counts={}
        for w,it in rows.items():
            it=it.reindex(columns=chosen).where(x[f'live_month_w{w}'].notna(),axis=0)
            n=it.count(axis=1);fi=it.mean(axis=1).where(n>=required);frail=cut(fi,0,1,.25)
            assert fi.dropna().between(0,1).all()
            x[f'fi_v2_w{w}']=fi;x[f'frail_v2_w{w}']=frail;x[f'fi_v2_valid_w{w}']=n
            fw[w]=pd.DataFrame({'frail':frail,**{k:x[f'{k}_w{w}'] for k in ['adl','iadl','dep','dep_sens']}})
            counts[str(w)]=int(fi[main].count())
        for tag,end in [('',4 if c else 16)]+([('_ext',6)] if c else []):
            temp=x.copy();incidence(temp,fw,t,end,tag)
            for k in ['first','event','L','R']:x[k+'_fi_v2'+tag]=temp[k+'_fi'+tag]
        before=x.loc[main,f'fi_w{t}'];after=x.loc[main,f'fi_v2_w{t}']
        audit['cohorts'][label]={'baseline':{k:{'valid':int(v.count()),'median':float(v.median()),'frail':int(v.ge(.25).sum()),'pct':pct(v.ge(.25).sum(),v.count()),'risk':int(v.lt(.25).sum())} for k,v in [('v1',before),('v2',after)]},'valid_by_wave':counts,'missing_by_item':{s:float(rows[t].loc[main,s].isna().mean()) for s in chosen}}
        both=before.notna()&after.notna()
        audit['cohorts'][label]['paired_baseline']={'N':int(both.sum()),'old_frail':int(before[both].ge(.25).sum()),'new_frail':int(after[both].ge(.25).sum()),'crossed_up':int((both&before.lt(.25)&after.ge(.25)).sum()),'crossed_down':int((both&before.ge(.25)&after.lt(.25)).sum())}
        x['bmi_v2']=x.bmi.where(x.bmi.between(10,100));x['cognition_z']=(x.cognition-x.loc[main,'cognition'].mean())/x.loc[main,'cognition'].std()
        x['proxy_baseline']=x[f'proxy_w{t}'];x['burden_observed']=x[[d+('_x_raw' if c else '_x_pre') for d in D]].sum(axis=1,min_count=1)
        A=['age','female','education','married',*(['rural_community','hukou'] if c else ['race']),'smoke_ever','drink_ever','bmi_v2'];B=A+['self_health_v2','cognition_z','proxy_baseline']
        covlog[label]={'model_A':A,'model_B':B,'N':main_n,'bmi_outside_10_100':int((main&x.bmi.notna()&x.bmi_v2.isna()).sum()),'variables':{s:{'n_missing':int(x.loc[main,s].isna().sum()),'rate':float(x.loc[main,s].isna().mean())} for s in B}}
        parquet(x,CACHE/(label+'_v2.parquet'))
        y=x.loc[x.analysis45 if c else main].copy();y['rowkey']=np.arange(1,len(y)+1);y['hh']=pd.factorize(y.household)[0]+1
        assert y.hh.min()>0
        cols=['rowkey','hh','analysis50','analysis45','burden_observed','core_known','weight',*B]+[s for s in y if s.startswith(('event_','L_','R_','death','followup_mid','followup_exact')) or s in ('L','R') or '_x_' in s]
        y[list(dict.fromkeys(cols))].to_csv(WORK/(label+'.csv'),index=False)
    jsonout(AUD/'fi_v2_audit.json',audit);jsonout(AUD/'covariate_missingness.json',covlog)
if __name__=='__main__':main()
