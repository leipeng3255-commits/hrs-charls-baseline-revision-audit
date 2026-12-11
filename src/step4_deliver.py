"""Validate the fixed grids, publish the Gate 4 workbook, report and SHA-256 manifest."""
from step2_common import *
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import get_column_letter
from zipfile import ZipFile
T=OUT/'tables';W=CACHE/'step4_work'
names=['step4a_time_split_mortality','step4a_competing_risk_decomp','step4a_severity_gradient','step4b_wave_depth_drift','step4c_simulation_grid','step4c_dgm_comparison','step4d_sensitivity_stress_matrix']
sheets=['分窗死亡','竞争风险','严重度梯度','波次漂移','模拟网格','模拟锚点','敏感性']
files=[T/(n+'.csv') for n in names]
frames=[pd.read_csv(p,dtype={'group':str}) for p in files]
ti,cr,sv,dr,gr,an,st=frames
def readj(p):return json.loads(p.read_text())
def records(frame):return json.loads(frame.to_json(orient='records',force_ascii=False,double_precision=15))
A,B,C=[readj(AUD/n) for n in ('step4a_mechanism.json','step4b_drift.json','step4c_simulation.json')]
D8='hibp diab heart strok lung arthr cancr psych'.split()
coh={'hrs_w10':'HRS W10','hrs_w7':'HRS W7','charls_w1':'CHARLS W1','hrs_w4':'HRS W4','hrs_w8':'HRS W8'}
win={'official':'官方窗','extended':'12 年窗'}
def f(x):return f'{x:.3f}'
def ci(row):return f'{row.ratio:.3f} [{row.ratio_lo:.3f}, {row.ratio_hi:.3f}]'
def audit():
    assert [len(x) for x in frames[:6]]==[216,352,50,266,196,81]
    for a in (ti,cr,dr,st):
        assert np.isfinite(a[['estimate','ratio','se','lo','hi']]).all().all() and (a.se>=0).all()
    assert not st.duplicated(['test','cohort','window','level','disease','contrast','model']).any()
    expected={'survey':64,'self_only':64,'cumulative':16,'age':96,'sex':96,'education':96,'age45':48,'early_wave':32,'fi30':24,'fibin':24,'adjustment':288}
    assert st.test.value_counts().to_dict()==expected,st.test.value_counts()
    assert st[st.test!='early_wave'].M.eq(20).all() and st[st.test=='early_wave'].M.eq(1).all()
    for a,keys in [(ti,['cohort','disease','period']),(dr,['cohort','window','disease','version']),(st,['test','cohort','disease','window','model','level'])]:
        b=a.pivot(index=keys,columns='contrast',values='estimate').dropna(subset=['shapley01'])
        assert (b.shapley01+b.shapley10-b.total).abs().max()<1e-9
    assert len(C['mapping'])==32 and (gr.reps==300).all() and (an.reps==500).all()
    for a in (gr,an):
        assert (a.shapley01+a.shapley10-a.delta).abs().max()<1e-10 and a.N.eq(15000).all()
    neutral=gr[(gr.p01==0)&(gr.p10==0)]
    assert len(neutral)==4 and np.allclose(neutral.RHR_harm,1) and np.allclose(neutral.RHR_excl,1)
    main=pd.read_csv(T/'step3_mortality_distortion.csv').query("engine in ['Cox','PE'] and model=='A'")
    terminal=dr[(dr.version=='all_f6')|((dr.cohort=='charls_w1')&(dr.version=='k3'))]
    j=terminal.merge(main,on=['cohort','window','contrast','disease']);assert len(j)==70 and (j.N_x==j.N_y).all()
    diff=(j.estimate_x-j.estimate_y).abs().max();assert diff<1e-8
    return dict(terminal_gate3_checks=len(j),max_terminal_abs_diff=diff,sensitivity_rows=expected,seed=20261211)
checks=audit()
book=T/'step4_all_tables.xlsx'
wb=Workbook();wb.remove(wb.active)
for nm,df in zip(sheets,frames):
    sh=wb.create_sheet(nm);sh.append(list(df.columns));sh.freeze_panes='D2'
    for row in df.itertuples(index=False,name=None):sh.append([None if pd.isna(q) else q for q in row])
    for cell in sh[1]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='244B60')
    for j,c in enumerate(df.columns,1):sh.column_dimensions[get_column_letter(j)].width=min(42,max(13,len(c)+2))
    sh.auto_filter.ref=sh.dimensions
