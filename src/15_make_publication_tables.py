from step5_common import *
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from openpyxl import Workbook
from openpyxl.styles import Font,Border,Side,Alignment
from openpyxl.utils import get_column_letter
from textwrap import wrap
pub.mkdir(exist_ok=True)
def z(v,n=3):return '—' if pd.isna(v) else f'{v:.{n}f}'
def ci(r,log=False):
    return f'{z(r.estimate if log else r.ratio)} [{z(r.lo if log else r.ratio_lo)}, {z(r.hi if log else r.ratio_hi)}]'
def nint(n):return f'{int(round(n)):,}'
def nm(k,w='official'):
    if k in ['hrs_w4','hrs_w8']:return {'hrs_w4':'US RAND HRS (1998 baseline)','hrs_w8':'US RAND HRS (2006 baseline)'}[k]
    return cn[3 if w=='extended' else K.index(k)]
def el(name,**attrs):
    v=OxmlElement('w:'+name)
    for k,val in attrs.items():v.set(qn('w:'+k),str(val))
    return v
def document(wide=True):
    d=Document();s=d.sections[0];s.orientation=WD_ORIENT.LANDSCAPE if wide else WD_ORIENT.PORTRAIT
    s.page_width=Inches(11.7 if wide else 8.3);s.page_height=Inches(8.3 if wide else 11.7)
    s.left_margin=s.right_margin=Inches(.52);s.top_margin=s.bottom_margin=Inches(.49)
    st=d.styles['Normal'];st.font.name='Arial';st.font.size=Pt(9);st.paragraph_format.space_after=Pt(2);st.paragraph_format.line_spacing=1.03
    for nm0,size in [('Title',16),('Heading 1',13),('Heading 2',11)]:
        st=d.styles[nm0];st.font.name='Arial';st.font.size=Pt(size);st.font.color.rgb=RGBColor.from_string('172A37')
    return d
def head(d,text):
    p=d.add_paragraph();p.paragraph_format.keep_with_next=True;p.paragraph_format.space_before=Pt(5);r=p.add_run(text);r.bold=True;r.font.size=Pt(10)
def wordtable(d,cols,rows):
    width=(d.sections[0].page_width-d.sections[0].left_margin-d.sections[0].right_margin)/635
    weights=[min(38,max(7,len(c)*.64,np.quantile([len(str(row[j])) for row in rows],.88) if rows else 6)) for j,c in enumerate(cols)]
    lens=[int(width*s/sum(weights)) for s in weights]
    t=d.add_table(rows=0,cols=len(cols));t.autofit=False
    for col,w in zip(t.columns,lens):col.width=Inches(w/1440)
    bd=el('tblBorders')
    for edge in ('top','left','bottom','right','insideH','insideV'):
        bd.append(el(edge,val='single' if edge in ('top','bottom') else 'nil',sz=12,color='222222'))
    t._tbl.tblPr.append(bd);mar=el('tblCellMar')
    for edge,num in [('top',17),('bottom',17),('left',48),('right',48)]:mar.append(el(edge,w=num,type='dxa'))
    t._tbl.tblPr.append(mar)
    for k,row in enumerate([cols,*rows]):
        tr=el('tr');prop=el('trPr');prop.append(el('cantSplit'));tr.append(prop)
        if not k:prop.append(el('tblHeader',val='true'))
        for j,value in enumerate(row):
            tc=el('tc');pr=el('tcPr');pr.append(el('tcW',w=lens[j],type='dxa'));tc.append(pr)
            if not k:
                cb=el('tcBorders');cb.append(el('bottom',val='single',sz=6,color='222222'));pr.append(cb)
            pp=el('p');ppr=el('pPr');ppr.append(el('spacing',after=0,before=0));pp.append(ppr);rr=el('r')
            if not k:rpr=el('rPr');rpr.append(el('b'));rr.append(rpr)
            te=el('t');te.text=str(value);rr.append(te);pp.append(rr);tc.append(pp);tr.append(tc)
        t._tbl.append(tr)
