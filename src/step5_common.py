"""Read the frozen aggregate releases and apply the publication style."""
from pathlib import Path
import json, hashlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
import numpy as np
import pandas as pd
root=Path(__file__).resolve().parents[1]
assert (root/'01_audit').is_dir()
audit=root/'01_audit';out=root/'02_outputs';tab=out/'tables';fig=out/'figures';pub=out/'tables_publication'
def js(p):return json.loads(p.read_text())
s1=js(audit/'step1_audit_metrics.json');s2=js(out/'step2_metrics.json');s3=js(out/'step3_metrics.json');s4=js(out/'step4_metrics.json')
D=['hibp','diab','heart','strok','lung','arthr','cancr','psych']
names=dict(zip(D,['Hypertension','Diabetes','Heart disease','Stroke','Chronic lung disease','Arthritis','Cancer','Psychiatric problems']))
names.update(asthma='Asthma',dyslip='Dyslipidemia (official)',dyslip_bugfixed='Dyslipidemia (corrected)',digest='Digestive disease',liver='Liver disease',kidney='Kidney disease',memry='Memory disorder')
K=['hrs_w10','hrs_w7','charls_w1','ce'];short=['US 2010','US 2004','China 2011','China extended']
cn=['US RAND HRS (2010–2022)','US RAND HRS (2004–2022)','China Harmonized CHARLS (2011–2018)','China CHARLS Extended (2011–2023)']
colors=['#1B4965','#4E79A7','#C0392B','#D97706'];up='#0F766E';down='#C0392B';purple='#6B21A8';gray='#5C677D'
O=['fi_v2','adl','iadl','dep'];on=['Frailty','ADL disability','IADL disability','Depressive symptoms']
WIDTH=180/25.4
def frame(name):return pd.read_csv(tab/(name+'.csv'),dtype={'group':str})
mort=frame('step3_mortality_distortion')
mort=mort[(mort.model=='A')&mort.engine.isin(['Cox','PE'])]
def pick(d,k):
    return d[(d.cohort==('charls_w1' if k=='ce' else k))&(d.window==('extended' if k=='ce' else 'official'))]
def four(key):return frame('step4'+key)
def one(df,**kw):
    for k,v in kw.items():df=df[df[k]==v]
    assert len(df)==1,(kw,len(df))
    return df.iloc[0]
def cancel(a,b):return np.nan if abs(a)+abs(b)==0 else 100*(1-abs(a+b)/(abs(a)+abs(b)))
def pctwarn():
    p=s4['proxy_observation'];v=four('d_sensitivity_stress_matrix').query("cohort=='charls_w1' and window=='extended' and test=='self_only' and contrast=='total'")
    return (f"W5/W6 proxy status unknown for {p['5']['unknown']/p['5']['live']:.1%} / {p['6']['unknown']/p['6']['live']:.1%} of live interviews. "
            f"Extended self-only N = {v.N.min():,}–{v.N.max():,}.")
def pc(x):return '—' if pd.isna(x) else 'P < 0.001' if x<.001 else f'P = {x:.3f}'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'axes.labelsize':8,'axes.titlesize':8,'xtick.labelsize':8,'ytick.labelsize':8,'legend.fontsize':8,'svg.fonttype':'none','pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#87939E','axes.linewidth':.55,'axes.labelcolor':'#172832','text.color':'#172832','xtick.color':'#334653','ytick.color':'#334653','xtick.major.size':2.3,'ytick.major.size':2.3,'axes.formatter.useoffset':False,'savefig.facecolor':'white'})
def page(h):return plt.figure(figsize=(WIDTH,h),facecolor='white')
def ax(f,x,y,w,h):
    H=f.get_figheight();return f.add_axes([x/WIDTH,1-(y+h)/H,w/WIDTH,h/H])
def txt(f,x,y,s,**kw):return f.text(x/WIDTH,1-y/f.get_figheight(),s,va='top',**kw)
def title(f,y,l,s,x=.12):
    txt(f,x,y,l,weight='bold',fontsize=12);txt(f,x+.30,y+.022,s,weight='bold',fontsize=10)