wb.save(book)
with ZipFile(book) as z:assert z.testzip() is None
wb=load_workbook(book,read_only=True);assert [w.max_row-1 for w in wb]==list(map(len,frames));wb.close()
metrics=OUT/'step4_metrics.json'
jsonout(metrics,{'seed':20261211,'checks':checks,'tables':{n:records(a) for n,a in zip(names,frames)},'mechanism':A,'drift':B,'simulation':C,'survey_variable_labels':readj(W/'survey_dictionary.json'),'proxy_observation':readj(W/'proxy_observation.json')})
lines=[]
def para(s):lines.extend([s,''])
def tbl(cols,rows):
    lines.extend(['| '+' | '.join(cols)+' |','|'+'|'.join('---' for c in cols)+'|'])
    for rr in rows:lines.append('| '+' | '.join(str(v) for v in rr)+' |')
    lines.append('')
def stat(a):return f'{f(a.ratio.median())}（{(a.ratio>1).sum()}/{len(a)}）'
ph=pd.DataFrame(A['ph_summary']);tot=cr[cr.contrast=='total'];sub=st[(st.model=='A')&(st.contrast=='total')&(st.level=='all')]
para('# Gate 4 机制与敏感性报告')
para('## 核心摘要')
early=ti[(ti.contrast=='early_minus_late')&((ti.cohort.eq('hrs_w7')&ti.period.eq('first_vs_120'))|(~ti.cohort.eq('hrs_w7')&ti.period.eq('first_vs_72')))]
parts=[]
for k,dd in early.groupby('cohort',sort=False):
    parts.append(f'{coh[k]} 有 {(dd.estimate>0).sum()}/8 病早窗偏移高于末窗，其中 {(dd.lo>0).sum()}/8 的配对差值 95% CI 全高于零')
para('；'.join(parts)+'。首尾差值以对数 RHR 计。')
para('HRS 官方病史相对前瞻病史的暴露项 Schoenfeld χ² 增大者为 '+ '、'.join(f'{coh[k]} {(v.median_chi2_change>0).sum()}/8 病' for k,v in ph.groupby('cohort',sort=False))+'。统计量的变化与分段偏移一并解释，不能将所有非比例风险归因于回溯修订。')
para('按 8 病 × 4 个非致命结局计，R-sHR 低于 1 的组合为 '+ '、'.join(f'{coh[k]} {(v.ratio<1).sum()}/32' for k,v in tot[tot.engine=='FG'].groupby('cohort',sort=False))+'。')
pd0=dr.query("contrast=='total' and disease!='dyslip_bugfixed'")
v=pd0.query("cohort=='charls_w1' and window=='extended'").groupby('version').ratio.median()
para(f'固定 CHARLS 12 年死亡随访后，八病 RHR 中位数由 W2 版 {f(v.k1)} 变为 W3 版 {f(v.k2)}，再变为 W4 版 {f(v.k3)}。全部 70 项终版配对对比与 Gate 3 的最大对数差为 {checks["max_terminal_abs_diff"]:.2g}。')
fit=pd.DataFrame(C['fit'])
para(f'99,300 次独立队列模拟，每次 15,000 人。严重度模型 DGM 3 在 HRS、CHARLS 的实测八病预测 R² 分别为 {f(fit.query("cohort==\'hrs_w10\' and dgm==3").R2.iloc[0])}、{f(fit.query("cohort==\'charls_w1\' and dgm==3").R2.iloc[0])}。存活条件化与严重度梯度可以改变偏移方向，但这组校准没有重现病种之间的全部差异。')
for test,label in [('fi30','FI v2 ≥0.30'),('fibin','二元计分 FI ≥0.25')]:
    vals=sub[sub.test==test]
    para(label+' 的八病 R-sHR 中位数为 '+'、'.join(f'{coh[k]} {f(v.ratio.median())}' for k,v in vals.groupby('cohort',sort=False))+'。')
