from step2_common import *
def deliver(m):
    b=m['bug']; q=m['qa'];out=m['outcomes']; title={'H10':'HRS W10（2010）','H7':'HRS W7（2004）','C1':'CHARLS W1（2011）','C1_45':'CHARLS W1（≥45 岁）'}; keys=['H10','H7','C1']
    report=['# Step 2 队列构建与修订流行病学报告','', '## Gate 2 核心摘要','']
    def para(s):report.extend([s,''])
    def table(head,rows):
        report.extend(['| '+' | '.join(head)+' |','|'+'|'.join(['---']*len(head))+'|'])
        for r in rows:report.append('| '+' | '.join(map(str,r))+' |')
        report.append('')
    def estimate(r):return f"{r['estimate']:.2f} [{r['lower']:.2f}, {r['upper']:.2f}]"
    ns=[m['strobe'][k]['final'] for k in keys]
    para(f'主跨国锚点纳入 HRS 2010 年 {ns[0]:,} 人、CHARLS 2011 年 {ns[2]:,} 人；HRS 2004 年长程锚点纳入 {ns[1]:,} 人。三组基线均为 ≥50 岁。两个 HRS 锚点允许同一受访者重复入选，各锚点独立估计。')
    table(['锚点','主队列 N','任一共享病改写 n/N（%）','随访波数，每多一波 aPR [95% CI]','代理切换 aPR [95% CI]'],
        [[title[k],f"{m['strobe'][k]['final']:,}",f"{sum(n for i,n in m['table1'][k]['group_N'].items() if i!='0'):,}/{m['strobe'][k]['final']:,}（{100*sum(n for i,n in m['table1'][k]['group_N'].items() if i!='0')/m['strobe'][k]['final']:.1f}%）",
          *[estimate(next(r for r in m['models'][k] if r['outcome']=='any' and r['effect']=='aPR' and r['model']==2 and r['term']==v)) for v in ['followup_waves','proxy_switch']]] for k in keys])
    para(f"CHARLS W1 的 14 个慢病二元状态全部通过逐人重放核对。按相同的争议发生前状态比较，癌症题误触发血脂历史改写涉及 {b['distinct_people_wrong']} 人，血脂题本应触发而被漏改涉及 {b['distinct_people_missed']} 人。修复后 W1 的最终状态与发布版不同者为 {b['direct_decision_differences']['final_r1']['changed']} 人。")
    para(f"全部 W1 在险应答者中，官方窗口的 {out['C1']['death']['all']:,} 例死亡均有有限上下界；延展至 W6 共 {out['C1']['death_ext']['all']:,} 例。两国所有随访波次均有受访者达到 FI 的 24/30 项有效门槛。")
    for w,p in [(5,'W5_sample_infor.dta'),(6,'W6_2023_sample_infor.dta')]:
        source=q['C1']['sources'][p];added=q['C1']['sources']['increment_w'+str(w)]['new_deaths']
        para(f"W{w} 名册核对通过唯一 ID 断言，{source['source_n']:,} 个 ID 中有 {source['matched_n']:,} 个匹配 W1，应答者中新增确认死亡 {added:,} 人。")
    para('以下比较为未加权的样本描述与观察过程关联。随访参与波数和代理切换发生在基线之后，不能解释为基线干预的因果效应。')
    report.extend(['## 慢病重放与血脂源码取证',''])
    para('以 W1 原始 da007 为起点，按 do 文件逐行施加 W2、W3、W4 的 e 值赋值，包括 preload 的回看顺序与 W3 的 .x 分支。25,586 人 × 14 病 × 4 波的二元/缺失状态与发布文件核对。发布表未单列 inwlh；W3 新进入者的生命历程分支以发布的 .x 标记辅助识别。W1 受访者不进入该分支。扩展缺失字母之间的区分未作为一致性判定目标。')
    table(['原始健康表','原始人数','链接 harmonized 总表','链接 W1 基线','链接总表率'],[[f'W{w}',r['raw'],r['linked_master'],r['linked_baseline'],f"{100*r['linked_master']/r['raw']:.2f}%"] for w,r in b['links'].items()])
    counts=b['distinct_per_target_and_direction'];bugs=b['direct_decision_differences']
    table(['目标状态','误改0→1','误改1→0','误改人数（去重）','漏改0→1','漏改1→0','漏改人数（去重）','修复后最终差异'],[[f'r{i}dyslipe',*[counts.get(f'{i}_{v}',0) for v in ['wrong_0to1','wrong_1to0','wrong_any','missed_0to1','missed_1to0','missed_any']],bugs[f'final_r{i}']['changed']] for i in [1,2,3]])
    para('直接误改/漏改按官方分支执行前的状态做反事实判断；最终差异来自从 W1 开始的独立修复版全程重放，包含后续传播。跨波、跨方向人数允许重叠。逐语句触发范围为原文 L8821–8834 和 L10753–10768。')
    report.extend(['## 死亡随访与链接',''])
    table(['窗口','全部死亡','精确年月','仅区间','以波次时间代替个人死亡报告月','主队列死亡'],[[title[k]+(' 延展' if tag else ''),*[out[k]['death'+tag][v] for v in ['all','exact_all','interval_all','median_upper_all','main']]] for k in keys for tag in (['','_ext'] if k=='C1' else [''])])
    for w in [5,6]:
        r=q['C1']['sources']['increment_w'+str(w)];p='W5_sample_infor.dta' if w==5 else 'W6_2023_sample_infor.dta';link=q['C1']['sources'][p]
        para(f"W{w} 名册共有 {link['source_n']:,} 个唯一 ID，匹配 W1 应答者 {link['matched_n']:,}。在基线在险者中确认存活 {r['alive_linked']:,} 人，首次确认死亡 {r['new_deaths']:,} 人，已确认死亡后又标存活 {r['alive_after_prior_death']} 人。")
    para('W6 使用合并名册的 res_wave 区分 2021、2022、2023 年。死亡缺月者保存末次确认存活至首次死亡报告的月数；若缺报告月，另存波末保守上界 R_strict 及替代日期标志。严格区间分析宜使用 R_strict。中点列供描述。仅阳历 Exit 日期可用于补月。')
    report.extend(['## STROBE 纳排与次结局起始风险集',''])
    table(['锚点','应答','年龄缺失','年龄低于门槛','年龄合格','基线前死亡/无基线月排除','无有效随访排除','随访合格','八病全缺排除','最终 N'],[[title[k],*[s[i] for i in ['baseline','missing_age','below_age','age_eligible','excluded_prebaseline_or_date','excluded_no_followup','valid_followup','all_core_missing','final']]] for k,s in m['strobe'].items()])
    table(['锚点','未衰弱','无 ADL 失能','无 IADL 失能','无抑郁','无抑郁（敏感阈值）'],[[title[k],*[s['risk_sets'][i] for i in ['frail','adl','iadl','dep','dep_sens']]] for k,s in m['strobe'].items()])
    para('纳排以基线原答/前瞻疾病矩阵为准；有死亡证据的同月死亡保留。存活且没有正随访人月者在“无有效随访”步骤排除。随后各次结局分别要求自身的基线状态有效且为阴性。')
    report.extend(['## 基线 Table 1 与修订预测',''])
    for k in keys:
        tab=m['table1'][k];ids=list(tab['group_N']);names=['无观察到改写','仅0→1','仅1→0','双向'] if k=='C1' else ['无 f=6','≥1项 f=6']
        para('**'+title[k]+'**')
        table(['基线或过程特征',*[names[int(i)]+f"（n={tab['group_N'][i]:,}）" for i in ids],'最大绝对 SMD','总体 p'],[[r['label'],*[r[i]['display'] for i in ids],f"{r['max_pairwise_SMD']:.3f}",f"{r['p']:.3g}"] for r in tab['rows'] if r['variable'] in ['age','cognition','proxy','followup_waves']])
    para('连续变量为中位数 [P25, P75]；分类变量为人数/该项有效人数（%）。Excel 含全部变量和组别缺失数。CHARLS 的“无观察到改写”包括部分疾病缺少可比原答的受访者。')
    table(['锚点','改写结局','Model 2 完整病例/事件','每多一波 aPR [95% CI]','每多一波 aOR [95% CI]','代理切换 aPR [95% CI]','代理切换 aOR [95% CI]'],[
        [title[k],{'any':'任一','up':'任一0→1','down':'任一1→0'}[outcome],f"{rows[0]['N']:,}/{rows[0]['events']:,}",*[estimate(next(r for r in rows if r['effect']==effect and r['term']==term)) for term in ['followup_waves','proxy_switch'] for effect in ['aPR','aOR']]] for k in keys for outcome in (['any','up','down'] if k=='C1' else ['any']) for rows in [[r for r in m['models'][k] if r['model']==2 and r['outcome']==outcome]]])
    table(['锚点','Model 1 完整病例/事件','年龄每10岁 aPR [95% CI]','认知每1 SD aPR [95% CI]','基线多病 aOR [95% CI]'],[[title[k],f"{rs[0]['N']:,}/{rs[0]['events']:,}",*[estimate(next(r for r in rs if r['term']==v and r['effect']==e)) for v,e in [('age10','aPR'),('cognition_z','aPR'),('multimorbidity','aOR')]]] for k in keys for rs in [[r for r in m['models'][k] if r['model']==1 and r['outcome']=='any']]])
    para('模型采用 HC0 稳健方差。教育参考组为高中以下。全部病种及按年龄、性别、教育分层的分子、分母、方向率，以及每个模型项的估计、95% CI、p 值见 step2_metrics.json。HRS W10 的 alzhe/demen 缺少基线 f，依规则回退至 e，其方向率无法识别真实改写。')
    for k in ['H10','H7']:
        z=q[k]['core_person_trigger'];para(f"{title[k]} 发生二元改写的 {z['changed']:,} 人中，{z['at_least_one_nonunique_or_absent']:,} 人（{z['pct']:.2f}%）至少有一个改写病种未找到唯一候选触发波。")
    report.extend(['## 非疾病 FI 条目与覆盖',''])
    para('30 项等权；达到 24 项有效时计算缺陷比例，FI ≥0.25 为衰弱。自理需帮助反映五项基础 ADL 的严重程度，与单项困难相关。电话使用在 CHARLS W1 结构性缺失，HRS W16 缺少所选认知分项，CHARLS W5 缺少部分行动与视力题。各波均按同一有效项数门槛计算。')
    table(['FI 条目','HRS W10 基线缺失%','HRS W7 基线缺失%','CHARLS W1 基线缺失%'],[[r['zh'],*[f"{r[k]['pct']:.1f}" for k in keys]] for r in m['fi_alignment']])
    for k in keys:para(title[k]+' 主队列中各波可计算 FI 的人数为 '+ '，'.join(f'W{w} {n:,}' for w,n in q[k]['FI_measured_by_wave'].items())+'。')
    para('原始来源与字段映射见 fi_items_alignment.csv 和 codebook_locked.json。功能、情绪及认知量表为近似跨国对照；本阶段未检验量表测量等值性。中国发布文件中未确认设计分层变量，strata 保留缺失。')
    para('原始输入访问说明：隔离提取曾只读打开 file_inventory 中列明的项目外 CHARLS 原始表或压缩包。这一步超出了“仅在项目目录内读取”的字面范围。项目外原件未写入；后续重放与分析从项目内的只读隔离副本运行。来源及哈希见 step2_raw_sources.json。')
    para('执行范围止于 Gate 2。已运行模型仅包括修订画像的修正 Poisson 与 Logistic。')
    target=OUT/'step2_cohort_and_epi_report.md';target.write_text('\n'.join(report)+'\n')
    files=[ROOT/'config/codebook_locked.json',AUD/'step2_raw_sources.json',AUD/'step2_cohort_qc.json',AUD/'charls_dyslip_bug_forensics.json',AUD/'fi_items_alignment.csv',OUT/'step2_metrics.json',OUT/'tables/table1_baseline_by_rewrite.xlsx',target]
    files+=list((ROOT/'src').glob('step2_*.py'))+[ROOT/'src'/p for p in ['02_charls_raw_enrichment.py','03_build_analysis_cohorts.py','04_step2_epi_and_table1.py']]
    files+=list(CACHE.glob('*.parquet'))
    jsonout(AUD/'step2_manifest_sha256.json',{str(p.relative_to(ROOT)):sha(p) for p in sorted(files)})
    for relative,digest in json.loads((AUD/'step2_manifest_sha256.json').read_text()).items():
        assert sha(ROOT/relative)==digest,relative
    print('\n'.join(report[:report.index('## 慢病重放与血脂源码取证')]),flush=True)
