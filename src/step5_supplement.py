"""Supplementary data and paginated Word layouts; called by script 15."""
def supplement(api):
    globals().update(api)
    variables={'education':'Education','married':'Married or partnered','race':'Race/ethnicity','hukou':'Household registration (hukou)','smoke_ever':'Ever smoked','drink_ever':'Ever drank alcohol','bmi_v2':'Body mass index','self_health_v2':'Self-rated health','cognition_z':'Standardized cognition score','proxy_baseline':'Proxy interview at baseline'}
    engines={'Cox':'Cox','PE':'Piecewise exponential','midCox':'Midpoint Cox','FG':'Fine–Gray','CSdeath_PE':'Cause-specific death','CSdeath_Cox':'Cause-specific death','CSevent_PE':'Cause-specific incident event','CSevent_Cox':'Cause-specific incident event'}
    columns={'Nref':'Reference risk-set size','events_ref':'Events in reference risk set','N':'Participants','M':'Imputations','se':'Standard error','lo':'Lower confidence limit','hi':'Upper confidence limit','ratio_lo':'Lower ratio limit','ratio_hi':'Upper ratio limit','beta_reference':'Reference log hazard ratio','engine':'Estimator','model':'Adjustment set','df':'Degrees of freedom'}
    d=document();wb=wb0();d.add_heading('Supplementary Tables S1–S8',0)
    d.add_paragraph('Revision, follow-up, and outcome definitions follow the frozen analytic releases. Brackets around model estimates give paired 95% confidence intervals. The companion workbook retains the numerical estimates and uncertainty fields at source precision.')
    def start(n,title):
        if n>1:d.add_page_break()
        d.add_heading(f'S{n}. '+title,1)
    def raw(n,df):
        # Numeric cells stay numeric; unbounded Rubin degrees of freedom are labeled.
        df=df.copy()
        if "model" in df:df["model"]=df.model.replace(adjustment)
        df=df.replace({"fi_v2":"Incident frailty","anchor":"Disease calibration",**engines,**variables})
        a=wb.create_sheet(n);a.append([columns.get(c,c.replace("_"," ").capitalize()) for c in df.columns]);a.freeze_panes='D2';a.sheet_view.showGridLines=False
        for row in df.itertuples(index=False,name=None):
            a.append([None if pd.isna(v) else ('Infinity' if isinstance(v,float) and np.isinf(v) else v) for v in row])
        for j,col in enumerate(df.columns,1):
            if 'pct' in col.lower() or 'percent' in col.lower():
                for i in range(2,a.max_row+1):
                    cell=a.cell(i,j)
                    if col=='relative_log_pct' and 'beta_reference' in df and abs(df.iloc[i-2]['beta_reference'])<0.10:
                        cell.value='—†'
                    else:cell.number_format='0.0'
        for cell in a[1]:cell.font=Font(name='Arial',size=9,bold=True);cell.border=Border(top=Side(style='medium'),bottom=Side(style='thin'))
        for cell in a[a.max_row]:cell.border=Border(bottom=Side(style='medium'))
        for j,c in enumerate(df.columns,1):a.column_dimensions[get_column_letter(j)].width=min(44,max(len(c)+2,14))
        a.auto_filter.ref=a.dimensions
    def small(name,title,cols,rows,note=''):
        block(d,wb,name,title,cols,rows,note)
    start(1,'Frailty-index item alignment and baseline missingness')
    fi=s3['fi'];original={r['item']:r for r in s2['fi_alignment']};rr=[]
    for k in fi['items']:
        r=original.get(k,{});us=r.get('HRS','r{w}'+k);ch=r.get('CHARLS','r{w}'+k)
        ch={'shlt':'r{w}shlt; W1 da001/da002','eyefr':'W1–4 da033; W6 da057','eyenr':'W1–4 da034; W6 da058'}.get(k,ch)
        rr.append([k,us,ch,*[z(100*fi['cohorts'][label]['missing_by_item'][k],1) for label in ['hrs_w10_2010','hrs_w7_2004','charls_w1_2011']]])
    small('S1 FI items','Observed-item denominators',['Item','HRS field','CHARLS field','US 2010 missing (%)','US 2004 missing (%)','China missing (%)'],rr,f"{len(rr)} items; at least {fi['required']} observed items are required per wave. Ordinal self-ratings and sensory items use graded deficits. Recall uses the proportion incorrect. W5 vision items are unavailable.")
    start(2,'Imputation convergence and paired standard-error validation')
    rr=[]
    for k,m in s3['mice'].items():
        for var,rhat in m['Rhat'].items():rr.append([nm(k),variables[var],m['methods'][var],m['M'],m['iterations'],z(rhat,5)])
    small('S2 convergence','Final chain diagnostics',['Cohort','Variable','Method','Chains','Iterations','R-hat'],rr,'Imputation methods: pmm, predictive mean matching; logreg, logistic regression; polyreg, polytomous logistic regression.')
    rr=[];boot=s3['bootstrap']
    for v in [*boot['mortality'],*boot['finegray'].values()]:
        rr.append([nm(v['cohort'],v['window']),names[v['disease']],('Incident frailty' if v['outcome']=='fi_v2' else 'Mortality'),engines[v['engine']],v['B'],z(v['analytic_se'],5),z(v['bootstrap_se'],5),z(v['ratio'],4)])
    small('S2 bootstrap','Paired household bootstrap',['Cohort','Disease','Outcome','Engine','Draws','Analytic SE','Bootstrap SE','SE ratio'],rr)
    endpoints=dict(zip(O,on));endpoints.update(dep_sens='Depressive symptoms (sensitivity threshold)',mort='All-cause mortality')
    contrasts={'beta_ref':'Reference HR','beta_harm':'Official HR','beta_excl':'Exclusion HR','beta_only01':'Backfill-only HR','beta_only10':'Denial-only HR','beta_official':'Uncorrected HR','beta_cum':'Cumulative HR','total':'Official / ref','exclusion':'Exclude / ref','shapley01':'Backfill Δβ','shapley10':'Denial Δβ','cumulative':'Cumulative / ref','official_minus_fixed':'Official / corrected'}
    for n,fname in [(3,'step3_mortality_distortion'),(4,'step3_secondary_outcomes_distortion')]:
        start(n,'All-cause mortality models' if n==3 else 'Nonfatal incidence and competing-death models')
        a=frame(fname);raw(f'S{n} estimates',a)
        d.add_paragraph('Each block covers all available diseases and adjustment sets. Extended adjustment adds baseline health, cognition, and proxy status. HR columns describe individual versions, ratio columns compare versions, and Shapley columns are log differences. For Fine–Gray estimates, HR denotes a subdistribution hazard ratio. The workbook reports participant and event counts for the prospective reference risk set.')
        for (k,wi,o,e),g in a.groupby(['cohort','window','outcome','engine'],sort=False):
            tag=nm(k,wi)+' · '+endpoints[o]+' · '+engines[e]
            for typ,allowed in [('Version-specific effects',[c for c in contrasts if c.startswith('beta_')]),('Paired contrasts',[c for c in contrasts if not c.startswith('beta_')])]:
                cs=[c for c in allowed if c in set(g.contrast)]
                head(d,tag+' · '+typ)
                rows=[]
                for ds in sorted(g.disease.unique(),key=lambda v:(D.index(v) if v in D else 9,v)):
                    for mod in ['U','A','B']:
                        b=g[(g.disease==ds)&(g.model==mod)].set_index('contrast')
                        t=b.loc['total'];e0=b.loc['exclusion']
                        rows.append([names[ds],adjustment[mod],f"{nint(t.N)}/{nint(t.events)}",f"{nint(e0.N)}/{nint(e0.events)}",*[ci(b.loc[c],c.startswith('shapley')) if c in b.index else '—' for c in cs]])
                wordtable(d,['Disease','Set','N/events','Excl. N/events',*[contrasts[v] for v in cs]],rows)
    start(5,'Time windows and proportional hazards diagnostics')
    a=four('a_time_split_mortality');raw('S5 time windows',a)
    for (k,t),g in a.groupby(['cohort','contrast'],sort=False):
        head(d,nm(k,'extended' if k=='charls_w1' else 'official')+' · '+t.replace('_',' '))
        v=g.pivot(index='disease',columns='period',values='estimate');cols=list(v.columns)
        wordtable(d,['Disease',*cols],[[names[ds],*[ci(one(g,disease=ds,period=p),t!='total') for p in cols]] for ds in D])
    ph=pd.DataFrame(s4['mechanism']['schoenfeld']);raw('S5 Schoenfeld by MI',ph)
    ps=pd.DataFrame(s4['mechanism']['ph_summary'])
    small('S5 Schoenfeld summary','Exposure-specific Schoenfeld tests across imputations',['Cohort','Disease','Prospective χ²','Official χ²','Median Δχ²','Prospective P','Official P'],[[nm(v.cohort),names[v.disease],z(v.median_chi2_pre),z(v.median_chi2_harm),z(v.median_chi2_change),pc(v.pre_median_p),pc(v.harm_median_p)] for v in ps.itertuples()])
    start(6,'Version depth at fixed mortality follow-up')
    a=four('b_wave_depth_drift');raw('S6 version drift',a)
    for (k,wi),g in a.groupby(['cohort','window'],sort=False):
        head(d,nm(k,wi));rows=[]
        for (ds,ver),b in g.groupby(['disease','version'],sort=False):
            v=b.set_index('contrast');t=v.loc['total'];rows.append([names[ds],ver,nint(t.N),nint(t.n_up),nint(t.n_down),ci(t),'—†' if abs(t.beta_reference)<.10 else z(t.relative_log_pct,1),*[ci(v.loc[c],True) if c in v.index else '—' for c in ('shapley01','shapley10')]])
        wordtable(d,['Disease','Version','Paired N','Backfill n','Denial n','RHR [95% CI]','Log shift (%)','Backfill Δβ [95% CI]','Denial Δβ [95% CI]'],rows)
    start(7,'Mechanistic simulation and grid calibration')
    d.add_paragraph('DGM 1 permits random revision; DGM 2 requires survival to the revision interview; DGM 3 adds severity-dependent selection. Coverage targets the true conditional HR. Over- and underestimation compare the revised with the original exposure in the same simulated sample.')
    for name,table in [('S7 calibration','c_dgm_comparison'),('S7 phase grid','c_simulation_grid')]:
        a=four(table);raw(name,a)
        for (k,m),g in a.groupby(['cohort','dgm'],sort=False):
            head(d,nm(k,'extended' if k=='charls_w1' else 'official')+f' · DGM {m} · '+name[3:]);rows=[]
            for v in g.itertuples():rows.append([names.get(v.disease,'Grid'),z(v.p0,2),z(v.trueHR,2),z(v.p01),z(v.p10),v.reps,z(v.RHR_harm),z(v.shapley01),z(v.shapley10),z(v.RHR_excl),z(v.coverage_true),z(v.over_freq),z(v.under_freq)])
            wordtable(d,['Calibration condition','Prev.','True HR','P(0→1)','P(1→0)','Runs','RHR','Δβ₀₁','Δβ₁₀','Excl. RHR','Coverage','Over','Under'],rows)
    raw('S7 observed coordinates',pd.DataFrame(s4['simulation']['mapping']))
    start(8,'Disease-specific sensitivity analyses and coding forensics')
    a=four('d_sensitivity_stress_matrix');raw('S8 sensitivity',a)
    d.add_paragraph(pctwarn()+' Use the official China window as primary evidence for the verified self-response restriction.')
    for (test,k,wi),g in a.groupby(['test','cohort','window'],sort=False):
        head(d,tests[test]+' · '+nm(k,wi));rows=[]
        for (ds,m,lvl),b in g.groupby(['disease','model','level'],sort=False):
            v=b.set_index('contrast');t=v.loc['total'];rows.append([names[ds],adjustment.get(m,'Simplified'),lvl,nint(t.N),z(t.events,1),ci(t),*[ci(v.loc[c],c.startswith('shapley')) if c in v.index else '—' for c in ('shapley01','shapley10','exclusion')]])
        wordtable(d,['Disease','Set','Level','Paired N','Mean events¹','Ratio [95% CI]','Backfill Δβ [95% CI]','Denial Δβ [95% CI]','Exclusion ratio [95% CI]'],rows)
    bug=s2['bug'];rr=[]
    for k,v in bug['distinct_per_target_and_direction'].items():
        target,status,dr=k.split('_');rr.append([f'W{target}',status.title(),dr.replace('to','→'),v])
    small('S8 coding audit','Dyslipidemia revision errors',['Target wave','Error type','Direction','Distinct respondents'],rr,'A respondent can contribute to more than one direction or target. ¹ Subgroup membership can vary over imputations; counts summarize the fitted samples.')
    dif=bug['direct_decision_differences']
    small('S8 replay','Decision counts before and after code correction',['Stage','Comparison','Count'],[[stage.replace('_',' '),label.replace('_',' '),n] for stage,items in dif.items() for label,n in items.items()])
    stem='Supplementary_Tables_S1_to_S8';savepair(d,wb,stem)

