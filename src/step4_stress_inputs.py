"""Construct new sensitivity risk sets without changing the frozen FI or imputations."""
from step4_prepare import *
from step2_fi import num
fi3=import_module('05_patch_fi_and_covs')
def prepare():
    dictionary={}
    for china in (False,True):
        p=C if china else H;idcol='ID' if china else 'hhidpn';waves=range(1,5) if china else range(7,17)
        grades=['shlt','eyefr','eyenr','slfmem','imrc','dlrc']
        codes=['r1wtrespb','communityID','raeduc_c'] if china else ['r10wtresp','r7wtresp','raestrat','raehsamp','raeduc']
        md=pyreadstat.read_dta(p,metadataonly=True,user_missing=True,usecols=codes)[1]
        dictionary.update(md.column_names_to_labels)
        cols=[f'r{w}{s}' for w in waves for s in grades+[c+u for c in ['slfmem','imrc','dlrc'] for u in ['p','w','_p','_w']]]
        z=read(p,[idcol,*cols],idcol)
        for label,t in anchors.items():
            if (t==1)!=china:continue
            x=pd.read_parquet(CACHE/(label+'_v2.parquet'));x=x[x.analysis45 if china else x.analysis50].copy();assert x.index.is_unique
            a=z.reindex(x.index);fw={'fi30':{},'fibin':{}};base={}
            for w in range(t,5 if china else 17):
                graded={};binary={}
                for s in grades:
                    q=num(a,f'r{w}{s}')
                    if s in ('imrc','dlrc','slfmem'):
                        for u in ('p','w','_p','_w'):q=q.combine_first(num(a,f'r{w}{s}{u}'))
                    if s=='shlt':val=fi3.health(china,w,x.index,q)[0]
                    elif s in ('imrc','dlrc'):val=fi3.word(q)
                    elif china and s in ('eyefr','eyenr'):
                        p2=RAW/'charls2011/health_status_and_functioning.dta' if w==1 else NEW/f'W{w}_health_status_and_functioning.dta'
                        cc='da033' if s=='eyefr' else 'da034';b=read(p2,['ID',cc],'ID')
                        if w==1:b.index=b.index.str[:9]+'0'+b.index.str[-2:]
                        val=fi3.grade(b[cc].reindex(x.index))
                    else:val=fi3.grade(q,not china and s in ('eyefr','eyenr'))
                    graded[s]=val;binary[s]=val.ge(.7 if s in ('imrc','dlrc') else .75).astype(float).where(val.notna())
                n=x[f'fi_v2_valid_w{w}'];f=x[f'fi_v2_w{w}']
                fb=f+(pd.DataFrame(binary).sum(axis=1)-pd.DataFrame(graded).sum(axis=1))/n.where(n>0)
                assert fb.dropna().between(-1e-10,1+1e-10).all()
                for nm,score,thr in [('fi30',f,.30),('fibin',fb,.25)]:
                    flags=score.ge(thr-1e-12).astype(float).where(score.notna())
                    fw[nm][w]=pd.DataFrame({'frail':flags,**{f:x[f'{f}_w{w}'] for f in ['adl','iadl','dep','dep_sens']}})
                    if w==t:base[nm]=flags
            aux=pd.DataFrame(index=x.index)
            if china:
                demo5=read(NEW/'W5_demographic_background.dta',['ID','proxy_2'],'ID').reindex(x.index)
                proxy5=x.proxy_w5.mask(demo5.proxy_2.eq(1),1)
                sy=read(NEW/'W6_2023_sample_infor.dta',['ID','res_wave'],'ID').res_wave.reindex(x.index)
                proxy6=x.proxy_w6.copy()
                for year in (2021,2022,2023):
                    demo=read(NEW/f'W6_{year}_demographics.dta',['ID','bproxy'],'ID').reindex(x.index)
                    cog=read(NEW/f'W6_{year}_cognition_depression.dta',['ID','proxy'],'ID').reindex(x.index)
                    added=sy.eq(year)&(num(demo,'bproxy').eq(1)|num(cog,'proxy').eq(1))
                    proxy6=proxy6.mask(added,1)
                for wave,q in [(5,proxy5),(6,proxy6)]:aux[f'checked_proxy_w{wave}']=q
                counts={}
                for wave in range(1,7):
                    q=aux[f'checked_proxy_w{wave}'] if wave>4 else x[f'proxy_w{wave}']
                    sel=x.analysis50&x[f'live_month_w{wave}'].notna()
                    counts[wave]={'live':int(sel.sum()),'self':int((sel&q.eq(0)).sum()),'proxy':int((sel&q.eq(1)).sum()),'unknown':int((sel&q.isna()).sum())}
                jsonout(W/'proxy_observation.json',counts)
            for nm in fw:
                tmp=x.copy();incidence(tmp,fw[nm],t,4 if china else 16)
                for key in ['event','L','R']:aux[key+'_'+nm]=tmp[key+'_fi']
                aux[nm+'_baseline']=base[nm]
            aux.to_csv(W/(label+'_stress.csv'),index=False)
    jsonout(W/'survey_dictionary.json',dictionary)
    p=CACHE/'hrs_w4_w8_sens.parquet';a=pd.read_parquet(p);assert a.index.is_unique
    cols=['hhidpn','hhid','ragender','raeduc','raracem','radyear','radmonth']+[f'r{w}'+s for w in (4,8) for s in ('mstat','smokev')]
    z=read(H,cols,'hhidpn',letter=True)
    for t in (4,8):
        x=a.xs(t,level='anchor_wave').copy();x=x[x.analysis50]
        b=z.reindex(x.index);assert b.hhid.notna().all()
        x['hh']=pd.factorize(b.hhid)[0]+1;x['female']=num(b,'ragender').map({1:0,2:1})
        x['educ']=num(b,'raeduc');x['race']=num(b,'raracem');ms=num(b,f'r{t}mstat');x['married']=ms.isin([1,3]).astype(float).where(ms.between(1,8));x['smoke']=num(b,f'r{t}smokev').where(lambda v:v.isin([0,1]))
        dd=ym(num(b,'radyear'),num(b,'radmonth'))-x.baseline_month
        x['time']=x.L.where(x.death.eq(0),dd.where(dd.eq(x.L)&dd.eq(x.R)))
        x.to_csv(W/f'early_w{t}.csv',index=False)
if __name__=='__main__':prepare()
