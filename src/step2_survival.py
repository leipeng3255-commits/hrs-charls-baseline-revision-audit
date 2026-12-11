from step2_fi import *
def evidence(a,t,c):
    idx=a.index; end=4 if c else 16
    dates={};live={};flags={};reports={};samples={};links={}
    def addsource(p,cols):
        b=read(p,['ID',*cols],'ID');assert b.index.str.fullmatch(r'\d{12}').all()
        common=b.index.intersection(idx);links[p.name]={'source_n':len(b),'anchor_n':len(idx),'matched_n':len(common),'source_match_pct':pct(len(common),len(b)),'anchor_match_pct':pct(len(common),len(idx))}
        return align(b,idx)
    for w in range(t,end+1):
        st=num(a,f'r{w}iwstat')
        dates[w]=ym(num(a,f'r{w}'+('iwy' if c else 'iwendy')),num(a,f'r{w}'+('iwm' if c else 'iwendm')))
        live[w]=dates[w].where(num(a,f'inw{w}').eq(1)&st.isin([1,2]))
        flags[w]=st.isin([2,3,5,6]);reports[w]=dates[w].where(st.isin([3,5,6]))
    start=dates[t]; dy=num(a,'radyear');dm=num(a,'radmonth')
    if c:
        e=align(read(RAW/'h_charls/H_CHARLS_EOL_a.dta',['ID','raxyear','raxmonth'],'ID'),idx)
        conflict=(dy.notna()&e.raxyear.notna()&dy.ne(e.raxyear))|(dy.eq(e.raxyear)&dm.notna()&e.raxmonth.notna()&dm.ne(e.raxmonth))
        dm=dm.combine_first(e.raxmonth.where(dy.isna()|dy.eq(e.raxyear))).mask(conflict)
        dy=dy.combine_first(e.raxyear).mask(conflict)
        for w in [3,4,5,6]:
            path=NEW/('W6_2023_sample_infor.dta' if w==6 else f'W{w}_sample_infor.dta')
            s=addsource(path,['died','crosssection','iyear','imonth','res_wave']);samples[w]=s
            report=ym(s.iyear,s.imonth);dead=s.died.eq(1)
            if w<=4:reports[w]=reports[w].combine_first(report.where(dead))
            else:
                dates[w]=report;live[w]=report.where(s.died.eq(0));flags[w]=dead;reports[w]=report.where(dead)
            q=links[path.name];q['alive_status']=int(s.died.eq(0).sum());q['dead_status']=int(dead.sum())
            if w==6:q['matched_by_year']={str(int(y)):int(n) for y,n in s.res_wave.value_counts().items()}
        exits={}
        for w,p in [(2,'W2_exit_interview.dta'),(5,'W5_exit_module.dta')]:
            ex=addsource(NEW/p,['exb001_1','exb001_2','exb002'])
            exits[w]=ym(ex.exb001_1,ex.exb001_2).where(ex.exb002.eq(1))
    dd=ym(dy,dm);risk=~num(a,f'r{t}iwstat').eq(3)&~dd.lt(start)&start.notna()
    out=pd.DataFrame({'baseline_month':start,'baseline_risk':risk},index=idx)
    for w in live:out[f'live_month_w{w}']=live[w]
    def window(lastwave,tag):
        cutoff=dates[lastwave].max()
        event=pd.concat([flags[w] for w in range(t,lastwave+1)],axis=1).any(axis=1)
        event|=dd.between(start,cutoff)|(dd.isna()&dy.gt((start-1)//12)&dy.lt((cutoff-1)//12))
        event&=~dd.gt(cutoff)
        if c and lastwave==6:event|=out.death.eq(1)
        exact=dd.copy()
        if c:
            for w,v in exits.items():
                if w<=lastwave:exact=exact.combine_first(v.where(~conflict&(dy.isna()|dy.eq((v-1)//12))))
        known=event&risk
        exact=exact.where(known&exact.between(start,cutoff))
        last=start.copy();lw=pd.Series(t,index=idx);upper=missing(idx);bound=missing(idx);fallback=pd.Series(False,index=idx);first=missing(idx)
        for w in range(t,lastwave+1):
            v=live[w];eligible=v.notna()&first.isna()&(exact.isna()|v.le(exact))
            last=last.mask(eligible,v);lw=lw.mask(eligible,w)
            flagged=flags[w]&first.isna()&known
            obs=reports[w]
            # Status 2 dates the living interview, not the death report.
            potential=dates[w].dropna()
            median=float(potential.median());endmonth=float(potential.max())
            if not c and w<lastwave:
                later=num(a,f'r{w}iwstat').eq(2)
                nextmonth=dates[w+1].median();nextend=dates[w+1].max()
            else:later=pd.Series(False,index=idx);nextmonth=median;nextend=endmonth
            med=pd.Series(median,index=idx).mask(later,nextmonth)
            maxwave=pd.Series(endmonth,index=idx).mask(later,nextend)
            usable=obs.where(obs.ge(last))
            u=usable.combine_first(med.where(med.gt(last))).combine_first(maxwave.where(maxwave.ge(last)))
            upper=upper.mask(flagged,u);bound=bound.mask(flagged,usable.combine_first(maxwave));fallback|=flagged&usable.isna()
            first=first.mask(flagged,w)
        # A confirmed death year can narrow the bounds even with no recorded month.
        yu=12*dy+12;yl=12*dy+1
        upper=upper.fillna(cutoff);bound=bound.fillna(cutoff)
        upper=upper.mask(yu.ge(last)&yu.lt(upper),yu);bound=bound.mask(yu.ge(last)&yu.lt(bound),yu)
        upper=upper.where(upper.ge(last),bound)
        L=last.where(~known,exact.combine_first(last));R=pd.Series(np.inf,index=idx).where(~known,exact.combine_first(upper))
        out['death'+tag]=event.astype(float).where(risk)
        out['L'+tag]=(L-start).where(risk);out['R'+tag]=(R-start).where(risk)
        out['R_strict'+tag]=(exact.combine_first(bound)-start).where(known,out['R'+tag])
        out['followup_exact'+tag]=(last.where(~event,exact)-start).where(risk)
        out['followup_mid'+tag]=out['L'+tag].where(~known,(out['L'+tag]+out['R'+tag])/2)
        out['death_exact'+tag]=known&exact.notna();out['report_month_surrogate'+tag]=known&exact.isna()&fallback
        out['last_alive_wave'+tag]=lw.where(risk);out['death_report_wave'+tag]=first
        assert (out.loc[risk,'L'+tag]>=0).all() and (out.loc[risk,'R'+tag]>=out.loc[risk,'L'+tag]).all()
        assert np.isfinite(out.loc[known,'R'+tag]).all()
        return known
    base=window(end,'')
    if c:
        assert base.sum()==1829, int(base.sum())
        previous=base
        for w in [5,6]:
            added=flags[w]&~previous&risk
            links['increment_w'+str(w)]={'new_deaths':int(added.sum()),'alive_linked':int((live[w].notna()&risk).sum()),'alive_after_prior_death':int((live[w].notna()&previous).sum())}
            previous=previous|added
        window(6,'_ext')
    for lo,hi in [(0,24),(24,72),(72,np.inf)]:
        key='seg_'+str(lo);fu=out.followup_exact
        out[key+'_months']=(fu-lo).clip(lower=0,upper=hi-lo);out[key+'_death']=((fu.gt(lo) if lo else fu.ge(0))&fu.le(hi)&out.death.eq(1)).astype(float).where(fu.notna())
    return out,samples,links

def incidence(out,fw,t,end,tag=''):
    death=out['death'+tag];dl=out['L'+tag];dr=out['R'+tag]
    for name in ['frail','adl','iadl','dep','dep_sens']:
        short='fi' if name=='frail' else name
        at=fw[t][name].eq(0)&out.baseline_risk
        last=pd.Series(0.,index=out.index);L=missing(out.index);R=L.copy();first=L.copy()
        for w in range(t+1,end+1):
            m=out[f'live_month_w{w}']-out.baseline_month
            valid=m.ge(last)&(death.eq(0)|m.le(dl))&first.isna()&at
            y=fw[w][name];hit=valid&y.eq(1);L=L.mask(hit,last);R=R.mask(hit,m);first=first.mask(hit,w);last=last.mask(valid&y.eq(0),m)
        comp=first.isna()&death.eq(1)
        out['first_'+short+tag]=first;out['event_'+short+tag]=pd.Series(np.select([first.notna(),comp],[1,2],0),index=out.index).where(at)
        out['L_'+short+tag]=L.combine_first(dl.where(comp)).fillna(last).where(at)
        out['R_'+short+tag]=R.combine_first(dr.where(comp)).fillna(np.inf).where(at)
