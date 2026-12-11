"""Validate and publish Gate 3 tables and Chinese audit report; no plots."""
from step2_common import *
import openpyxl
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import get_column_letter
TABLE=OUT/'tables'
def get(p):return json.loads(p.read_text())
def workbook(data,path):
    wb=openpyxl.Workbook(write_only=False);sh=wb.active;sh.title='全部估计';sh.append(list(data.columns))
    for row in data.itertuples(index=False,name=None):sh.append([None if pd.isna(v) else v for v in row])
    for cell in sh[1]:
        cell.fill=PatternFill('solid',fgColor='255363');cell.font=Font(bold=True,color='FFFFFF')
    sh.freeze_panes='H2';sh.auto_filter.ref=sh.dimensions
    for i,k in enumerate(data.columns,1):sh.column_dimensions[get_column_letter(i)].width=max(12,len(k)+2)
    guide=wb.create_sheet('读表说明')
    for a,b in [
        ('字段','读法'),('model','U 未调整，A 核心混杂集，B 追加基线自评健康、认知与 proxy。'),
        ('contrast','beta_* 表示单一暴露版本的对数风险比；其他行表示暴露版本之间的配对对数差。'),
        ('ratio / ratio_lo / ratio_hi','beta_* 行为 HR 或 sHR 及 95% CI；对比行为 RHR 或 R-sHR 及 95% CI。'),
        ('total / shapley01 / shapley10','官方减原始/前瞻的总偏移，以及中国 0→1、1→0 的 Shapley 对数贡献。'),
        ('cumulative / exclusion / official_minus_fixed','累积前瞻减基准；争议剔除子集减完整配对基准；血脂官方减修复。'),
        ('estimate / lo / hi / se','对数标度 Rubin 合并估计、置信区间和标准误。'),
        ('relative_pct / beta_shift_pct','对比行分别为 100×(exp(Δβ)−1) 和 100×Δβ/β_ref；β_ref 接近零时后者不稳定。'),
        ('N / events 与 Nref / events_ref','对比目标与基准的实际拟合人数和事件数。未调整估计在各插补集合复用。'),
        ('within / between / df','配对家庭影响函数插补内方差均值、插补间方差、Rubin 自由度。'),
        ('engine','Cox 与 midCox 为精确月或中点 Cox；PE 为区间似然；FG 为 Fine–Gray；CS 为原因别风险。')]:
        guide.append([a,b])
    guide.column_dimensions['A'].width=40;guide.column_dimensions['B'].width=110
    wb.save(path)
    z=openpyxl.load_workbook(path,read_only=True);assert z.active.max_row==len(data)+1;z.close()
def records(df):return json.loads(df.to_json(orient='records',double_precision=15))
def fmt(x):return f'{x:.3f}'
def ci(r,ratio=True):
    k=('ratio','ratio_lo','ratio_hi') if ratio else ('estimate','lo','hi')
    return f'{fmt(r[k[0]])} [{fmt(r[k[1]])}, {fmt(r[k[2]])}]'
