from step2_fi import *
from scipy import stats
from itertools import combinations
import statsmodels.api as sm
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter
KEYS={'H10':('hrs_w10_2010',10),'H7':('hrs_w7_2004',7),'C1':('charls_w1_2011',1)}
LABELS={'age':'年龄，岁','female':'女性','education':'教育','married':'已婚同居或有伴侣','smoke_ever':'吸烟史','drink_ever':'饮酒史','bmi':'BMI，kg/m²','cognition':'即刻与延迟回忆总分','cesd':'CES-D 得分','dep':'抑郁症状','poor_health':'自评健康一般或差','multimorbidity':'至少两项共享慢病','fi':'非疾病 FI','frail':'衰弱','adl':'至少一项 ADL 困难','iadl':'至少一项 IADL 困难','proxy':'基线代理访谈','followup_waves':'后续参加波次数','ever_proxy_switch':'本人和代理发生切换'}
CONT=['age','bmi','cognition','cesd','fi','followup_waves']
def value(x):return float(x) if np.isfinite(x) else None
def records(x):
    return json.loads(x.to_json(orient='records',double_precision=15,force_ascii=False))
def strobe(x,t,threshold):
    masks=[pd.Series(True,index=x.index),x.age.ge(threshold),x.age.ge(threshold)&x.valid_followup,x[f'analysis{threshold}']]
    ns=[int(m.sum()) for m in masks];m=masks[-1]
    return {'baseline':ns[0],'missing_age':int(x.age.isna().sum()),'below_age':int(x.age.lt(threshold).sum()),
        'age_eligible':ns[1],'excluded_prebaseline_or_date':int((masks[1]&~x.baseline_risk).sum()),'excluded_no_followup':int((masks[1]&x.baseline_risk&~x.valid_followup).sum()),
        'valid_followup':ns[2],'all_core_missing':ns[2]-ns[3],'final':ns[3],
        'risk_sets':{s:int((m&x[f'{s}_w{t}'].eq(0)).sum()) for s in ['frail','adl','iadl','dep','dep_sens']}}
def frequency(x,ds,c):
    groups={'全部':pd.Series(True,index=x.index)}
    for k,s in [('年龄',pd.cut(x.age,[49,59,69,79,np.inf],labels=['50–59','60–69','70–79','80+'])),('性别',x.female.map({0:'男',1:'女'})),('教育',x.education.map({1:'高中以下',2:'高中或中专',3:'大专及以上'}))]:
        for v in s.dropna().unique():groups[k+' '+str(v)]=s.eq(v)
        if s.isna().any():groups[k+' 缺失']=s.isna()
    out=[]
    for d in ds:
        p=x[d+('_x_raw' if c else '_x_pre')];h=x[d+'_x_harm'];ok=p.notna()&h.notna()
        for label,m in groups.items():
            n0=int((m&ok&p.eq(0)).sum());n1=int((m&ok&p.eq(1)).sum())
            up=int((m&p.eq(0)&h.eq(1)).sum());dn=int((m&p.eq(1)&h.eq(0)).sum())
            out.append(dict(disease=d,stratum=label,N=int(m.sum()),paired=n0+n1,negative=n0,positive=n1,up=up,down=dn,up_rate=pct(up,n0),down_rate=pct(dn,n1),changed_rate=pct(up+dn,n0+n1)))
    return out
