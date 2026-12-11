from step2_survival import *
import warnings
warnings.filterwarnings('ignore',category=pd.errors.PerformanceWarning)
KEYS=['hrs_w10_2010','hrs_w7_2004','charls_w1_2011']
def load_source(c):
    path=C if c else H
    key='ID' if c else 'hhidpn'
    general='radyear radmonth ragender raeduc raeduc_c raracem raestrat raehsamp hhid householdID communityID'.split()
    basic=read(path,[key,*general],key,letter=True)
    diseases=list(ITEMS) if c else D+['memry','demen','alzhe']
    frames=[basic]
    for w in range(1,5 if c else 17):
        prefix=f'r{w}'
        suffix='iwstat iwendy iwendm iwy iwm agey agey_e mstat smokev drinkev drink bmi mbmi shlt tr20 cesd cesd10 rural2 hukou wtresp wtrespb proxy'.split()+[source(c,s) for s in FI]
        if not c:suffix +=[k[:-1]+'h' for k in ADL]
        if not c:suffix +=[s+extra for s in COG+['tr20'] for extra in ('p','w','_p','_w')]
        suffix +=[d+s for s in ('','e','f') for d in diseases]
        x=read(path,[key,f'inw{w}',f'h{w}rural',*[prefix+s for s in suffix]],key,letter=True)
        assert x.index.equals(basic.index)
        for d in diseases:
            col=prefix+d
            if col in x:x[col]=x[col].replace({'y':-25,'s':-19})
        frames.append(x.apply(pd.to_numeric,errors='coerce').astype('float32'))
    return pd.concat(frames,axis=1,verify_integrity=True)