summary='\n'.join(lines)
para('## 一、死亡偏移的时段与 PH 检验')
para('每个锚点用同一配对风险集和 20 份 Model A 协变量。HRS 用精确人月、分段 Cox 和家庭聚类。CHARLS 用跨区间积分的分段指数似然，暴露系数随时段变化，24 月基线危险率分段，协变量效应跨段共享。下表为 RHR [95% CI]。末列检验首窗减末窗的配对对数差，按家庭保留跨窗协方差。各表 p 值均为名义双侧值。')
for k in list(coh)[:3]:
    d=ti[ti.cohort==k];pp=['0-24','24-72']+(['72-120','120-Inf'] if k=='hrs_w7' else ['72-Inf'])
    rr=[]
    for ds in D8:
        h=d[(d.disease==ds)&(d.contrast=='total')].set_index('period')
        b=early[(early.cohort==k)&(early.disease==ds)].iloc[0]
        rr.append([ds,*[ci(h.loc[q]) for q in pp],f'{b.estimate:.3f} [{b.lo:.3f}, {b.hi:.3f}]',f'{b.p:.3g}'])
    para('**'+coh[k]+'**');tbl(['病种',*[v.replace('-Inf','+') for v in pp],'首窗 − 末窗','配对 p'],rr)
para('HRS 的 Schoenfeld 检验采用每份插补集的暴露项，以下 χ² 为 20 份中位数。检验统计量的差没有 χ² 参考分布，正式的配对时间效应检验见上表。W7 的 72–120 月与 >120 月分别与首窗比较，完整结果在分窗 CSV。CHARLS 各窗的 Δβ₀₁、Δβ₁₀ 与区间也在该表。')
tbl(['锚点','病种','前瞻 χ²','官方 χ²','配对 χ² 差中位数'],[[coh[r.cohort],r.disease,f(r.median_chi2_pre),f(r.median_chi2_harm),f(r.median_chi2_change)] for r in ph.itertuples()])
para('作为配对趋势检验，另用分段计数过程 Cox，暴露与归一化时段顺序交互（首段取 0，末段取 1，中段等距）。下表给出同一家庭下官方与前瞻病史的时间斜率差，单位为从首段到末段的对数 HR 改变量。W7 另将所有 >72 月放在同一风险段，和首 24 月直接比较。')
r=[]
for k in ('hrs_w10','hrs_w7'):
    for ds in D8:
        z=ti[(ti.cohort==k)&(ti.disease==ds)]
        q=z[z.period=='normalized_window_rank'].set_index('contrast')
        h=q.loc['trend_harm_minus_pre']
        v=z[z.period=='first_vs_pooled72'] if k=='hrs_w7' else z[z.period=='first_vs_72']
        u=v.iloc[0]
        r.append([coh[k],ds,f(q.loc['trend_pre','estimate']),f(q.loc['trend_harm','estimate']),f'{h.estimate:.3f} [{h.lo:.3f}, {h.hi:.3f}]',f'{h.p:.3g}',f'{u.estimate:.3f} [{u.lo:.3f}, {u.hi:.3f}]'])
tbl(['锚点','病种','前瞻斜率','官方斜率','配对斜率差','配对 p','首窗减 >72 月 Δlog RHR'],r)
para('## 二、非致命结局与严重度')
para('每格为八病效应比中位数，括号为点估计 >1 的病种数。原因别死亡限定在相应次结局的基线风险集内。不同模型之间的对照描述可能机制，不能换算为可相加的归因比例。')
rows=[]
for (k,o),a in tot.groupby(['cohort','outcome'],sort=False):
    r=[coh[k],o]
    for pr in ('FG','CSevent','CSdeath'):r.append(stat(a[a.engine.str.startswith(pr)]))
    if k=='charls_w1':
        h=cr[(cr.cohort==k)&(cr.outcome==o)&cr.engine.str.startswith('CSevent')]
        r.extend(f(h[h.contrast==c].estimate.median()) for c in ('shapley01','shapley10'))
    else:r+=['—','—']
    rows.append(r)