def table(x,t,c):
    g=x.rewrite_group;ids=sorted(g.dropna().unique());groups=[x.loc[g.eq(v)] for v in ids]
    rows=[]
    for var,label in LABELS.items():
        key=f'{var}_w{t}' if f'{var}_w{t}' in x else var
        ys=[u[key].dropna() for u in groups]; iscont=var in CONT
        if iscont:
            p=stats.kruskal(*ys).pvalue if all(len(y)>0 for y in ys) and pd.concat(ys).nunique()>1 else np.nan
            levels=[None]
        else:
            counts=pd.crosstab(x[key],g)
            p=stats.chi2_contingency(counts,correction=False).pvalue if min(counts.shape)>1 else np.nan
            levels=[1,2,3] if var=='education' else [1]
        for level in levels:
            row={'variable':var,'label':label if var!='education' else ['高中以下','高中或中专','大专及以上'][level-1],'p':value(p)}
            vals=[];vari=[]
            for code,y,u in zip(ids,ys,groups):
                if iscont:
                    avg=y.mean();v=y.var();q=y.quantile([.25,.5,.75]);cell=f'{q.iloc[1]:.2f} [{q.iloc[0]:.2f}, {q.iloc[2]:.2f}]'
                    detail={'mean':value(avg),'sd':value(y.std()),'median':value(q.iloc[1]),'p25':value(q.iloc[0]),'p75':value(q.iloc[2])}
                else:
                    n=int(y.eq(level).sum());avg=n/len(y) if len(y) else np.nan;v=avg*(1-avg);cell=f'{n:,}/{len(y):,} ({100*avg:.1f}%)'
                    detail={'n':n,'pct':value(100*avg)}
                vals.append(avg);vari.append(v);row[str(int(code))]={'display':cell,'valid':len(y),'missing':len(u)-len(y),**detail}
            smds=[abs(vals[i]-vals[j])/np.sqrt((vari[i]+vari[j])/2) for i,j in combinations(range(len(ys)),2) if vari[i]+vari[j]>0]
            row['max_pairwise_SMD']=value(max(smds,default=np.nan));rows.append(row)
    return {'group_N':{str(int(k)):int(v) for k,v in g.value_counts().sort_index().items()},'unclassified':int(g.isna().sum()),'rows':rows}
def models(x,t,c):
    vz=x.cognition;df=pd.DataFrame({'age10':x.age/10,'female':x.female,'edu2':x.education.eq(2).astype(float).where(x.education.notna()),'edu3':x.education.eq(3).astype(float).where(x.education.notna()),'married':x.married,'cognition_z':(vz-vz.mean())/vz.std(),'depression':x[f'dep_w{t}'],'poor_health':x.poor_health,'multimorbidity':x.multimorbidity,'followup_waves':x.followup_waves,'proxy_switch':x.ever_proxy_switch})
    outcomes={'any':x.any_rewrite if c else x.rewrite_group}
    if c:outcomes.update(up=x.any_up,down=x.any_down)
    out=[]
    for label,y in outcomes.items():
        for mode in [1,2]:
            X=df.iloc[:,:9] if mode==1 else df
            z=X.assign(outcome=y).dropna();Y=z.pop('outcome');X=sm.add_constant(z)
            assert np.linalg.matrix_rank(X)==len(X.columns)
            for effect,fam in [('aPR',sm.families.Poisson()),('aOR',sm.families.Binomial())]:
                model=sm.GLM(Y,X,family=fam).fit(cov_type='HC0',maxiter=100)
                assert model.converged
                ci=np.exp(model.conf_int())
                for k in z:
                    out.append(dict(outcome=label,model=mode,effect=effect,term=k,N=len(Y),events=int(Y.sum()),estimate=float(np.exp(model.params[k])),lower=float(ci.loc[k,0]),upper=float(ci.loc[k,1]),p=float(model.pvalues[k])))
    return out
def workbook(metrics):
    wb=Workbook();wb.remove(wb.active)
    for key,tab in metrics['table1'].items():
        ws=wb.create_sheet(key);ids=list(tab['group_N']);cn=key=='C1'
        names=['未观察到改写','仅 0→1','仅 1→0','双向'] if cn else ['无 f=6','至少一项 f=6']
        ws.append([key+'  基线特征与后续访谈过程']);ws.append(['指标',*[names[int(i)]+f"  (N={tab['group_N'][i]:,})" for i in ids],'最大 |SMD|','总体 p'])
        for row in tab['rows']:ws.append([row['label'],*[row[i]['display']+('；缺失 '+str(row[i]['missing']) if row[i]['missing'] else '') for i in ids],row['max_pairwise_SMD'],row['p']])
        ws.append(['连续变量为中位数 [P25, P75]；分类变量为 n/有效 N (%)。未加权。'])
        ws.append(['总体 Kruskal–Wallis 或 Pearson χ²；SMD 取最大组对，分类分项按二元水平计算。'])
        ws.freeze_panes='B3';ws.sheet_view.showGridLines=False
        last=len(ids)+3;ws.merge_cells(start_row=1,start_column=1,end_row=1,end_column=last)
        for row in ws.iter_rows(min_row=1,max_row=2):
            for cell in row:cell.fill=PatternFill('solid',fgColor='184558');cell.font=Font(color='FFFFFF',bold=True);cell.alignment=Alignment(vertical='center')
        ws.row_dimensions[1].height=28;ws.row_dimensions[2].height=24
        for i in range(1,last+1):ws.column_dimensions[get_column_letter(i)].width=28 if i<=last-2 else 16
        for r in range(3,3+len(tab['rows'])):
            ws.cell(r,last-1).number_format='0.000';ws.cell(r,last).number_format='[<0.001]"<0.001";0.000'
            if r%2==0:
                for cell in ws[r]:cell.fill=PatternFill('solid',fgColor='EBF3F4')
        ws.print_options.horizontalCentered=True;ws.page_setup.orientation='landscape';ws.sheet_properties.pageSetUpPr.fitToPage=True;ws.page_setup.fitToWidth=1
    path=OUT/'tables/table1_baseline_by_rewrite.xlsx';wb.save(path);assert len(load_workbook(path,read_only=True).worksheets)==3