def sheet(wb,name,title,cols,rows,note):
    a=wb.create_sheet(name);a.append([title]);a.append(cols);a.freeze_panes='B3'
    for row in rows:a.append(list(row))
    end=a.max_row;a.append([note]);a.merge_cells(start_row=end+1,start_column=1,end_row=end+1,end_column=len(cols))
    a.cell(end+1,1).alignment=Alignment(wrap_text=True,vertical='center');a.row_dimensions[end+1].height=max(32,15*len(wrap(note,125)))
    a.sheet_view.showGridLines=False;top=Side(style='medium',color='222222');bot=Side(style='thin',color='222222')
    for j,c in enumerate(cols,1):
        a.column_dimensions[get_column_letter(j)].width=min(50,max(13,len(c)+2,*[len(str(row[j-1]))+1 for row in rows[:200]]))
        a.cell(2,j).border=Border(top=top,bottom=bot);a.cell(end,j).border=Border(bottom=top)
    for r in a.iter_rows(min_row=1,max_row=end+1):
        for cell in r:cell.font=Font(name='Arial',size=9,bold=cell.row<=2)
    return a
def wb0():w=Workbook();w.remove(w.active);return w
def savepair(d,w,stem):d.save(pub/(stem+'.docx'));w.save(pub/(stem+'.xlsx'))
def block(d,w,sheetname,title,cols,rows,note='',new=False):
    if new:d.add_page_break()
    head(d,title);wordtable(d,cols,rows)
    if note:d.add_paragraph(note)
    sheet(w,sheetname,title,cols,rows,note)
def table1():
    d=document();w=wb0();d.add_heading('Table 1. Baseline characteristics and follow-up by revision status',0)
    strings='Age, years|Female|Education|Married or partnered|Ever smoked|Ever drank alcohol|Body mass index, kg/m²|Immediate and delayed recall|CES-D score|Depressive symptoms|Fair or poor self-rated health|At least two shared conditions|Disease-free frailty index|Frailty|Any ADL difficulty|Any IADL difficulty|Proxy at baseline|Subsequent interviews|Self/proxy switch'.split('|')
    vs='age female education married smoke_ever drink_ever bmi cognition cesd dep poor_health multimorbidity fi frail adl iadl proxy followup_waves ever_proxy_switch'.split();text=dict(zip(vs,strings))
    baselines=publication_baseline()
    for j,k in enumerate(['H10','H7','C1']):
        v=baselines[k];gs=v['group_N'];labs=['No denial','Any denial (f=6)'] if j<2 else ['No revision','Backfill only','Denial only','Both directions']
        cols=['Characteristic',*[labs[int(g)]+f' (N={nint(n)})' for g,n in gs.items()],'Max |SMD|','P value']
        rows=[];ed=iter(['Less than high school','High school or equivalent','Postsecondary'])
        for r in v['rows']:
            cells=[]
            for g in gs:
                h=r[g];digits=3 if r['variable']=='fi' else 1;cells.append(f"{z(h['median'],digits)} [{z(h['p25'],digits)}, {z(h['p75'],digits)}]" if 'median' in h else f"{nint(h['n'])}/{nint(h['valid'])} ({z(h['pct'],1)}%)")
            rows.append([next(ed) if r['variable']=='education' else text[r['variable']],*cells,z(r['max_pairwise_SMD']),pc(r['p'])])
        note='Unweighted median [IQR] or n/observed N (%). SMD is the largest absolute pairwise standardized mean difference. P values are omnibus Kruskal–Wallis or Pearson chi-square tests. Education shares one omnibus P value. The 28-item disease-free frailty index uses a threshold ≥0.25. ADL and IADL denote basic and instrumental activities of daily living.'
        block(d,w,k,cn[j],cols,rows,note,new=j>0)
    savepair(d,w,'Table1_baseline_characteristics')
def table2():
    d=document();w=wb0();d.add_heading('Table 2. Paired distortion of all-cause mortality associations',0)
    for j,k in enumerate(K):
        q=pick(mort,k);rows=[];sh=[]
        for ds in D:
            v=q[q.disease==ds].set_index('contrast');a=v.loc['total']
            rows.append([names[ds],nint(a.N),nint(a.events),z(v.loc['beta_ref'].ratio),z(v.loc['beta_harm'].ratio),ci(a),'—†' if abs(a.beta_reference)<.10 else z(a.beta_shift_pct,1),ci(v.loc['exclusion'])])
            if j>=2:
                u,vv=v.loc['shapley01'],v.loc['shapley10'];sh.append([names[ds],ci(u,True),ci(vv,True),z(a.estimate),z(cancel(u.estimate,vv.estimate),1)])
        cols=['Disease','Paired N','Deaths','Reference HR','Official HR','Paired RHR [95% CI]','Log shift (%)','Exclude disputers RHR [95% CI]']
        note='Core adjusted, pooled across completed covariate sets using Rubin’s rules. Reference is prospective history in HRS and baseline raw report in CHARLS. RHR is official HR divided by reference HR. Log shift is 100 × Δβ/βref. † Omitted when |β_ref| < 0.10 because relative log-HR shifts are unstable near the null. Exclusion compares the restricted sample with the full reference sample, using paired household influence functions.'
        block(d,w,['HRS 2010','HRS 2004','China official','China extended'][j],cn[j],cols,rows,note,new=j>0)
        if sh:block(d,w,'Directions '+str(j),'Directional contributions on the log-HR scale',['Disease','Backfill Δβ [95% CI]','Denial Δβ [95% CI]','Net Δβ','Cancellation (%)'],sh,'Cancellation = 100 × (1 − |net| / (|backfill| + |denial|)).')
    savepair(d,w,'Table2_mortality_distortion_shapley')