tbl(['锚点','新发结局','R-sHR','原因别事件 RHR','竞争死亡 RHR','事件 Δβ₀₁','事件 Δβ₁₀'],rows)
para('以下分别比较否认组与一致阳性、倒填组与一致阴性。每个数字为五个代表病种中，观察方向符合假设的病种数。分母与四组的 FI 中位数、ADL/IADL 比例、CES-D 各库原分值、24/48 月失能累积发生率见严重度 CSV。失能取基线两项均阴性者的首次观察到的 ADL 或 IADL 困难，死亡作为竞争事件。失访按独立删失处理。')
r=[]
for k,a in sv.groupby('cohort',sort=False):
    for g0,g1,sg in [('10','11',-1)]+([('01','00',1)] if k=='charls_w1' else []):
        v=a[a.group==g0].set_index('disease');ref=a[a.group==g1].set_index('disease')
        r.append([coh[k],g0+' 对 '+g1,'较低' if sg<0 else '较高',*[f'{(((v[c]-ref[c])*sg)>0).sum()}/5' for c in ('fi_median','adl_rate','iadl_rate','cesd_mean','disability_cif24','disability_cif48')]])
tbl(['锚点','比较','预期方向','FI','ADL','IADL','CES-D','24 月失能','48 月失能'],r)
para('这些分组由后续访谈决定，存活、可访谈状态与报告行为可能共同产生梯度。FI、功能与抑郁量表反映受访者负担，并非独立临床金标准。')
para('## 三、固定随访后的病史版本漂移')
para('下表给出固定随访、固定配对样本中的八病中位数。同一病种各版共用前瞻或原始基准。HRS 仅对有唯一可定位触发波的官方 1→0 者逐波施加改写，all_f6 为完整官方终态。各病未定位人数、相对对数偏移、RHR 区间及血脂修复版逐波结果见漂移 CSV。')
r=[]
for (k,wi),a in pd0.groupby(['cohort','window'],sort=False):
    for ver in sorted(a.version.unique(),key=lambda s:99 if s=='all_f6' else int(s[1:])):
        q=a[a.version==ver];s=dr[(dr.cohort==k)&(dr.window==wi)&(dr.version==ver)&dr.disease.isin(D8)]
        sh=[f(s[s.contrast==n].estimate.median()) if k=='charls_w1' else '—' for n in ('shapley01','shapley10')]
        r.append([coh[k],win[wi],ver,f(q.ratio.median()),int(q.n_up.sum()),int(q.n_down.sum()),*sh])
tbl(['锚点','随访','版本','RHR 中位数','0→1 病种人次','1→0 病种人次','Δβ₀₁ 中位数','Δβ₁₀ 中位数'],r)
for w,g in dr[(dr.cohort=='charls_w1')&dr.disease.isin(D8)].groupby('window'):
    wide=g.pivot(index='disease',columns=['contrast','version'],values='estimate')
    a=wide.shapley01;b=wide.shapley10;both=(a.k2.abs()>a.k1.abs())&(b.k2.abs()>b.k1.abs())
    para(f'CHARLS {win[w]}从 W2 到 W3，两个 Shapley 方向的绝对贡献同时增大者为 {both.sum()}/8 病。由 W3 到 W4，净 RHR 上升者为 {(wide.total.k3>wide.total.k2).sum()}/8 病。')
para('各版本计数表示该版相对 W1 原答的净分类，不能将相邻版本计数差解释为全部问卷操作次数。HRS W7 的记忆病使用独立标志，八病汇总均排除。')
para('## 四、校准蒙特卡洛')
para('主网格取真实 HR=1.5、基线患病率 0.25，两库分别扫描 7×7 个概率组合，DGM 2、3 每格 300 次。三处实测锚点分别交叉真实 HR=1.2/1.5/2.0、患病率 0.10/0.25/0.50 与三个机制，每格 500 次。每人模拟连续死亡时间，按月记录事件，统一在 144 月删失，用 Breslow Cox 拟合各病史版本。DGM 1 的改写独立于存活，DGM 2 限定存活超过 24 月，DGM 3 额外引入标准正态严重度。')
for k,a in C['calibration'].items():
    para(f'{coh[k]} 校准死亡比例 {a["mort"]:.2%}，已知死亡时点中的首 24 月占比 {a["early_share"]:.2%}。每个标准差的 FI 对数死亡危险载荷为 {f(a["sigma"])}，按 1→0、0→1 顺序使用的严重度倾斜斜率为 {f(a["down"])}、{f(a["up"])}。')