FI_CN=dict(zip(ADL+IADL+MOB+MOOD+['shlt','imrc','dlrc','mo','yr','slfmem','ser7','phonea','eyefr','eyenr','personal_help'],
 '穿衣 洗澡 吃饭 上下床 如厕 管钱 服药 购物 做热饭 走较长距离 走短距离 从椅子起立 提重物 感到抑郁 做事费力 睡眠不安 愉快感低 孤独 打不起精神 自评健康 即刻回忆 延迟回忆 月份定向 年份定向 自评记忆 连减七 打电话 远视力 近视力 生活自理需帮助'.split()))
def fi_dict(s):
    hs='r{w}'+source(False,s);cs='r{w}'+source(True,s)
    if s in ADL+IADL+MOB+['phonea']:rule='有困难或不能完成=1；拒答和不适用缺失'
    elif s in MOOD:rule='HRS 是=1，CHARLS 至少每周3天=1；愉快反向'
    elif s in ['shlt','slfmem','eyefr','eyenr']:rule='一般或差=1'
    elif s in ['imrc','dlrc']:rule='10词中答对≤3个=1'
    elif s in ['mo','yr']:rule='定向回答错误=1'
    elif s=='ser7':rule='5次减法中正确≤2次=1'
    else:rule='五项基础 ADL 中至少一项需人帮助或不能完成=1；无阳性时要求五项有效'
    raw={'phonea':'W1 未采集；W2–4 db035；W5–6 db018','personal_help':'W1–4 db010–014；W5–6 db001/003/005/007/009 的 3/4','eyefr':'W1–4 da033；W5 未采集；W6 da057','eyenr':'W1–4 da034；W5 未采集；W6 da058'}
    if s=='personal_help':hs='r{w}dressh/bathh/eath/bedh/toilth（对应无困难记0）'
    if s in raw:cs=raw[s]
    extra='W5/W6 原始题按各年标签重编码。'
    if s in MOB:extra='W5–6 缺少等价题。两国步行题距离近似，提重物题为10磅/10斤。'
    return {'item':s,'zh':FI_CN[s],'HRS':hs,'CHARLS':cs,'deficit_rule':rule,'note':extra}
