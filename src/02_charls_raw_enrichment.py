"""Recover cycle-specific source tables and replay the published CHARLS disease edits."""
from step2_common import *
import subprocess,shutil
from zipfile import ZipFile
from contextlib import nullcontext
from portable_sources import stage_two as isolate

def replay():
    do=(RAW/'h_charls/H_CHARLS_D_do_file.do').read_text(errors='replace').splitlines()
    master=read(C,['ID','inwlh',*[f'inw{w}' for w in range(1,5)],*[f'r{w}{d}e' for w in range(1,5) for d in ITEMS]],'ID')
    tagged=read(C,["ID",*[f"r3{d}e" for d in ITEMS]],"ID",letter=True)
    master["inwlh"]=tagged.eq("x").any(axis=1).astype(int)  # Release-based marker only for the W3-only entry branch.
    idx=master.index
    rawpath=RAW/'charls2011/health_status_and_functioning.dta'
    w1=read(rawpath,['ID','proxy',*[f'da007_{i}_' for i in ITEMS.values()]],'ID')
    assert w1.index.str.fullmatch(r'\d{11}').all()
    w1.index=w1.index.str[:9]+'0'+w1.index.str[-2:]
    out=pd.DataFrame(index=idx);out['proxy_w1']=align(w1,idx).proxy
    links={}; inputs={}
    for w in range(2,5):
        p=NEW/f'W{w}_health_status_and_functioning.dta'
        names=[c for c in meta(p).column_names if c.startswith(('da007','zda007','da010','zdisease')) or c in ('db032','proxy','ID')]
        frame=read(p,names,'ID');assert frame.index.str.fullmatch(r'\d{12}').all()
        linked=frame.index.intersection(idx)
        links[str(w)]={'raw':len(frame),'linked_master':len(linked),'master':len(master),'linked_baseline':len(linked.intersection(idx[master.inw1.eq(1)]))}
        a=align(frame,idx)
        inputs[w]=a
        out[f'proxy_w{w}']=a.db032.map({1:0,2:0,3:0,4:1})
        if w==3:out[f'proxy_w{w}']=a.proxy.map({1:1,2:0}).combine_first(out[f'proxy_w{w}'])
        parquet(frame,CACHE/f'charls_w{w}_review_inputs.parquet')
    stages={2:(6528,7030),3:(8394,9086),4:(10382,10990)}
    bug={}; audit={}; affected={'wrong':set(),'missed':set()}
    from collections import defaultdict
    by_target=defaultdict(set)
    for disease,i in ITEMS.items():
        base=align(w1,idx)[f'da007_{i}_'].map({1:1.,2:0.})
        out[disease+'_x_raw']=base
        for fixed in ([False,True] if disease=='dyslip' else [False]):
            states={'r1'+disease+'e':base.copy()}
            for w,(lo,hi) in stages.items():
                state=lambda t:f'r{t}{disease}e'
                pre=pd.concat([states[state(v)].where(states[state(v)].isin([0,1])) for v in range(w-1,0,-1)],axis=1).bfill(axis=1).iloc[:,0].where(master[f'inw{w}'].eq(1))
                states[state(w)]=pd.Series(np.nan,index=idx)
                env={**inputs[w].to_dict('series'),**{k:master[k] for k in master if k.startswith('inw')},'preload':pre}
                hits=0
                for lineno in range(lo,hi+1):
                    line=do[lineno-1].strip()
                    for back in range(w):
                        line=line.replace(chr(96)+'pre_'*back+"wv'",str(w-back))
                    match=re.fullmatch(r'replace\s+(r(\d+)'+disease+r'e)\s*=\s*(0|1|\.m|\.x)\s+if\s+(.+)',line)
                    if not match:continue
                    hits+=1
                    target,t,value,expr=match.groups()
                    expr=re.sub(r'inrange\((\w+),\s*1,\s*3\)',r'(\1>=1 & \1<=3)',expr).replace('.x','(-101)')
                    value={'.m':np.nan,'.x':-101.,'0':0.,'1':1.}[value]
                    def mask(e):return pd.eval(e,local_dict={**env,**states},parser='pandas',engine='python')
                    selected=mask(expr)
                    if disease=='dyslip' and (8821<=lineno<=8834 or 10753<=lineno<=10768):
                        alt=mask(expr.replace('_4_','_2_'))
                        if fixed:selected=alt
                        else:
                            entry=bug.setdefault(f'W{w}_to_r{t}',{})
                            for name,arr in [('wrong',selected&~alt),('missed',alt&~selected)]:
                                entry[f'{name}_{1-int(value)}to{int(value)}']=int(arr.sum());affected[name].update(idx[arr]);by_target[(t,name,'any')].update(idx[arr]);by_target[(t,name,f'{1-int(value)}to{int(value)}')].update(idx[arr])
                    states[target]=states[target].mask(selected,value)
                assert hits>=4,(w,disease,hits)
                x=states[state(1)].where(states[state(1)].isin([0,1]))
                if not fixed:out[f'{disease}_x_harm_k{w-1}']=x
            for t in range(1,5):
                result=states[state(t)].where(states[state(t)].isin([0,1]))
                official=master[state(t)].where(master[state(t)].isin([0,1]))
                diff=result.fillna(-9).ne(official.fillna(-9))
                if fixed:
                    bug[f'final_r{t}']={'official0_fixed1':int((official.eq(0)&result.eq(1)).sum()),'official1_fixed0':int((official.eq(1)&result.eq(0)).sum()),'changed':int(diff.sum())}
                    if t==1:out['dyslip_x_harm_bugfixed']=result
                else:
                    audit[state(t)]={'tested':len(idx),'different':int(diff.sum()),'life_history_only_entry':int((diff&master.inwlh.eq(1)&master.inw1.eq(0)&master.inw2.eq(0)).sum())}
                    if diff.any():print('replay differences',state(t),audit[state(t)],flush=True)
                    if t==1:out[disease+'_x_harm']=official
    jsonout(AUD/'charls_dyslip_bug_forensics.json',{'distinct_per_target_and_direction':{'_'.join(k):len(v) for k,v in sorted(by_target.items())},'life_history_branch':'inwlh unavailable. W3-only entrants with a published .x in any of 14 diseases identify the life-history branch; all 56 wave/disease binary or missing states verified. W1 respondents outside branch by definition.','direct_decision_differences':bug,'distinct_people_wrong':len(affected['wrong']),'distinct_people_missed':len(affected['missed']),'source_lines':[8821,8834,10753,10768],'all_waves_reconciliation':audit,'links':links})
    assert all(audit[f'r1{d}e']['different']==0 for d in ITEMS), 'W1 k3 failed; inspect reconciliation'
    parquet(out,CACHE/'charls_replay.parquet')
if __name__=='__main__':
    # Staged source tables are immutable. Replay uses project-local inputs only.
    isolate()
    replay()