para('CHARLS 实测的否认方向 FI 均值梯度为正，方向受限 DGM 3 将否认斜率取零。HRS 缺乏倒填组，其假设性倒填网格借用 CHARLS 斜率。模拟概率为 24 月存活者中的方向别概率，另存全样本概率。以实测患病率各异的八病对照统一患病率网格属于近似校准。')
q=an[(an.trueHR==1.5)&(an.p0==.25)]
tbl(['锚点','病种','DGM','平均 RHR','剔除 RHR','真实 HR 覆盖率','Δβ₀₁','Δβ₁₀','高估/低估频率¹'],[[coh[v.cohort],v.disease,v.dgm,f(v.RHR_harm),f(v.RHR_excl),f'{v.coverage_true:.1%}',f(v.shapley01),f(v.shapley10),f'{v.over_freq:.1%} / {v.under_freq:.1%}'] for v in q.itertuples()])
para('¹ 高低方向以同一次模拟的原始暴露系数为参照。覆盖率的目标是真实条件 HR，DGM 3 的边际 Cox 未观测到潜在严重度，原始暴露的覆盖率也可能下降。完整表同时给出原始 HR 覆盖率、方向相反频率及蒙特卡洛标准误。')
tbl(['队列','DGM','实测病种数','预测 R²','平均绝对误差'],[[coh[v.cohort],v.dgm,v.n,f(v.R2),f(v.MAE)] for v in fit.itertuples()])
para('预测值按主网格双线性插值，超界坐标取最近边界。实测坐标、边界标志及仅网格内拟合度均已保存。负的预测 R² 表示对病种差异的预测误差大于以本队列实测均值作为预测值的误差。')
para('## 五、七组敏感性分析')
r=[]
def rng(x):return f'{x.ratio.min():.3f}–{x.ratio.max():.3f}'
for test,label in [('survey','1. 调查权重'),('self_only','2. 全程自答'),('cumulative','3. 累积前瞻参照'),('early_wave','4. 早波简化调整'),('age45','6. CHARLS ≥45 岁')]:
    z=st[(st.test==test)&(st.contrast=='total')];r.append([label,str(len(z)),rng(z),f'{(z.lo>0).sum()} / {(z.hi<0).sum()}'])
for model,g in st.query("test=='adjustment' and contrast=='total'").groupby('model'):
    r.append(['4. 调整集 '+model,str(len(g)),rng(g),f'{(g.lo>0).sum()} / {(g.hi<0).sum()}'])
for s in ('age','sex','education'):
    a=st[(st.test==s)&(st.level=='interaction')&(st.contrast=='total')]
    r.append(['5. 亚组交互 '+s,str(len(a)),rng(a),f'{(a.lo>0).sum()} / {(a.hi<0).sum()}'])
for test,label in [('fi30','7. FI ≥0.30'),('fibin','7. 二元 FI')]:
    z=sub[sub.test==test];r.append([label,str(len(z)),rng(z),f'{(z.lo>0).sum()} / {(z.hi<0).sum()}'])
tbl(['压测','比较数','效应比范围','95% CI 全高于 / 低于 1'],r)
para('亚组交互为两层 RHR 的比值；阳性层依次为 ≥65 岁、女性和高中及以上（美国含 GED）。每份插补按该份协变量分层，家庭影响函数配对得到交互区间。年龄、性别、教育的逐层结果与 CHARLS 双向拆解均列于压力矩阵。')
r=[]
for (k,wi),g in sub[sub.test=='survey'].groupby(['cohort','window']):
    v=g.iloc[0];r.append([coh[k],win[wi],int(v.weight_nonpositive_or_missing),int(v.design_excluded_N),int(g.N.min()),int(g.N.max()),int(v.PSUs),int(v.strata_N)])