def codebook():
    return {'scope':'基线应答者全表；以 analysis50 筛选主分析，CHARLS analysis45 筛选中国扩展分支。月份用 12×年+月，随访为相对基线月。缺失保留 NA，右删失 R=+Inf。',
    'diseases':ITEMS,'shared':D,'HRS_special':{'W4/W7/W8':'memry','W10':'alzhe/demen；基线无 f 列，无法独立识别未来对该记忆病种的改写'},
    'exposures':{'x_raw':'W1 da007 的1/2转1/0','x_harm':'对应官方基线 e','x_pre':'f=6 回置1；f=5 回置缺失；否则 e','x_prosp_cum':'T0及以前原答0/4为阴性，1/3/.y为阳性并向前累积；卒中2、W4心脏6也为阳性；Alzheimer 7为阴性，demen .s且同波alzhe=1为阳性。','x_01_only/x_10_only':'基于原答仅施加指定方向的成对二元改写','x_excl':'二元前后相等时保留，争议或任一端缺失记缺失','x_harm_k1/k2/k3':'分别在W2/W3/W4重放完成后读取W1状态','x_harm_bugfixed':'仅替换指定更新分支对癌症复核题的引用，其他代码次序相同','dispute_trigger_lag_k':'锚点后首次 f=3 或原答3/4/5，k≤9；trigger_count 记录所有候选；first_trigger_all 含k>9；候选不能唯一归因时见审计','up/down':'疾病的前答与后答均有值时定义；前答阴性/阳性为方向率分母；总率以全部可配对人为分母'},
    'mortality':{'death':'官方窗口内确认死亡=1，末次存活删失=0；剔除基线前死亡及无基线月。HRS截至W16，CHARLS截至W4','death_ext':'中国另纳入W5/W6样本名册及可用阳历Exit资料，截止W6','L/R':'相对实际基线访谈月。精确月 L=R；未知死亡月取最后确认存活访谈至第一次死亡报告。报告月缺失时 R 使用该波中位访谈月，R_strict 使用波末作为保守上界；已知死亡年份可收窄上界。','followup_exact':'确切死亡月或存活者末访月；仅知区间者缺失','followup_mid':'死亡区间中点或存活者末访；不可当作精确事件月。','seg_0/24/72':'分段在险人月与精确死亡归段；区间死亡留空','_ext':'CHARLS 延展至 W6 的同口径列。死亡标志不等同于死因。'},
    'FI':{'items':[fi_dict(s) for s in FI],'score':'30 个二元非诊断条目等权。单波至少24项有效；分数=缺陷数/有效数，≥0.25为衰弱。生活自理需帮助为严重程度条目，与五项ADL相关。','raw_followup':'W5与W6使用健康和认知原表。W5单词回忆采用第一次试测及延迟回忆；W6采用xscorewr/xscoredr；W5/W6 CESD十项要求全有效，反向希望及愉快。各版定向题按当年正确/错误标签。'},
    'incident':'基线该结局阴性进入风险集。最后阴性至首次阳性；竞争死亡沿用死亡区间，未发病存活者在末次有效评估右删失。首次应答波次见first_*。event_*取0删失、1新发、2先死亡。ADL五项；IADL采用四项共同基线题。HRS CESD≥3/4，CHARLS CESD≥10/12。',
    'covariates':{'age/female':'基线访谈年龄（岁）；女性1，男性0','education':'1 高中以下；2 高中/中专（HRS含GED）；3 大专及以上（HRS含some college）','married':'mstat=1/3，配偶分居及其他=0','cognition':'tr20 即刻+延迟回忆0–20，模型按各主队列均值及样本SD标准化','poor_health':'基线自评一般或差','multimorbidity':'≥2项原始/前瞻共享病=1；缺失足以改变分类时保留NA','proxy':'HRS 完全/部分代理均为1，死后访谈剔除；中国W1 raw proxy，W2–4 db032=4，其余有效1–3=0；W3优先显式proxy，W5 proxy_5及W6 dproxy。模块定义有差异。','ever_proxy_switch':'至少两个有效存活访谈状态，既观察到本人又观察到代理=1','followup_waves':'基线之后有存活访谈月的波数，CHARLS 主分析截止W4','drink':'HRS 基线 r{w}drink（饮酒报告）；CHARLS drinkev（曾饮酒），时间定义不同','drink_ever':'中国基线曾饮酒；HRS 截至锚点历波有过肯定报告，全部缺失仍为NA，只有已观察否定则为0。','smoke_ever':'smokev','bmi':'HRS 自报bmi；中国测量mbmi','weight':'HRS wtresp；CHARLS wtrespb','design':'HRS raestrat + raehsamp 半样本及hhid；中国 communityID、householdID，发布文件无确认设计分层，strata 留空','race/rural_community/hukou':'HRS raracem；中国 h1rural 与 r1hukou，原发布编码'},
    'models':'未加权完整病例。个体为独立单位，GLM 对数Poisson及logit二项，HC0三明治方差。M1为9个基线回归系数；M2增加随访波数及代理切换。教育参照高中以下，其他二元项参照0。观察机会与结局共同形成，按条件关联解释。'}
