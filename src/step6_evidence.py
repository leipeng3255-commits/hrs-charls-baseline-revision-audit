"""Named study evidence, independent table lookups, and display precision for manuscript rendering."""
from step5_common import *
from openpyxl import load_workbook
from scipy.stats import t as student
import re
def evidence():
    vals={}
    def put(k,value,source,fmt='.3f'):
        if isinstance(value,np.generic):value=value.item()
        assert k not in vals
        vals[k]={'value':value,'source':source,'format':fmt,'text':format(value,fmt)}
    for stage,k in [('H10','h'),('H7','w'),('C1','c'),('C1_45','c45')]:
        put(k+'N',s2['strobe'][stage]['final'],'step2_metrics/strobe/'+stage+'/final',',d')
    a=pd.DataFrame(s3['mortality']);a=a.query("engine in ['PE','Cox'] and model=='A' and disease in @D")
    for k,pfx in zip(K,['h','w','c','e']):
        b=pick(a,k);sel=b[b.contrast=='total'];put(pfx+'up',int(sum(sel.lo>0)),f'step3_metrics/mortality/{k}/eight paired lower log limits >0','d')
        if pfx in ('h','w'):
            assert len(sel)==len(D) and sel.disease.is_unique
            for label,value in [('MinRHR',sel.ratio.min()),('MaxRHR',sel.ratio.max())]:
                put(pfx+label,value,f'step3_metrics/mortality/{k}/shared/core/total/{label}')
        put(pfx+'exup',int(sum(b[b.contrast=='exclusion'].ratio>1)),f'step3_metrics/mortality/{k}/exclusion >1','d')
        for ds in D:
            v=b[b.disease==ds].set_index('contrast');r=v.loc['total'];src=f'step3_metrics/mortality/{k}/{ds}/core/'
            for z0,y in [('r',r.ratio),('lo',r.ratio_lo),('hi',r.ratio_hi),('ref',v.loc['beta_ref'].ratio),('harm',v.loc['beta_harm'].ratio),('ex',v.loc['exclusion'].ratio)]:
                put(pfx+ds+z0,y,src+z0)
            if 'shapley01' in v.index:
                up=v.loc['shapley01'].estimate;dn=v.loc['shapley10'].estimate
                put(pfx+ds+'can',cancel(up,dn),src+'1-abs(total)/(abs(up)+abs(down)), %','.1f')
                put(pfx+ds+'up',up,src+'shapley01');put(pfx+ds+'dn',dn,src+'shapley10')
    rr=a.iloc[0];conf=round(100*(2*student.cdf((rr.hi-rr.estimate)/rr.se,rr.df)-1));put('conf',conf,'step3_metrics/mortality/Rubin CI width and df','d')
    for k,pfx in [('HRS_W10','h'),('HRS_W7','w'),('CHARLS_W1','c')]:
        for st in ['early','survivor']:
            r=s1['T0'][k]['shared8_person'][st]
            rate=r['backflag_any']/r['known8']
            assert abs(100*rate-r['pct'])<.001
            put(pfx+st+'Rate',rate,f'step1_audit_metrics/T0/{k}/shared8_person/{st}/backflag_any per known8','.1%')
            for f,fmt in [('pct','.3f'),('backflag_any',',d'),('known8',',d')]:put(pfx+st+f,r[f],f'step1_audit_metrics/T0/{k}/shared8_person/{st}/{f}',fmt)
    for k,pfx in [('H10','h'),('H7','w'),('C1','c')]:
        for term in ['followup_waves','proxy_switch','multimorbidity']:
            r=next(x for x in s2['models'][k] if x['outcome']=='any' and x['effect']=='aPR' and x['model']==2 and x['term']==term)
            put(pfx+term,r['estimate'],f'step2_metrics/models/{k}/any/adjusted Poisson/{term}')
    for k,pfx in zip(K[:3],['h','w','c']):
        g=pd.DataFrame(s4['tables']['step4a_competing_risk_decomp']).query("contrast=='total' and cohort==@k")
        fg=g[g.engine=='FG'];put(pfx+'low',int(sum(fg.ratio<1)),f'step4_metrics/competing/{k}/FG<1','d');put(pfx+'high',int(sum(fg.ratio>1)),f'step4_metrics/competing/{k}/FG>1','d')
        for p,n in [('FG','fg'),('CSdeath','comp'),('CSevent','event')]:put(pfx+n,float(g[g.engine.str.startswith(p)].ratio.median()),f'step4_metrics/competing/{k}/{p}/median')
        v=pd.DataFrame(s4['mechanism']['wald']);v=v[(v.cohort==k)&(v.period==('first_vs_120' if pfx=='w' else 'first_vs_72'))];put(pfx+'earlyhigher',int(sum(v.estimate>0)),f'step4_metrics/mechanism/wald/{k}/early higher','d');put(pfx+'earlypos',int(sum(v.lo>0)),f'step4_metrics/mechanism/wald/{k}/CI>0','d')
        for te in ['fi30','fibin']:
            v=pd.DataFrame(s4['tables']['step4d_sensitivity_stress_matrix']).query("cohort==@k and test==@te and contrast=='total'");put(pfx+te,v.ratio.median(),f'step4_metrics/sensitivity/{k}/{te}/median')
    put('ncomb',len(fg),'step4_metrics/competing/one cohort/FG/grid','d');put('nshared',len(D),'step2_metrics/rates/shared disease matrix','d')
    v=pd.DataFrame(s4['tables']['step4b_wave_depth_drift']).query("contrast=='total' and disease in @D")
    for k,p in zip(K,'hwce'):
        for ver,g in pick(v,k).groupby('version'):put(p+ver,g.ratio.median(),f'step4_metrics/drift/{k}/{ver}/median')
    b=s2['bug'];put('wrong',b['distinct_people_wrong'],'step2_metrics/bug/distinct_people_wrong',',d');put('missed',b['distinct_people_missed'],'step2_metrics/bug/distinct_people_missed',',d');put('bugN',b['direct_decision_differences']['final_r1']['changed'],'step2_metrics/bug/final_r1/changed',',d')
    for wave in (2,3):
        put(f'bugW{wave}',b['direct_decision_differences'][f'final_r{wave}']['changed'],f'step2_metrics/bug/direct_decision_differences/final_r{wave}/changed',',d')
    for j,n in enumerate(b['source_lines']):put('line'+str(j),n,'step2_metrics/bug/source_lines/'+str(j),'d')
    inv=js(audit/'file_inventory.json');put('do_hash',next(x['sha256'] for x in inv['isolated'] if x['path'].endswith('H_CHARLS_D_do_file.do')),'file_inventory/isolated/H_CHARLS_D_do_file.do','s')
    for k,row in s4['proxy_observation'].items():
        put('proxy'+k,100*row['unknown']/row['live'],'step4_metrics/proxy_observation/'+k,'.1f')
    st=pd.DataFrame(s4['tables']['step4d_sensitivity_stress_matrix'])
    threshold_tag, = [tag for tag in st.test.unique() if re.fullmatch(r'fi\d{2}',tag)]
    strict_fi = int(threshold_tag[2:]) / 100
    report = (out/'step4_mechanism_and_sensitivity_report.md').read_text()
    assert f'FI v2 ≥{strict_fi:.2f}' in report
    put('strictFI',strict_fi,'step4_metrics/tables/step4d_sensitivity_stress_matrix/test/'+threshold_tag+' (hundredths); checked against Step 4 FI v2 threshold','.2f')
    for wi,p in [('extended','ext'),('official','off')]:
        z=st.query("test=='self_only' and cohort=='charls_w1' and window==@wi and contrast=='total'");put(p+'min',int(z.N.min()),'step4_metrics/self_only/'+wi+'/min',',d');put(p+'max',int(z.N.max()),'step4_metrics/self_only/'+wi+'/max',',d')
    for k,r in s3['mortality_window_counts'].items():put(k+'dead',r['death'],'step3_metrics/mortality_window_counts/'+k+'/death',',d')
    for k,z in s3['fi']['cohorts'].items():put(k+'prev',z['baseline']['v2']['pct'],'step3_metrics/fi/cohorts/'+k+'/baseline/v2/pct','.1f')
    put('items',len(s3['fi']['items']),'step3_metrics/fi/items length','d');put('required',s3['fi']['required'],'step3_metrics/fi/required','d')
    book=js(root/'config/codebook_locked.json')
    for cohort,key in [('HRS','hrsDepCut'),('CHARLS','charlsDepCut')]:
        rule=re.search(cohort+r' CESD≥(\d+)/\d+',book['incident'])
        put(key,int(rule[1]),'codebook_locked/incident/'+cohort+'/primary CES-D threshold','d')
    assert s3['mice']['hrs_w7']['iterations']==s3['mice']['hrs_w10']['iterations']
    for key,cohort in [('hrsIter','hrs_w10'),('charlsIter','charls_w1')]:
        put(key,s3['mice'][cohort]['iterations'],f'step3_metrics/mice/{cohort}/iterations','d')
    windows=pd.DataFrame(s4['tables']['step4a_time_split_mortality'])
    def boundaries(cohort):
        periods=windows[windows.cohort==cohort].period.unique()
        return sorted({int(n) for p in periods if re.fullmatch(r'\d+-(?:\d+|Inf)',p) for n in p.split('-') if n!='Inf'})
    common=boundaries('hrs_w10')
    late=boundaries('hrs_w7')
    assert common==boundaries('charls_w1') and len(common)==3 and late[:-1]==common
    for key,value,cohort in [('timeStart',common[0],'hrs_w10'),('timeMiddle',common[-1],'hrs_w10'),('timeLate',late[-1],'hrs_w7')]:
        put(key,value,f'step4_metrics/tables/step4a_time_split_mortality/{cohort}/period','d')
    put('threshold',float(re.search(r'≥([.\d]+)',book['FI']['score'])[1]),'codebook_locked/FI/score','.2f')
    put('agemin',int(re.search('analysis(\\d+)',book['scope'])[1]),'codebook_locked/scope/analysis age','d')
    put('cut',int(re.search(r'0–(\d+)',s1['definitions']['early'])[1]),'step1_audit_metrics/definitions/early','d')
    put('M',s3['mice']['hrs_w10']['M'],'step3_metrics/mice/hrs_w10/M','d');boot=[*s3['bootstrap']['mortality'],*s3['bootstrap']['finegray'].values()]
    for k,x,fmt in [('checks',len(boot),'d'),('B',boot[0]['B'],'d'),('bmin',min(t['ratio'] for t in boot),'.3f'),('bmax',max(t['ratio'] for t in boot),'.3f')]:put(k,x,'step3_metrics/bootstrap/'+k,fmt)
    put('rhat',max(max(m['Rhat'].values()) for m in s3['mice'].values()),'step3_metrics/mice/max Rhat','.3f')
    sim=s4['simulation'];put('runs',sim['repetitions'],'step4_metrics/simulation/repetitions',',d')
    g=pd.DataFrame(s4['tables']['step4c_simulation_grid']);put('simN',int(g.N.unique().item()),'step4_metrics/simulation grid/N',',d');put('prev',g.p0.unique().item(),'step4_metrics/simulation grid/p0','.2f');put('truehr',g.trueHR.unique().item(),'step4_metrics/simulation grid/trueHR','.2f')
    fit_counts = {r['n'] for r in sim['fit'] if r['dgm']==3}
    fit_count, = fit_counts
    assert fit_count == len(D)
    put('fitConditions',fit_count,'step4_metrics/simulation/fit/DGM3/n (both cohorts)','d')
    for r in sim['fit']:
        if r['dgm']==3:put('fit'+r['cohort'],r['R2'],'step4_metrics/simulation/fit/'+r['cohort']+'/DGM3')
    for k,p in [('hrs_w10','h'),('hrs_w7','w')]:
        a=pd.DataFrame(s4['mechanism']['ph_summary']).query("cohort==@k");put(p+'chi',int(sum(a.median_chi2_change>0)),f'step4_metrics/ph_summary/{k}/change>0','d')
    for k in ['chibpcan','cheartcan','proxy5','proxy6']:
        r=vals[k]
        put(k+'_pct',r['value']/100,r['source']+'; proportion displayed as percent','.1%')
    return vals

