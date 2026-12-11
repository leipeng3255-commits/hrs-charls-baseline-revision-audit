from step5_common import *
from matplotlib.lines import Line2D
def f1():
    f=page(9.36);title(f,.11,'A','Direction of baseline disease revision');legend(f,.45)
    a=ax(f,1.54,1.03,5.27,2.32)
    for j,k in enumerate(['H10','H7','C1']):
        q=pd.DataFrame(s2['rates'][k]).query("stratum=='全部'").set_index('disease').loc[D]
        y=np.arange(len(D))+(j-1)*.23
        for v in [-q.up_rate,q.down_rate]:a.barh(y,v,height=.19,color=colors[j])
    a.axvline(0,color=gray,lw=.7);labels(a,[names[d] for d in D]);style(a)
    a.xaxis.set_major_formatter(FuncFormatter(lambda x,p:f'{abs(x):.0f}'))
    a.set_xlabel('← Backfill among baseline negatives (%)        Denial among baseline positives (%) →')
    title(f,3.96,'B','Any shared-condition revision by survival status')
    a=ax(f,1.54,4.59,3.05,1.11)
    for j,k in enumerate(['HRS_W10','HRS_W7','CHARLS_W1']):
        q=s1['T0'][k]['shared8_person']
        for l,(id,m) in enumerate([('early','o'),('survivor','D')]):
            v=q[id];a.plot(v['pct'],j,m,ms=5,color=colors[j],mfc='white' if l==0 else colors[j])
            txt(f,4.71+l*1.14,4.59+(j+.58)/3.16*1.11-.11,f"{v['pct']:.2f}%\n{v['backflag_any']:,}/{v['known8']:,}",fontsize=8)
    txt(f,4.71,4.38,'Early death');txt(f,5.85,4.38,'Survived')
    labels(a,short[:3]);style(a);a.set_xlabel('Revision (%)');txt(f,1.54,6.18,'○ Death ≤24 mo      ◆ Alive >24 mo')
    txt(f,.35,6.45,'Survival comparison includes all baseline ages with known shared-condition flags.')
    title(f,6.83,'C','Correlates of any baseline revision')
    txt(f,.42,7.14,'Adjusted for follow-up interviews and self/proxy switch (Model 2)')
    a=ax(f,2.37,7.47,4.42,1.46)
    terms=['followup_waves','proxy_switch','multimorbidity','cognition_z','age10']
    for j,k in enumerate(['H10','H7','C1']):
        d=pd.DataFrame(s2['models'][k]).query("effect=='aPR' and outcome=='any' and model==2").set_index('term')
        for i,t in enumerate(terms):
            r=d.loc[t];forest(a,r.estimate,r.lower,r.upper,i+(j-1)*.22,colors[j])
    labels(a,['Additional follow-up interview','Self/proxy interview switch','Multimorbidity (≥2 conditions)','Cognition (per SD)','Age (per decade)']);ratio(a)
    a.set_xlabel('Adjusted prevalence ratio (95% CI)')
    save(f,'Figure1_revision_epidemiology')
