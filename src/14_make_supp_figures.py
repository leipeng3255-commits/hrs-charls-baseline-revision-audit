from step5_common import *
from matplotlib.patches import FancyBboxPatch
def flow():
    f=page(6.90);title(f,.12,'A','Cohort eligibility and follow-up')
    x=.14;w=2.18
    def node(x,y,text,color,w=2.18,h=.44):
        a=ax(f,x,y,w,h);a.axis('off');a.add_patch(FancyBboxPatch((.008,.025),.984,.95,boxstyle='round,pad=0.004,rounding_size=.035',facecolor='#f5f8fa',edgecolor=color,lw=.85));a.text(.5,.5,text,ha='center',va='center',linespacing=1.15)
    for j,(key,lab) in enumerate(zip(['H10','H7','C1'],['hrs_w10_2010','hrs_w7_2004','charls_w1_2011'])):
        x=.14+j*2.31;g=s2['strobe'][key];c=colors[j]
        txt(f,x,.54,cn[j].replace(' (','\n('),weight='bold',color=c)
        seq=[('Baseline interviews','baseline'),('Age ≥50 years','age_eligible'),('Eligible follow-up','valid_followup'),('Primary cohort','final')]
        reasons=[f"Age missing {g['missing_age']:,} · <50 years {g['below_age']:,}",f"Date / prior death {g['excluded_prebaseline_or_date']:,}\nNo follow-up {g['excluded_no_followup']:,}",f"All shared conditions missing {g['all_core_missing']:,}"]
        for i,(t,k) in enumerate(seq):
            y=1.02+i*.91;node(x,y,f"{t}\nN = {g[k]:,}",c)
            if i<3:txt(f,x+.05,y+.48,'↓  '+reasons[i],color=gray)
        rr=g['risk_sets'];rfi=s3['fi']['cohorts'][lab]['baseline']['v2']['risk'];vals=[rfi,rr['adl'],rr['iadl'],rr['dep']]
        txt(f,x,4.22,'↓  Baseline-negative risk sets',color=c)
        for i,(t,n) in enumerate(zip(['Frailty','ADL disability','IADL disability','Depressive symptoms'],vals)):
            node(x,4.55+i*.33,f'{t}   {n:,}',c,h=.30)
    q=s2['strobe']['C1_45'];title(f,6.02,'B','China age-eligibility sensitivity branch')
    txt(f,.15,6.42,f"Same baseline interviews ({q['baseline']:,})  →  Age ≥45 ({q['age_eligible']:,})  →  Eligible follow-up ({q['valid_followup']:,})  →  Cohort ({q['final']:,})")
    save(f,'FigureS1_strobe_flowcharts')
def sens():
    f=page(8.64);title(f,.10,'A','Sensitivity analyses across shared conditions');legend(f,.41,4)
    a=ax(f,2.70,1.12,4.08,3.73)
    st=four('d_sensitivity_stress_matrix').query("contrast=='total'")
    groups=[('early_wave','hrs_w4','1998 baseline'),('adjustment','hrs_w7','2004 baseline'),('early_wave','hrs_w8','2006 baseline'),('adjustment','hrs_w10','2010 baseline'),('survey',None,'Survey weights'),('self_only',None,'Verified self-response'),('cumulative',None,'Cumulative prospective history'),('adjustment',None,'Unadjusted'),('adjustment',None,'Core adjusted'),('adjustment',None,'Extended adjusted'),('age',None,'Age interaction'),('sex',None,'Sex interaction'),('education',None,'Education interaction'),('age45',None,'China age ≥45 years'),('fi30',None,'FI ≥0.30'),('fibin',None,'Binary FI ≥0.25')]
    for i,(test,kk,l) in enumerate(groups):
        v=st[st.test==test]
        if kk:v=v[v.cohort==kk]
        if test=='adjustment':v=v[v.model==({'Unadjusted':'U','Extended adjusted':'B'}.get(l,'A'))]
        v=v[v.level==('interaction' if test in ['sex','age','education'] else 'all')]
        for (k,wi),s in v.groupby(['cohort','window']):
            j=3 if wi=='extended' else K.index(k) if k in K else 0
            q=s.ratio.quantile([.25,.5,.75])
            forest(a,q.loc[.5],q.loc[.25],q.loc[.75],i+(j-1.5)*.18,colors[j],marker='D' if wi=='extended' and test=='self_only' else 'o',open_=wi=='extended' and test=='self_only')
    labels(a,[x[-1] for x in groups]);ratio(a);a.set_xlabel('Median effect ratio (IQR across eight diseases)')
    txt(f,.16,5.33,'Proxy sensitivity: use the official China window as primary evidence.',weight='bold');txt(f,.16,5.55,pctwarn())
    title(f,6.00,'B','Dyslipidemia code audit and directional effects')
    bug=s2['bug'];dd=bug['distinct_per_target_and_direction'];a=ax(f,.60,6.80,2.33,1.03)
    for j,(typ,c) in enumerate([('wrong',down),('missed',colors[0])]):
        a.bar(np.arange(3)+(j-.5)*.34,[dd[f'{i}_{typ}_any'] for i in range(1,4)],width=.33,color=c,label=typ.title())
    a.set_xticks(range(3),['W1','W2','W3']);a.set_ylabel('Respondents');style(a,'y');a.legend(frameon=False,ncol=2,loc='lower left',bbox_to_anchor=(-.09,1.01),borderaxespad=0,handlelength=.9,columnspacing=1)
    b=ax(f,4.48,6.80,2.29,1.03)
    labs=[]
    for j,k in enumerate(K[2:]):
        for h,d in enumerate(['dyslip','dyslip_bugfixed']):
            i=j*2+h;labs.append(('7 y' if j==0 else '12 y')+' · '+('Official' if h==0 else 'Corrected'))
            for off,t,c in [(-.13,'shapley01',up),(.13,'shapley10',down)]:
                r=one(pick(mort,k),disease=d,contrast=t);forest(b,r.estimate,r.lo,r.hi,i+off,c)
    labels(b,labs);b.axvline(0,color=gray,ls='--',lw=.65);style(b);b.set_xlabel('Shapley change in log HR')
    txt(f,4.34,6.51,'● Backfill',color=up);txt(f,5.53,6.51,'● Denial',color=down)
    l=bug['source_lines'];txt(f,.16,8.40,f'Version D source lines {l[0]}–{l[1]} and {l[2]}–{l[3]}. Counts are distinct within each target wave.')
    save(f,'FigureS2_sensitivity_and_bug_forensics')
if __name__=='__main__':flow();sens()
