"""Align de-identified auxiliary columns to the frozen imputation row order."""
from step2_common import *
import argparse
from step2_survival import incidence
from importlib import import_module
W=CACHE/'step4_work'
anchors={'hrs_w10_2010':10,'hrs_w7_2004':7,'charls_w1_2011':1}
def base():
    metrics=json.loads((OUT/'step3_metrics.json').read_text())
    jsonout(W/'config.json',metrics['covariates'])
    for label,t in anchors.items():
        x=pd.read_parquet(CACHE/(label+'_v2.parquet')); assert x.index.is_unique
        x=x[x.analysis45 if t==1 else x.analysis50]
        y=pd.read_csv(CACHE/'step3_work'/(label+'.csv'),usecols=['rowkey','age','death','analysis50'])
        assert np.array_equal(x.age,y.age) and np.array_equal(x.death,y.death)
        cols=[s for s in x if any(s.startswith(i) for i in ('live_month_w','proxy_w','cesd_w','adl_w','iadl_w','fi_v2_w')) or s.endswith(('_trigger_count','_dispute_trigger_lag_k')) or s in ('psu','strata','baseline_month')]
        a=x[cols].copy();a['rowkey']=y.rowkey.values
        a.to_csv(W/(label+'_aux.csv'),index=False)
def drift():
    x=pd.read_parquet(CACHE/'charls_w1_2011_v2.parquet');x=x[x.analysis45]
    m=read(C,['ID',*[f'inw{i}' for i in range(1,5)]],'ID').reindex(x.index)
    # Step 2 identified the life-history branch exclusively among W3-only entrants.
    m['inwlh']=0
    lines=(RAW/'h_charls/H_CHARLS_D_do_file.do').read_text(errors='replace').splitlines()
    v=pd.DataFrame(index=x.index)
    for fixed in (0,1):
        states={'r1dyslipe':x.dyslip_x_raw.copy()}
        for w,(lo,hi) in enumerate([(6528,7030),(8394,9086),(10382,10990)],2):
            inputs=pd.read_parquet(CACHE/f'charls_w{w}_review_inputs.parquet').reindex(x.index)
            pre=pd.concat([states[f'r{j}dyslipe'].where(states[f'r{j}dyslipe'].isin([0,1])) for j in range(w-1,0,-1)],axis=1).bfill(axis=1).iloc[:,0].where(m[f'inw{w}'].eq(1))
            env={**inputs.to_dict('series'),**m.to_dict('series'),'preload':pre}
            states[f'r{w}dyslipe']=pd.Series(np.nan,index=x.index)
            for no in range(lo,hi+1):
                line=lines[no-1].strip()
                for j in range(w):line=line.replace(chr(96)+'pre_'*j+"wv'",str(w-j))
                hit=re.fullmatch(r'replace\s+(r[1-4]dyslipe)\s*=\s*(0|1|\.m|\.x)\s+if\s+(.+)',line)
                if not hit:continue
                key,value,expr=hit.groups()
                expr=re.sub(r'inrange\((\w+),\s*1,\s*3\)',r'(\1>=1 & \1<=3)',expr).replace('.x','(-101)')
                if fixed and (8821<=no<=8834 or 10753<=no<=10768):expr=expr.replace('_4_','_2_')
                mask=pd.eval(expr,local_dict={**env,**states},engine='python',parser='pandas')
                states[key]=states[key].mask(mask,{'0':0.,'1':1.,'.m':np.nan,'.x':-101.}[value])
            q=states['r1dyslipe'];v[f'fixed{fixed}_k{w-1}']=q.where(q.isin([0,1]))
    for k in (1,2,3):np.testing.assert_equal(v[f'fixed0_k{k}'].values,x[f'dyslip_x_harm_k{k}'].values)
    np.testing.assert_equal(v.fixed1_k3.values,x.dyslip_x_harm_bugfixed.values)
    v[[f'fixed1_k{k}' for k in (1,2,3)]].to_csv(W/'dyslip_versions.csv',index=False)
if __name__=='__main__':
    {'base':base,'drift':drift}[sys.argv[1]]()