def f2():
    f=page(7.5);legend(f,.15,4)
    title(f,.77,'A','Paired mortality RHR');title(f,.77,'B','Directional decomposition',3.52)
    a=ax(f,1.32,1.52,2.03,4.93);b=ax(f,5.05,1.52,1.31,4.93)
    for j,k in enumerate(K):
        v=pick(mort,k)
        for i,d in enumerate(D):
            p=one(v,disease=d,contrast='total');q=one(v,disease=d,contrast='exclusion');y=i+(j-1.5)*.19
            forest(a,p.ratio,p.ratio_lo,p.ratio_hi,y,colors[j]);a.plot(q.ratio,y,marker='D',ms=3.5,mfc='white',mec=purple,ls='none')
    labels(a,[names[d] for d in D]);ratio(a,ticks=[.8,1,1.25,1.6,2]);a.set_xlabel('Mortality RHR (log scale)')
    v=pick(mort,K[2]);ds=D+['asthma','dyslip','dyslip_bugfixed']
    txt(f,6.46,1.24,'Net RHR',weight='bold')
    for i,d in enumerate(ds):
        for c,t,offset in [(up,'shapley01',-.13),(down,'shapley10',.13)]:
            r=one(v,disease=d,contrast=t);b.barh(i+offset,r.estimate,height=.18,color=c,alpha=.69);forest(b,r.estimate,r.lo,r.hi,i+offset,c)
        q=one(v,disease=d,contrast='total');b.plot(q.estimate,i,'D',color='black',ms=3)
        b.text(1.08,i,f'{q.ratio:.3f}',transform=b.get_yaxis_transform(),va='center')
    labels(b,[names[d] for d in ds]);b.axvline(0,color=gray,lw=.65);style(b);b.set_xlabel('Change in log HR')
    txt(f,.16,7.02,'● Official (95% CI)    ◇ Exclude disputers',color=gray);txt(f,3.52,7.02,'● Backfill',color=up);txt(f,4.51,7.02,'● Denial',color=down);txt(f,5.48,7.02,'◆ Net change')
    txt(f,3.52,1.08,'China Harmonized CHARLS (2011–2018)')
    save(f,'Figure2_mortality_distortion_shapley')
def f3():
    f=page(10.45);title(f,.10,'A','Incident nonfatal outcomes by disease');legend(f,.43)
    q=four('a_competing_risk_decomp').query("contrast=='total'");fg=q[q.engine=='FG']
    cmap=LinearSegmentedColormap.from_list('bias',['#70a6cb','white','#da8977']);norm=TwoSlopeNorm(1,.74,1.26)
    for j,k in enumerate(K[:3]):
        a=ax(f,1.33+j*1.85,1.13,1.74,2.09);a.set_title(short[j],pad=5)
        frame0=fg[fg.cohort==k].set_index(['disease','outcome'])
        arr=np.array([[frame0.loc[d,o].ratio for o in O] for d in D])
        a.pcolormesh(np.arange(5)-.5,np.arange(9)-.5,arr,cmap=cmap,norm=norm,edgecolors='#d6dbdd',linewidth=.4)
        for i,d in enumerate(D):
            for h,o in enumerate(O):
                r=frame0.loc[d,o];a.text(h,i,f'{r.ratio:.2f}'+('*' if r.lo>0 or r.hi<0 else ''),ha='center',va='center')
        a.set_yticks(range(8),[names[d] for d in D] if j==0 else []);a.set_ylim(7.5,-.5);a.set_xticks(range(4),['FI','ADL','IADL','Dep.']);a.tick_params(length=0)
    txt(f,.15,3.56,'Fine–Gray R-sHR. Blue <1, white =1, red >1.  * 95% CI excludes 1.00. FI threshold ≥0.25.')
    title(f,3.99,'B','Event and competing-death pathways')
    for j,k in enumerate(K[:3]):
        a=ax(f,.57+j*2.23,4.66,1.96,1.63);a.set_title(short[j])
        sub=q[q.cohort==k];limits=(q.ratio.min()*.96,q.ratio.max()*1.04)
        for h,o in enumerate(O):
            for m,(engine,col) in enumerate([('FG',gray),('CSevent',up),('CSdeath',purple)]):
                v=sub[(sub.outcome==o)&sub.engine.str.startswith(engine)].set_index('disease').loc[D].ratio
                pos=h+(m-1)*.24
                a.scatter(pos+np.linspace(-.06,.06,len(v)),v,color=col,s=5,alpha=.62);a.plot([pos-.104,pos+.104],[v.median()]*2,color=col,lw=2)
        a.set_ylim(limits);ratio(a,'y');a.tick_params(labelleft=j==0);a.set_xticks(range(4),['FI','ADL','IADL','Dep.']);a.set_xlim(-.48,3.48)
    txt(f,.56,6.62,'● Fine–Gray',color=gray);txt(f,1.74,6.62,'● Nonfatal cause-specific',color=up);txt(f,3.92,6.62,'● Mortality cause-specific',color=purple)
    txt(f,.56,6.82,'Dots show diseases; horizontal bars show medians.')
    title(f,7.21,'C','Baseline burden and subsequent disability')
    ds=['hibp','heart','lung','arthr','psych'];sv=four('a_severity_gradient')
    for h,(met,lab) in enumerate([('fi_median','Baseline median FI'),('disability_cif48','48-month disability incidence (%)')]):
        a=ax(f,1.40+h*2.89,7.91,2.47,1.79);a.set_title(lab)
        for j,(k,g1,g0) in enumerate([(K[0],'10','11'),(K[1],'10','11'),(K[2],'10','11'),(K[2],'01','00')]):
            for i,d in enumerate(ds):
                vals=[one(sv,cohort=k,group=g,disease=d)[met]*(100 if h else 1) for g in (g0,g1)];y=i+(j-1.5)*.17;c=(colors+[up])[j] if j<3 else up
                a.plot(vals,[y]*2,color=c,lw=.7);a.scatter(vals,[y]*2,facecolor=['white',c],edgecolor=c,s=10,zorder=3)
        labels(a,[names[d] for d in ds] if h==0 else ['']*len(ds));style(a)
    txt(f,.15,10.01,'Open = concordant; filled = revised. Cohort colors: 1→1 vs 1→0. Teal: China 0→0 vs 0→1.')
    save(f,'Figure3_nonfatal_competing_risk_reversal')