tbl(['加权锚点','窗','权重缺失或≤0','设计变量排除总数','病种最小 N','病种最大 N','PSU 数','层数'],r)
para('HRS 使用 r10wtresp / r7wtresp，按 raestrat 分层、层内 raehsamp 聚类。CHARLS 使用 r1wtrespb（官方变量标签确认家庭及个人无应答调整）和 communityID 聚类。加权估计用配对 PSU 影响函数，层内中心化并作有限 PSU 数修正。自答压测要求基线及窗口内每次可识别的在世访谈均有明确自答记录。')
proxy=readj(W/'proxy_observation.json')
z=sub[(sub.test=='self_only')&(sub.cohort=='charls_w1')&(sub.window=='extended')]
para(f'CHARLS W5、W6 另外核查人口学和可用的认知模块代理标志。健康模块缺少明确自答且没有已知代理证据者仍标为未知。W5 有 {proxy["5"]["unknown"]:,}/{proxy["5"]["live"]:,} 次在世访谈状态未知，W6 有 {proxy["6"]["unknown"]:,}/{proxy["6"]["live"]:,} 次未知。12 年严格自答分析实际配对 {int(z.N.min()):,}–{int(z.N.max()):,} 人，其中死亡 {int(z.events.min()):,}–{int(z.events.max()):,} 人。长随访幸存者容易因缺少代理状态被排除，应单独看待该敏感性结果。稀疏末段的区间模型在原信息矩阵奇异时改用相同分段似然的直接数值优化，配对方差继续使用家庭总分数。')
r=[]
for (k,wi),z in sub[sub.test.isin(['survey','self_only','age45','cumulative'])].groupby(['cohort','window']):
    main=sub[(sub.test=='adjustment')&(sub.cohort==k)&(sub.window==wi)].set_index('disease')
    for test,g in z.groupby('test'):
        g=g.set_index('disease');r.append([coh[k],win[wi],test,f(main.ratio.median()),f(g.ratio.median()),f'{((g.estimate*main.estimate)>0).sum()}/8'])
tbl(['队列','随访','压测','主分析 RHR 中位数','压测 RHR 中位数','同向病种'],r)
para('CHARLS 年龄扩展沿用已有 ≥45 岁全集的 20 份插补，基线合格 16,212 人；主队列 12,935 人。早波 HRS W4/W8 用精确死亡月与完整协变量个案，调整年龄、性别、教育、种族、婚姻、吸烟，无需对这一简化集复制插补结果。')
r=[]
for k in ('hrs_w4','hrs_w7','hrs_w8','hrs_w10'):
    cond=st[(st.cohort==k)&((st.test=='early_wave')|((st.test=='adjustment')&(st.model=='A')))]
    a=cond[cond.contrast=='total'];b=cond[cond.contrast=='exclusion'];r.append([coh[k],f'{a.N.min():,}–{a.N.max():,}',stat(a),stat(b)])
tbl(['HRS 基线','病种配对 N','官方 RHR 中位数（>1 病种）','剔除 RHR 中位数（>1 病种）'],r)
r=[]
for (k,test),g in sub[sub.test.isin(['fi30','fibin'])].groupby(['cohort','test']):
    v=g.iloc[0];r.append([coh[k],test,int(v.fi_valid),int(v.fi_frail),f'{v.fi_prevalence:.1%}',f(g.ratio.median()),f'{(g.ratio<1).sum()} / {(g.ratio>1).sum()}'])
tbl(['锚点','FI 定义','基线 FI 有效 N','基线衰弱 N','基线衰弱率','R-sHR 中位数','<1 / >1 病种'],r)
para('两种 FI 均逐波重建，28 项中须至少 23 项有效。fi30 沿用连续计分。fibin 将自评健康、视力和记忆自评的一般/差记 1，十词回忆正确 ≤3 记 1，其余原二元条目保持原计分，以 ≥0.25 判衰弱。分别重建基线阴性风险集、首次新发与竞争死亡。表中患病率和方向均由观测数据决定。')
para('Gate 4 的完整 CSV、工作簿、指标 JSON、机制审计与代码见 SHA-256 清单。')
report=OUT/'step4_mechanism_and_sensitivity_report.md';report.write_text('\n'.join(lines)+'\n')
artifacts=[*files,book,report,metrics,*[AUD/s for s in ('step4a_mechanism.json','step4b_drift.json','step4c_simulation.json')],*[ROOT/'src'/s for s in ('09_mechanism_time_split.R','10_wave_depth_drift.R','11_calibrated_simulation.R','12_sensitivity_stress_tests.R','step4_common.R','step4_prepare.py','step4_sim.cpp','step4_stress_inputs.py','step4_deliver.py')]]
manifest={str(p.relative_to(ROOT)):sha(p) for p in artifacts if not any(part.startswith(('._','.DS_Store')) for part in p.parts)}
assert len(manifest)==len(artifacts) and len(files)==7
jsonout(AUD/'step4_manifest_sha256.json',manifest)
assert all(sha(ROOT/k)==h for k,h in readj(AUD/'step4_manifest_sha256.json').items())
print(summary,flush=True)