def legend(f,y,n=3):
    for j in range(n):
        x=.15+3.37*(j%2);yy=y+.19*(j//2)
        txt(f,x,yy,'●',color=colors[j]);txt(f,x+.18,yy,cn[j])
def style(a,axis='x'):
    a.set_axisbelow(True);a.grid(axis=axis,color='#d9dfe2',linestyle=(0,(2,3)),lw=.5)
def ratio(a,axis='x',ticks=None):
    if axis=='x':a.set_xscale('log');v=a.xaxis;lim=a.get_xlim();a.axvline(1,color=gray,ls='--',lw=.8,zorder=0)
    else:a.set_yscale('log');v=a.yaxis;lim=a.get_ylim();a.axhline(1,color=gray,ls='--',lw=.8,zorder=0)
    if ticks is None:
        options=np.array([.01,.025,.05,.1,.2,.3,.4,.5,.6,.7,.8,.9,1,1.1,1.2,1.4,1.6,2,2.5,3,4,5,7,10,15,25,50])
        ticks=options[(options>=min(lim))&(options<=max(lim))]
        if len(ticks)>6:
            ix=np.linspace(0,len(ticks)-1,5).round().astype(int);ticks=sorted(set(ticks[ix])|{1})
    v.set_major_locator(FixedLocator(ticks));v.set_major_formatter(FuncFormatter(lambda x,pos:f'{x:.2f}'))
    v.set_minor_locator(NullLocator());style(a,axis)
def save(f,name):
    for ext in ['pdf','svg','png']:f.savefig(fig/(name+'.'+ext),dpi=600 if ext=='png' else 120)
    plt.close(f)
def forest(a,x,lo,hi,y,color,marker='o',open_=False):
    a.plot([lo,hi],[y,y],color=color,lw=.85);a.plot(x,y,marker=marker,ms=3.4,mec=color,mfc='white' if open_ else color,ls='none')
def labels(a,labels,ys=None):
    ys=np.arange(len(labels)) if ys is None else np.array(ys)
    a.set_yticks(ys,labels);a.set_ylim(ys[-1]+.58,ys[0]-.58);a.tick_params(axis='y',length=0)


adjustment={'U':'Unadjusted','A':'Core adjusted','B':'Extended adjusted'}
def publication_baseline():
    """Replace only the two frailty rows. Original descriptive summaries stay immutable."""
    from itertools import combinations
    from copy import deepcopy
    from scipy.stats import kruskal, chi2_contingency
    tables=deepcopy(s2['table1'])
    for k,label,wave in [('H10','hrs_w10_2010',10),('H7','hrs_w7_2004',7),('C1','charls_w1_2011',1)]:
        col=f'fi_v2_w{wave}';path=root/'data_cache'/(label+'_v2.parquet')
        x=pd.read_parquet(path,columns=['analysis50','rewrite_group',col]).query('analysis50')
        gs=tables[k]['group_N'];sets=[x.loc[x.rewrite_group.eq(int(g)),col].dropna() for g in gs]
        assert list(x.rewrite_group.value_counts().sort_index())==list(gs.values())
        for row in tables[k]['rows']:
            if row['variable'] not in ('fi','frail'):continue
            binary=row['variable']=='frail';ys=[s.ge(.25) if binary else s for s in sets]
            counts=np.array([[s.sum(),len(s)-s.sum()] for s in ys]) if binary else None
            row['p']=float(chi2_contingency(counts,correction=False).pvalue if binary else kruskal(*ys).pvalue)
            means=[s.mean() for s in ys];vars_=[m*(1-m) if binary else s.var() for m,s in zip(means,ys)]
            row['max_pairwise_SMD']=max(abs(means[i]-means[j])/np.sqrt((vars_[i]+vars_[j])/2) for i,j in combinations(range(len(ys)),2))
            for g,s in zip(gs,ys):
                row[g]={'valid':len(s),'missing':gs[g]-len(s),**({'n':int(s.sum()),'pct':100*s.mean()} if binary else dict(zip(['p25','median','p75'],s.quantile([.25,.5,.75]))))}
    return tables