def main():
    mortality=pd.read_csv(TABLE/'step3_mortality_distortion.csv');secondary=pd.read_csv(TABLE/'step3_secondary_outcomes_distortion.csv')
    for table_name,frame in [('mortality',mortality),('secondary_outcomes',secondary)]:
        frame.loc[frame.contrast.str.startswith('beta_'),['relative_pct','beta_shift_pct']]=np.nan
        frame.to_csv(TABLE/f'step3_{table_name}_distortion.csv',index=False)
    keys=['cohort','window','outcome','disease','engine','model','contrast']
    checks={}
    for name,data in [('mortality',mortality),('secondary_outcomes',secondary)]:
        assert not data.duplicated(keys).any() and data.M.eq(20).all()
        assert np.isfinite(data[['estimate','se','lo','hi','ratio']]).all().all()
        u=data.pivot(index=keys[:-1],columns='contrast',values='estimate')
        ch=u[u.shapley01.notna()];err=(ch.shapley01+ch.shapley10-ch.total).abs().max()
        grid_size=(8+9)*3+15*2*2*3 if name=='mortality' else (8*5+9*5+15+8*4*2)*3*3
        assert len(u)==grid_size,(name,len(u),grid_size)
        assert err<1e-10
        checks[name]={'rows':len(data),'cells':len(u),'max_shapley_error':float(err)}
        workbook(data,TABLE/f'step3_{name}_distortion.xlsx')
    fi=get(AUD/'fi_v2_audit.json');mi=get(AUD/'mice_convergence_diagnostics.json');boot=get(AUD/'se_validation_bootstrap.json')
    validations=list(boot['mortality'])+list(boot['finegray'].values())
    assert len(validations)==10 and all(z['B']==len(z['bootstrap_draws'])==500 for z in validations)
    assert all(d['M']==20 and max(d['Rhat'].values())<1.05 for d in mi.values())
    internal=get(AUD/'step3_mortality_internal_validation.json')
    window_counts={};protected={}
    for label in ['hrs_w10_2010','hrs_w7_2004','charls_w1_2011']:
        x=pd.read_parquet(CACHE/(label+'_v2.parquet'));old=pd.read_parquet(CACHE/(label+'.parquet'))
        assert old.index.equals(x.index) and old.equals(x[old.columns])
        protected[label]={'respondents':len(x),'unchanged_gate2_columns':len(old.columns)}
        x=x[x.analysis50]
        for tag in (['','_ext'] if label.startswith('charls') else ['']):
            event=x['death'+tag].eq(1)
            window_counts[label+tag]={'base_n':len(x),'death':int(event.sum()),'no_exact_month':int((event&x['followup_exact'+tag].isna()).sum())}
    metrics={'protected_fields':protected,'mortality_window_counts':window_counts,'seed':20261211,'audit':checks,'fi':fi,'covariates':get(AUD/'covariate_missingness.json'),'mice':mi,'bootstrap':boot,'mortality_internal':internal,'mortality':records(mortality),'secondary':records(secondary)}
    jsonout(OUT/'step3_metrics.json',metrics)
    lines=['# Step 3 核心建模报告','','## 核心摘要','']
    def para(s):lines.extend([s,''])
    def table(h,rows):
        lines.extend(['| '+' | '.join(h)+' |','|'+'|'.join(['---']*len(h))+'|'])
        for r in rows:lines.append('| '+' | '.join(map(str,r))+' |')
        lines.append('')
    labels={'hrs_w10':'HRS W10','hrs_w7':'HRS W7','charls_w1':'CHARLS W1'}
    para('主分析比较同一个人群采用不同基线病史版本时的效应估计。RHR 大于 1 表示官方病史对应的 HR 较高。以下主表采用 Model A，未调整与 Model B 全量结果见配套表。')
    table(['锚点','MI 主队列 N','FI v1 → v2 中位数','基线衰弱率 v1 → v2','v2 基线非衰弱 N','MI 迭代','最大 R-hat'],[
        [labels[k],d['N50'],f"{r['v1']['median']:.3f} → {r['v2']['median']:.3f}",f"{r['v1']['pct']:.2f}% → {r['v2']['pct']:.2f}%",r['v2']['risk'],d['iterations'],f"{max(d['Rhat'].values()):.5f}"]
        for k,d in mi.items() for r in [next(v['baseline'] for a,v in fi['cohorts'].items() if a.startswith(k))]])
    primary=mortality.query("model=='A' & contrast=='total' & engine in ['Cox','PE']")
    shared=primary[primary.disease.isin(D)]
    for (k,w),v in shared.groupby(['cohort','window']):
        big=v.iloc[np.argmax(v.estimate.abs())]
        para(f"{labels[k]}（{w} 窗口）八病中，{big.disease} 的绝对对数偏移最大，RHR 为 {ci(big)}。")
    bvals=list(boot['mortality'])+list(boot['finegray'].values())
    para(f"八病四个锚点/窗口比较共 32 个配对估计；{int(((shared.lo>0)|(shared.hi<0)).sum())} 个名义 95% CI 位于零偏移的一侧。重复检验未作多重性调整。全部 {len(bvals)} 项方差核验各重抽样 500 次，Bootstrap/解析 SE 的范围为 {min(r['ratio'] for r in bvals):.3f}–{max(r['ratio'] for r in bvals):.3f}。")
    para(f"分段指数主模型与同一严格上下界的中点 Cox 的总 RHR 最大相对差异为 {100*internal['max_relative_difference']:.2f}%。死亡模型和次结局模型经 Rubin 池化后的 Shapley 最大闭合误差分别为 {checks['mortality']['max_shapley_error']:.3g} 和 {checks['secondary_outcomes']['max_shapley_error']:.3g}。")
    summary='\n'.join(lines)
    lines.extend(['## FI 与缺失处理',''])
    para('CHARLS 2011 官方 r1shlt 取 da001 或 da080。保留官方值，再用同标度 da001、按选项文字换算的 da002 补充。Excellent、Very good、Good、Fair、Poor/Very poor 分别为 0、0.25、0.50、0.75、1。两个分卷共同的文字选项取相同值。')
    h=fi['w1_health'];para(f"中国主队列的官方自评健康缺失 {h['official_missing']:,}/{h['main_N']:,}，合并后缺失 {h['merged_missing']:,} 人。近/远视力与自评记忆同样使用有序分值，回忆缺陷取答错比例。")
    para('剔除电话、自理需人帮助、年份和月份定向。保留并锁定 '+str(len(fi['items']))+' 项，单波至少 '+str(fi['required'])+' 项有效。新加入的行动题通过三个锚点基线缺失率 <10% 筛选。完整条目为 '+ '、'.join(fi['items'])+'。')
    table(['条目域','具体项目','赋分'],[
        ['基本与工具性活动（9项）','穿衣、洗澡、进食、上下床、如厕；管钱、服药、购物、做饭','各项困难=1'],
        ['行动（6项）','较长/较短距离步行、从椅子起立、提重物、爬楼梯、弯腰/跪蹲','各项困难=1'],
        ['心理与睡眠（6项）','情绪低落、做事费力、睡眠不安、缺乏愉快、孤独、打不起精神','保留原锁定症状阈值；愉快反向'],
        ['总体健康与感官（3项）','自评健康、近视力、远视力','按选项顺序映射0–1，高分表示较差'],
        ['认知（4项）','即刻回忆、延迟回忆、自评记忆、连减七','回忆用错误比例；自评记忆分五级；连减七≤2次正确=1']])
    table(['锚点','两版本均有效','从非衰弱变为衰弱','从衰弱变为非衰弱'],[[k,v['paired_baseline']['N'],v['paired_baseline']['crossed_up'],v['paired_baseline']['crossed_down']] for k,v in fi['cohorts'].items()])
    para('在新计分下，健康选“好”从原二元条目的 0 变为 0.50，回忆 10 词答对 6 个从原条目的 0 变为 0.40。这样的部分缺陷会推高部分人的 FI，同时“一般”从 1 降为 0.75。各锚点采用相同的 0.25 阈值；本阶段未设外部衰弱率目标，也未按患病率反向调分。CHARLS W5、W6 有效条目数量不足以估计同口径 FI。')
    table(['队列','插补变量','最终 R-hat','插补样本缺失率'],[[labels[k],v,f'{r:.6f}',f"{100*d['variables'][v]['rate']:.3f}%"] for k,d in mi.items() for v,r in d['Rhat'].items()])
    for k,d in mi.items():
        first=d['history']['it20']
        fail=[(v,r) for v,r in first.items() if r>=1.05]
        if fail:
            para(labels[k]+' 在第 20 次迭代出现 '+ '、'.join(f'{v} R-hat={r:.5f}' for v,r in fail)+f"；延长至 {d['iterations']} 次后，全部被插补变量均低于 1.05。")
    para('三队列使用 20 条独立链，按后半程插补均值轨迹核验。中国以 ≥45 岁全集插补，再以标志选出 ≥50 岁主队列。基线 BMI 在建模副本中把 <10 或 >100 kg/m² 记为缺失；原值留存。户口作为协变量插补保留四类，拟合时按农业户口与其他归并，以处理稀少类别。既往病史计数、观察到的病种数、死亡与 Nelson–Aalen 风险仅为辅助预测量。')
    lines.extend(['## 全因死亡与双向归因',''])
    table(['起始人群与窗口','年龄合格主队列 N','确认死亡','其中死亡月不确切'],[[k,v['base_n'],v['death'],v['no_exact_month']] for k,v in window_counts.items()])
    para('HRS 的精确月 Cox 在各病的配对样本中再要求精确事件时间。中国的区间似然保留死亡缺月者。具体疾病还须满足配对暴露条件，因此各行死亡数可低于窗口总数。')
    df=mortality.query("model=='A' & engine in ['Cox','PE']")
    def lookup(sub,k):return sub.loc[sub.contrast.eq(k)].iloc[0]
    for (k,w),v in df.groupby(['cohort','window']):
        para(f'**{labels[k]} · '+('W1–W6' if w=='extended' else 'W1–W4' if k=='charls_w1' else '至 W16')+'**')
        rows=[]
        for disease in D+[x for x in sorted(v.disease.unique()) if x not in D]:
            d=v[v.disease.eq(disease)];f=lambda k:lookup(d,k)
            rows.append([disease,f('total').N,f('total').events,fmt(f('beta_ref').ratio),fmt(f('beta_harm').ratio),ci(f('total')),ci(f('shapley01'),False) if k=='charls_w1' else '—',ci(f('shapley10'),False) if k=='charls_w1' else '—',ci(f('exclusion'))])
        table(['病种','配对 N','死亡','HR 原始/前瞻','HR 官方/修复','RHR [95% CI]','0→1 Δβ [95% CI]','1→0 Δβ [95% CI]','剔除争议 RHR [95% CI]'],rows)
        if k=='charls_w1':para('血脂官方版相对于修复版的直接配对 RHR 为 '+ci(lookup(v[v.disease.eq('dyslip_bugfixed')],'official_minus_fixed'))+'。')
    ph=mortality.query("engine=='Cox' & model=='A' & contrast in ['beta_ref','beta_harm']")
    para(f"HRS 主调整模型中，共 {len(ph)} 个病种/版本/锚点组合具有暴露的 Schoenfeld 检验；其中 {int(ph.PH_median.lt(.05).sum())} 个的 20 次检验中位 p<0.05。这些 HR 应作为随访内综合关联解释。逐插补局部和全局检验见压缩审计表。")
    lines.extend(['## 配对方差核验',''])
    table(['锚点','病种','结局/窗','Bootstrap SE','解析 SE','比值','重复数'],[[labels[z['cohort']],z['disease'],z['outcome']+' / '+z['window'],fmt(z['bootstrap_se']),fmt(z['analytic_se']),fmt(z['ratio']),z['B']] for z in bvals])
    para('家庭为抽样单位，两个病史版本共享同一组重抽家庭。Fine–Gray 每次重建展开数据和删失权重；解析方差含删失 Kaplan–Meier 估计的一阶影响。核验比值偏离 1 超过 10% 的 Fine–Gray 对比在正式表中单独标识，并对同一对比的插补内方差按实测 SE 比值平方校正，保留插补间方差。')
    lines.extend(['## 次结局与竞争死亡',''])
    core=secondary.query("model=='A' & contrast=='total' & engine=='FG' & window=='official'").copy()
    for k in labels:
        para('**'+labels[k]+' · 官方窗口 R-sHR [95% CI]**')
        table(['病种','衰弱','ADL','IADL','抑郁','抑郁敏感阈值'],[[s,*[ci(core[(core.cohort==k)&(core.disease==s)&(core.outcome==o)].iloc[0]) for o in ['fi_v2','adl','iadl','dep','dep_sens']]] for s in D])
        v=core[(core.cohort==k)&core.disease.isin(D)&~core.outcome.eq('dep_sens')].pivot(index='disease',columns='outcome',values='estimate')
        same=v.index[(v.gt(0).all(axis=1)|v.lt(0).all(axis=1))].tolist()
        para(f"四个主次结局的偏移方向全部相同者有 {len(same)}/8 个病种"+('（'+'、'.join(same)+'）' if same else '')+'。')
    para('以关节炎为例，同一锚点、同一结局的三种调整后偏移如下。死亡原因别 HR 在该次结局的基线阴性人群中估计。')
    comp=secondary.query("disease=='arthr' & model=='A' & contrast=='total' & window=='official'")
    table(['锚点','结局','R-sHR [95% CI]','新发事件原因别 RHR [95% CI]','竞争死亡原因别 RHR [95% CI]'],[
        [labels[k],o,*[ci(v.loc[v.engine.eq(e)].iloc[0]) for e in ['FG','CSevent_'+('PE' if k=='charls_w1' else 'Cox'),'CSdeath_'+('PE' if k=='charls_w1' else 'Cox')]]] for (k,o),v in comp.groupby(['cohort','outcome']) if o!='dep_sens'])
    para('原因别对照同时给出新发事件和竞争死亡的病史版本偏移。两种原因别风险共同决定累积发生率；sHR、原因别 HR 的差异不能直接解释为可加的死亡贡献比例。次结局的 Fine–Gray 与 HRS Cox 采用区间中点，CHARLS 原因别 PE 保留目标事件区间，竞争事件在中点删失。扩展窗、Shapley 对比与各调整集结果均见完整次结局表。')
    para('全因死亡 HRS Cox 使用精确时点和家庭稳健方差，逐插补 Schoenfeld 检验保存于模型检查点。CHARLS 主分析使用 [L,R_strict] 的区间似然和 24 月基线分段。未调整模型结果与插补无关，复用于 20 个插补集。剔除争议者的影响函数在公共全集上补零。风险模型按家庭聚类。Fine–Gray 使用删失权重；队列模型均未加抽样设计权重。表中比较针对主分析样本，多个病种和结局的置信区间未作多重性校正。')
    para('运行顺序说明：正式 05→06→07→08 顺序执行。开发阶段另以单个插补集对 Cox、Fine–Gray 和区间似然做过接口冒烟测试，未纳入汇总估计。')
    path=OUT/'step3_core_modeling_report.md';path.write_text('\n'.join(lines)+'\n')
    files=[path,OUT/'step3_metrics.json',*(TABLE.glob('step3_*')),*(CACHE.glob('*_v2.parquet')),*CACHE.glob('mice_*.rds'),*(AUD/f for f in ['fi_v2_audit.json','covariate_missingness.json','mice_convergence_diagnostics.json','se_validation_bootstrap.json','step3_mortality_internal_validation.json','step3_mortality_by_imputation.csv.gz','step3_secondary_by_imputation.csv.gz']),*(ROOT/'src'/f for f in ['05_patch_fi_and_covs.py','06_mice_imputation.R','07_mortality_distortion.R','08_secondary_outcomes_distortion.R','step3_engine.R','step3_pe.cpp','step3_deliver.py'])]
    manifest={str(f.relative_to(ROOT)):sha(f) for f in files}
    jsonout(AUD/'step3_manifest_sha256.json',manifest)
    assert all(sha(ROOT/k)==v for k,v in manifest.items())
    print(summary,flush=True)
if __name__=='__main__':
    if sys.argv[1:]==['--mortality-workbook']:
        workbook(pd.read_csv(TABLE/'step3_mortality_distortion.csv'),TABLE/'step3_mortality_distortion.xlsx')
    else:
        main()