tests={'survey':'Survey weights','self_only':'Verified self-response','cumulative':'Prospective cumulative reference','adjustment':'Adjustment set','early_wave':'Early baseline','age':'Age interaction','sex':'Sex interaction','education':'Education interaction','age45':'Age ≥45 years','fi30':'FI ≥0.30','fibin':'Binary FI ≥0.25'}
def iq(s):return f'{z(s.median())} [{z(s.quantile(.25))}, {z(s.quantile(.75))}]'
def table3():
    d=document();w=wb0();d.add_heading('Table 3. Nonfatal outcomes and sensitivity analyses',0)
    q=four('a_competing_risk_decomp').query("contrast=='total'");rows=[]
    for j,k in enumerate(K[:3]):
        for o,label in zip(O,on):
            v=q[(q.cohort==k)&(q.outcome==o)];rows.append([cn[j],label,*[iq(v[v.engine.str.startswith(e)].ratio) for e in ['FG','CSevent','CSdeath']]])
    block(d,w,'A outcomes','A. Nonfatal outcomes across eight shared conditions',['Cohort','Incident outcome','Fine–Gray R-sHR','Nonfatal cause-specific RHR','Competing mortality RHR'],rows,'Cells show the across-disease median [IQR] of paired ratios, not model confidence intervals. Each cause-specific comparison uses the same baseline-negative outcome risk set.')
    a=four('d_sensitivity_stress_matrix').query("contrast=='total'");b=a[(a.level=='all')|((a.level=='interaction')&a.test.isin(['age','sex','education']))]
    for j,(heading,ss) in enumerate([('Design, reporting history, and eligibility',['survey','self_only','cumulative','age45']),('Adjustment and baseline replication',['adjustment','early_wave']),('Effect modification and alternative frailty definitions',['age','sex','education','fi30','fibin'])]):
        rr=[]
        for (test,k,wi,m),g in b[b.test.isin(ss)].groupby(['test','cohort','window','model'],sort=False):
            tag=tests[test]+(' · primary' if test=='self_only' and k=='charls_w1' and wi=='official' else ' · selected sample*' if test=='self_only' and wi=='extended' else '')
            rr.append([tag,nm(k,wi),'Simplified' if test=='early_wave' else adjustment[m],f'{nint(g.N.min())}–{nint(g.N.max())}',iq(g.ratio),f'{(g.ratio>1).sum()}/{len(g)}'])
        block(d,w,'B'+str(j+1),'BCD'[j]+'. '+heading,['Sensitivity analysis','Cohort','Model','Paired N range','Median ratio [IQR]','Ratio >1'],rr,('* '+pctwarn()+' Use the official 2011–2018 self-response analysis as the primary proxy sensitivity result.' if j==0 else 'Extended adjustment adds baseline health, cognition, and proxy status. Early baselines use complete-case simplified adjustment.' if j==1 else 'Interaction ratios compare ≥65 vs 50–64 years, women vs men, or high school or higher vs lower education. Frailty contrasts are Fine–Gray R-sHRs.'),True)
    savepair(d,w,'Table3_nonfatal_and_sensitivity_summary')
def box():
    source=root/'config/manuscript_templates/box1.md.in'
    d=document(False)
    for line in source.read_text().splitlines():
        if line.startswith('# '):d.add_heading(line[2:],0)
        elif line.startswith('## '):head(d,line[3:])
        elif line.startswith('**'):
            tag,body=line[2:].split('** ',1)
            para=d.add_paragraph();para.add_run(tag+' ').bold=True;para.add_run(body)
        elif line:d.add_paragraph(line)
    d.save(pub/'Box1_checklist.docx')
    (pub/'Box1_checklist.md').write_text(source.read_text())

if __name__=='__main__':
    from step5_supplement import supplement
    for fn in (table1,table2,table3,box):fn();print(fn.__name__,flush=True)
    supplement(globals().copy());print('Supplementary tables complete',flush=True)