def build(a,t,c):
    key='charls_w1_2011' if c else f'hrs_w{t}_'+{4:'1998',7:'2004',8:'2006',10:'2010'}[t]
    a=a.loc[num(a,f'inw{t}').eq(1)];idx=a.index;assert idx.is_unique
    out,samples,links=evidence(a,t,c)
    r=lambda s:num(a,f'r{t}'+s)
    if c:
        replay=align(pd.read_parquet(CACHE/'charls_replay.parquet'),idx)
        out=pd.concat([out,replay],axis=1,verify_integrity=True)
    days=4 if c else 16; ds=list(ITEMS) if c else D+(['alzhe','demen'] if t>=10 else ['memry'])
    for d in ds:
        harm=r(d+'e').where(r(d+'e').isin([0,1]))
        if c:
            pre=out[d+'_x_raw'];out[d+'_x_01_only']=pre.mask(pre.eq(0)&harm.eq(1),1);out[d+'_x_10_only']=pre.mask(pre.eq(1)&harm.eq(0),0)
        else:
            flag=r(d+'f');pre=harm.mask(flag.eq(6),1.).mask(flag.eq(5))
            out[d+'_x_pre']=pre;out[d+'_x_harm']=harm;out[d+'_baseline_flag']=flag
            cum=missing(idx)
            for w in range(1,t+1):
                raw=num(a,f'r{w}'+d)
                neg=raw.isin([0,4])|(raw.eq(7)&(d=='alzhe'));yes=raw.isin([1,3,-25])
                if d=='strok':yes|=raw.eq(2)
                if d=='heart' and w==4:yes|=raw.eq(6)
                if d=='demen':yes|=raw.eq(-19)&num(a,f'r{w}alzhe').eq(1)
                cum=cum.mask(neg&cum.isna(),0.).mask(yes,1.)
            out[d+'_x_prosp_cum']=cum
            hits=pd.DataFrame({w-t:num(a,f'r{w}{d}f').eq(3)|num(a,f'r{w}{d}').isin([3,4,5]) for w in range(t+1,17)})
            first=hits.idxmax(axis=1).where(hits.any(axis=1));out[d+'_dispute_trigger_lag_k']=first.where(first.le(9))
            out[d+'_trigger_count']=hits.sum(axis=1);out[d+'_first_trigger_all']=first
        ok=pre.notna()&harm.notna()
        out[d+'_x_excl']=pre.where(ok&pre.eq(harm));out[d+'_up']=(pre.eq(0)&harm.eq(1)).astype(float).where(ok);out[d+'_down']=(pre.eq(1)&harm.eq(0)).astype(float).where(ok)
    fw={};items0=None
    for w in range(t,days+1):
        items=make_items(a,w,c)
        visits=num(a,f'inw{w}').eq(1)
        items.loc[~visits,:]=np.nan
        fn=functional(items,num(a,f'r{w}'+('cesd10' if c else 'cesd')).where(visits),c)
        fn['proxy']=out[f'proxy_w{w}'] if c else num(a,f'r{w}proxy').map({0:0.,1:1.,2:1.}).where(visits)
        fw[w]=fn
        if w==t:items0=items
    if c:
        fw[5]=raw_function(5,2020,idx)
        fw[6]=pd.DataFrame(np.nan,index=idx,columns=fw[5].columns)
        for year in [2021,2022,2023]:
            v=raw_function(6,year,idx);use=samples[6].res_wave.eq(year);fw[6].loc[use]=v.loc[use]
        for w in [5,6]:fw[w].loc[samples[w].died.ne(0)]=np.nan
    for w,frame in fw.items():
        for k in frame:out[f'{k}_w{w}']=frame[k]
    def process(last,tag):
        proxies=pd.concat([fw[w].proxy.where(out[f'live_month_w{w}'].notna()) for w in range(t,last+1)],axis=1)
        n=proxies.count(axis=1)
        out['ever_proxy_switch'+tag]=proxies.max(axis=1).ne(proxies.min(axis=1)).astype(float).where(n.ge(2))
        out['proxy_observed_waves'+tag]=n
        out['followup_waves'+tag]=sum(out[f'live_month_w{w}'].notna().astype(int) for w in range(t+1,last+1))
        incidence(out,fw,t,last,tag)
    process(days,'')
    if c:process(6,'_ext')
    out['age']=r('agey' if c else 'agey_e')
    out['female']=num(a,'ragender').map({1:0,2:1})
    ed=num(a,'raeduc_c' if c else 'raeduc')
    out['education']=pd.cut(ed,[0,5,7,11] if c else [0,1,3,5],labels=False)+1
    marital=r('mstat');out['married']=marital.isin([1,3]).astype(float).where(marital.between(1,8))
    out['smoke_ever']=r('smokev');out['drink']=r('drinkev' if c else 'drink');out['bmi']=r('mbmi' if c else 'bmi')
    out['drink_ever']=out['drink'] if c else pd.concat([num(a,f'r{w}drink').where(num(a,f'r{w}drink').isin([0,1])) for w in range(1,t+1)],axis=1).max(axis=1)
    out['L_month']=out['L'];out['R_month']=out['R'];out['L_month_strict']=out['L'];out['R_month_strict']=out['R_strict']
    out['self_health']=r('shlt');out['poor_health']=cut(r('shlt'),1,5,4);out['cognition']=r('tr20')
    out['race']=num(a,'raracem');out['rural_community']=num(a,f'h{t}rural');out['hukou']=r('hukou')
    out['weight']=r('wtrespb' if c else 'wtresp');out['strata']=num(a,'raestrat');out['psu']=val(a,'communityID' if c else 'raehsamp')
    out['household']=val(a,'householdID' if c else 'hhid')
    p=out[[d+('_x_raw' if c else '_x_pre') for d in D]]
    out['core_known']=p.count(axis=1);out['core_pair_n']=out[[d+'_up' for d in D]].count(axis=1)
    out['multimorbidity']=p.sum(axis=1).ge(2).astype(float).where(p.sum(axis=1).ge(2)|(p.sum(axis=1)+8-p.count(axis=1)).lt(2))
    out['any_up']=out[[d+'_up' for d in D]].max(axis=1);out['any_down']=out[[d+'_down' for d in D]].max(axis=1)
    out['any_rewrite']=out[['any_up','any_down']].max(axis=1)
    if c:out['rewrite_group']=(out.any_up+2*out.any_down)
    else:
        flags=out[[d+'_baseline_flag' for d in D]];out['rewrite_group']=flags.eq(6).any(axis=1).astype(float).where(flags.notna().any(axis=1))
    follow=out.baseline_risk&(out.followup_mid.gt(0)|out.death.eq(1))
    out['valid_followup']=follow
    for age in [45,50]:out[f'analysis{age}']=out.age.ge(age)&follow&out.core_known.gt(0)
    main=out.analysis50
    record={'sources':links,'FI_measured_by_wave':{str(w):int(fw[w].fi[main].notna().sum()) for w in fw},'item_missing':{s:{'n':int(items0.loc[main,s].isna().sum()),'N':int(main.sum()),'pct':pct(items0.loc[main,s].isna().sum(),main.sum())} for s in FI},'triggers':{}}
    if not c:
        for d in ds:
            ch=out[d+'_down'].eq(1)&main
            h=out.loc[ch,d+'_trigger_count']
            record['triggers'][d]={'changed':len(h),'none':int(h.eq(0).sum()),'multiple':int(h.gt(1).sum()),'not_unique_pct':pct(h.ne(1).sum(),len(h)),'first_beyond_9':int((ch&out[d+'_first_trigger_all'].gt(9)).sum()),'baseline_f_available':f'r{t}{d}f' in a}
    if t in (4,8) and not c:
        keep=['age','baseline_month','analysis50','death','L','R','followup_mid','rewrite_group','valid_followup','baseline_risk',*[k for k in out if k.endswith(('_x_pre','_x_harm','_x_prosp_cum','_x_excl','_dispute_trigger_lag_k','_trigger_count'))]]
        return out[keep].assign(anchor_wave=t).reset_index().set_index(['anchor_wave','hhidpn']),record
    parquet(out,CACHE/(key+'.parquet'));print(key,len(out),int(main.sum()),int(out.death.sum()),flush=True)
    return None,record
def main():
    records={}; sens=[]
    for c,ts in [(True,[1]),(False,[10,7,4,8])]:
        a=load_source(c)
        for t in ts:
            frame,rec=build(a,t,c);records[('C' if c else 'H')+str(t)]=rec
            if frame is not None:sens.append(frame)
    parquet(pd.concat(sens,verify_integrity=True),CACHE/'hrs_w4_w8_sens.parquet')
    jsonout(AUD/'step2_cohort_qc.json',records)
    fi=[]
    for s in FI:
        row={'item':s,'HRS':'r{w}'+source(False,s),'CHARLS':'r{w}'+source(True,s)}
        for k in ['H10','H7','C1']:
            for measure,n in records[k]['item_missing'][s].items():row[k+'_missing_'+measure]=n
        fi.append(row)
    pd.DataFrame(fi).to_csv(AUD/'fi_items_alignment.csv',index=False)
if __name__=='__main__':main()