def f4():
    f=page(11.48);title(f,.09,'A','Mortality distortion across follow-up');legend(f,.41,4)
    t=four('a_time_split_mortality').query("contrast=='total'")
    for j,k in enumerate(K[:3]):
        a=ax(f,.57+2.22*j,1.26,1.80,1.40);v=t[t.cohort==k];c=colors[j if j<2 else 3]
        p=['0-24','24-72']+(['72-120','120-Inf'] if j==1 else ['72-Inf']);xs=np.arange(len(p))
        for d in D:
            z=v[v.disease==d].set_index('period').loc[p];a.plot(xs,z.ratio,color=c,alpha=.38,lw=.75)
        z=v[v.disease=='lung'].set_index('period').loc[p]
        a.fill_between(xs,z.ratio_lo,z.ratio_hi,color=c,alpha=.12);a.plot(xs,z.ratio,'--',lw=.85,color=c)
        a.plot(xs,v.groupby('period').ratio.median()[p],'-o',color=c,lw=2,ms=3);a.set_title(short[j] if j<2 else 'China extended');a.set_xticks(xs,[v.replace('-Inf','+').replace('-','–') for v in p],rotation=17)
        lim=(min(.94,v.ratio.min(),z.ratio_lo.min())*.97,max(1.04,v.ratio.max(),z.ratio_hi.max())*1.03);a.set_ylim(lim);ratio(a,'y')
    txt(f,.16,3.20,'Months since baseline. Thick line: eight-disease median. Dashed line and 95% CI: chronic lung disease.')
    title(f,3.58,'B','Revision depth with follow-up held fixed')
    v=four('b_wave_depth_drift').query("contrast=='total' and disease!='dyslip_bugfixed'")
    for h,keys in enumerate([K[:2],K[2:]]):
        a=ax(f,.58+h*3.46,4.23,2.95,1.34)
        for k in keys:
            z=pick(v,k).groupby('version').ratio;seq=sorted(z.groups,key=lambda s:99 if s=='all_f6' else int(s[1:]));xx=[10 if s=='all_f6' else int(s[1:]) for s in seq]
            c=colors[K.index(k)];a.plot(xx,z.median()[seq],'-o',lw=1.5,ms=3,color=c);a.fill_between(xx,z.quantile(.25)[seq],z.quantile(.75)[seq],color=c,alpha=.14)
        if h==0:a.set_xticks([1,2,3,4,6,9,10],['1','2','3','4','6','9','Final']);a.set_title('US releases · waves after baseline')
        else:a.set_xticks(xx,['W2','W3','W4']);a.set_title('China releases · official and extended')
        ratio(a,'y')
    ch=pick(v,'ce').pivot(index='disease',columns='version',values='ratio');n=(ch.k3>ch.k2).sum()
    txt(f,.16,5.94,f'Median and IQR. W3: 0→1 surge. W4: 0→1 halted; RHR rose in {n}/{len(ch)} shared diseases.')
    title(f,6.83,'C','Mechanistic Proof-of-Concept')
    an=four('c_dgm_comparison');gr=four('c_simulation_grid');p0=gr.p0.unique().item();hr=gr.trueHR.unique().item()
    gate=int(next(s.split('-')[0] for s in t.period if s.startswith('24-')))
    txt(f,.16,6.61,f'{gate}-month survival gate; baseline prevalence {p0:.2f}; true HR {hr:.2f}.')
    v=an[(an.p0==p0)&(an.trueHR==hr)]
    for h,(met,title0) in enumerate([('RHR_harm','C1   Mean RHR'),('coverage_true','95% CI coverage of true HR (%)')]):
        a=ax(f,.57+h*3.46,7.20,2.95,1.07)
        for j,((k,d),z) in enumerate(v.groupby(['cohort','disease'],sort=False)):
            z=z.sort_values('dgm');a.plot(z.dgm,z[met]*(100 if h else 1),'-',color={'lung':colors[0],'hibp':up,'cancr':down}[d],marker=['o','s','D'][j],ms=3)
        a.set_xlim(.76,3.30);a.set_xticks([1,2,3],['Random','Survival gate','+ Severity']);a.set_title(title0)
        if h:style(a,'y')
        else:ratio(a,'y',ticks=[.92,.96,1,1.04])
    txt(f,.56,8.61,'● US lung',color=colors[0]);txt(f,1.77,8.61,'● China hypertension',color=up);txt(f,3.78,8.61,'● China cancer',color=down)
    txt(f,.15,8.97,'C2   Conceptual 24-month gate phase diagram; not a cross-disease predictive fit',weight='bold')
    mapping=pd.DataFrame(s4['simulation']['mapping'])
    for j,(k,m) in enumerate([(K[0],2),(K[0],3),(K[2],2),(K[2],3)]):
        a=ax(f,.51+j*1.72,9.57,1.19,.92);s=gr[(gr.cohort==k)&(gr.dgm==m)].pivot(index='p10',columns='p01',values='RHR_harm')
        lo,hi=gr.RHR_harm.min(),gr.RHR_harm.max()
        surface=a.contourf(s.columns,s.index,s.values,levels=np.r_[np.arange(.845,.996,.01),1.005,np.arange(1.015,1.116,.01)],cmap=LinearSegmentedColormap.from_list('centered',[(0,'#2878a6'),(.499,'white'),(.501,'white'),(1,'#c54c40')],N=1001),norm=TwoSlopeNorm(1,.85,1.10),extend='both')
        cs=a.contour(s.columns,s.index,s.values,levels=[1],colors='black',linewidths=1);a.clabel(cs,fmt='%.2f',fontsize=8)
        ob=mapping[(mapping.cohort==k)&(mapping.dgm==m)]
        a.scatter(ob.p01_obs,ob.p10_obs,s=12,marker='o',facecolors='white',edgecolors=colors[K.index(k)],lw=.9,zorder=3,clip_on=False)
        a.set_title(('US' if j<2 else 'China')+f' · DGM {m}');a.set_xlabel('P(0→1)');a.set_xticks([0,.07,.14]);a.set_yticks([0,.2,.4]);a.set_ylabel('P(1→0)' if not j else '')
    cb=f.colorbar(surface,cax=ax(f,1.77,11.02,3.8,.09),orientation='horizontal',ticks=[.85,.90,.95,1.,1.05,1.10],format='%.2f')
    txt(f,.16,10.99,'Simulated RHR')
    save(f,'Figure4_mechanisms_drift_simulation')
if __name__=='__main__':
    fig.mkdir(exist_ok=True)
    for fn in (f1,f2,f3,f4):fn();print(fn.__name__,flush=True)