def check_sources():
    x=read(C,['ID','inw1'],'ID');base=x.index[x.inw1.eq(1)]
    log={}
    for p in sorted(NEW.glob('*.dta')):
        m=meta(p);cols=['ID'];a=read(p,cols,'ID')
        assert a.index.str.fullmatch(r'\d{12}').all()
        keys=[k for k,l in m.column_names_to_labels.items() if k in ['died','iyear','imonth','res_wave','exb001_1','exb001_2','exb002','db032','dproxy','proxy','proxy_5'] or re.search('death (year|month|date)|year of death|month of death',str(l),re.I)]
        match=len(a.index.intersection(base))
        log[p.name]={'source':len(a),'link_to_master':len(a.index.intersection(x.index)),'link_to_W1':match,'source_to_W1_pct':pct(match,len(a)),'W1_to_source_pct':pct(match,len(base)),'relevant_fields':keys}
    return log
def main():
    metrics={'strobe':{},'table1':{},'models':{},'rates':{},'outcomes':{},'qa':json.loads((AUD/'step2_cohort_qc.json').read_text()),'bug':json.loads((AUD/'charls_dyslip_bug_forensics.json').read_text()),'raw_links':check_sources()}
    for key,(name,t) in KEYS.items():
        x=pd.read_parquet(CACHE/(name+'.parquet'));assert x.index.is_unique
        c=key=='C1'
        metrics['strobe'][key]=strobe(x,t,50)
        if c:metrics['strobe']['C1_45']=strobe(x,t,45)
        tags=['','_ext'] if c else ['']
        y=x.loc[x.analysis50];metrics['outcomes'][key]={}
        for tag in tags:
            d=x['death'+tag].eq(1);risk=x.baseline_risk;lo=x['L'+tag];hi=x['R'+tag]
            assert lo[risk].ge(0).all() and hi[risk].ge(lo[risk]).all() and np.isfinite(hi[d]).all()
            for v in ['fi','adl','iadl','dep','dep_sens']:
                ev='event_'+v+tag;ell=y['L_'+v+tag];rr=y['R_'+v+tag];assert rr[y[ev].notna()].ge(ell[y[ev].notna()]).all()
                metrics['outcomes'][key][ev]=y[ev].dropna().astype(int).value_counts().to_dict()
            metrics['outcomes'][key]['death'+tag]={'all':int(d.sum()),'main':int(y['death'+tag].sum()),'exact_all':int(x['death_exact'+tag].sum()),'interval_all':int((d&~x['death_exact'+tag]).sum()),'median_upper_all':int(x['report_month_surrogate'+tag].sum()),'finite_bounds_all':int((d&np.isfinite(hi)&np.isfinite(lo)).sum())}
        assert y[f'fi_w{t}'].dropna().between(0,1).all()
        for w,n in metrics['qa'][key]['FI_measured_by_wave'].items():
            assert int(y[f'fi_w{w}'].notna().sum())==n and n>0,(key,w,n)
            assert (y[f'fi_w{w}'].notna()==y[f'fi_valid_w{w}'].ge(24)).all()
        ds=list(ITEMS) if c else D+(['memry'] if t==7 else ['alzhe','demen'])
        if not c:
            changed=y[[d+'_down' for d in D]].eq(1);changed.columns=D
            counts=y[[d+'_trigger_count' for d in D]].copy();counts.columns=D
            persons=changed.any(axis=1);ambiguous=(changed&counts.ne(1)).any(axis=1)
            metrics['qa'][key]['core_person_trigger']={'changed':int(persons.sum()),'at_least_one_nonunique_or_absent':int(ambiguous.sum()),'pct':pct(ambiguous.sum(),persons.sum())}
        metrics['table1'][key]=table(y,t,c);metrics['models'][key]=models(y,t,c)
        metrics['rates'][key]=frequency(y,ds,c)
    metrics['fi_alignment']=[{**fi_dict(s),**{k:metrics['qa'][k]['item_missing'][s] for k in KEYS}} for s in FI]
    pd.DataFrame([{**fi_dict(s),**{k+'_'+v:n for k in KEYS for v,n in metrics['qa'][k]['item_missing'][s].items()}} for s in FI]).to_csv(AUD/'fi_items_alignment.csv',index=False)
    jsonout(ROOT/'config/codebook_locked.json',codebook());jsonout(OUT/'step2_metrics.json',metrics);workbook(metrics)
    from step2_report import deliver
    deliver(metrics)
if __name__=='__main__':main()
