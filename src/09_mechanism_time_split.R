stopifnot(system2(Sys.getenv("ANALYSIS_PYTHON", unset="python3"),c("-B","src/step4_prepare.py","base"))==0)
source("src/step4_common.R")
severity <- function(obj,t){
 d <- obj$d;end <- if(t==1)4 else 16
 cols <- function(s,w)d[[paste0(s,"_w",w)]]
 base <- cols("adl",t)==0 & cols("iadl",t)==0
 last <- rep(0,nrow(d));first <- rep(Inf,nrow(d))
 for(w in (t+1):end){
  tm <- cols("live_month",w)-d$baseline_month;a <- cols("adl",w);b <- cols("iadl",w)
  hit <- which(is.finite(tm)&tm>=last&is.infinite(first)&(a==1|b==1));first[hit] <- tm[hit]
  neg <- which(is.finite(tm)&tm>=last&is.infinite(first)&a==0&b==0);last[neg] <- tm[neg]
 }
 dead <- d$death==1;dt <- if(t==1)ifelse(is.finite(d$R_strict),(d$L+d$R_strict)/2,d$L) else d$followup_exact
 time <- ifelse(is.finite(first),first,ifelse(dead,dt,last));status <- ifelse(is.finite(first),1L,ifelse(dead,2L,0L))
 aj <- function(sel,h){
  ii <- which(sel&base&is.finite(time));tt <- time[ii];ss <- status[ii];m <- sort(unique(tt));at <- match(tt,m);n <- rev(cumsum(rev(tabulate(at,length(m)))));a <- tabulate(at[ss==1],length(m));b <- tabulate(at[ss==2],length(m))
  S <- c(1,cumprod(1-(a+b)/n));sum((head(S,-1)*a/n)[m<=h])
 }
 rbindlist(lapply(c("arthr","lung","heart","hibp","psych"),function(ds){
  xx <- exposures(d,obj$key,ds);g <- paste0(xx$ref,xx$harm)
  rbindlist(lapply(if(t==1)c("11","10","00","01") else c("11","10","00"),function(gr){
   sel <- g==gr;fi <- cols("fi_v2",t)[sel];ad <- cols("adl",t)[sel];ia <- cols("iadl",t)[sel];ce <- cols("cesd",t)[sel]
   data.table(cohort=obj$key,disease=ds,group=gr,N=sum(sel),fi_N=sum(is.finite(fi)),fi_median=median(fi,na.rm=TRUE),fi_mean=mean(fi,na.rm=TRUE),fi_sd=sd(fi,na.rm=TRUE),adl_N=sum(is.finite(ad)),adl_rate=mean(ad,na.rm=TRUE),iadl_N=sum(is.finite(ia)),iadl_rate=mean(ia,na.rm=TRUE),cesd_N=sum(is.finite(ce)),cesd_median=median(ce,na.rm=TRUE),cesd_mean=mean(ce,na.rm=TRUE),incident_risk_N=sum(sel&base&is.finite(time),na.rm=TRUE),disability_cif24=aj(sel,24),disability_cif48=aj(sel,48))
  }))
 }))
}
splitcell <- function(obj,ds){
 k <- obj$key;C <- k=="charls_w1";tag <- if(C)"_ext" else "";rr <- risk(obj,ds,tag);i <- rr$i;e <- rr$e[i,];x <- expo(rr$x$ref,rr$x$harm,C);g <- obj$d$hh[i]
 cuts <- if(k=="hrs_w7")c(0,24,72,120) else c(0,24,72);S <- length(cuts);ends <- c(cuts[-1],Inf)
 rows <- lapply(1:20,function(m){
  Z <- obj$A[[m]][i,,drop=FALSE]
  ff <- lapply(x,function(v){
   if(C){p <- tvpe(v[i],Z,e,g,obj$G,seq(0,120,24),c(1,2,2,3,3,3));return(lapply(1:S,function(j)list(b=p$b[j],psi=p$psi[,j])))}
   lapply(1:S,function(j){
    use <- which(e$time>cuts[j]|(j==1&e$time==0));y <- e[use,];y$status <- y$status*(y$time<=ends[j]);y$time <- pmin(y$time,ends[j])-cuts[j]
    coxfit(cbind(v[i][use],thin(Z[use,,drop=FALSE])),y,g[use],obj$G,"Cox")
   })
  })
  es <- lapply(1:S,function(j){
   f <- lapply(ff,'[[',j);active <- e$time>cuts[j]|(j==1&e$time==0);effects(f,sum(active),sum(active&e$status==1&e$time<=ends[j]),TRUE)
  })
  # Joint household IF retains covariance between early and late estimates.
  compare <- function(j){
   a <- es[[1]]$total;b <- es[[j]]$total;a$b <- a$b-b$b;a$V <- sum((a$ifn-b$ifn)^2);a$bref <- NA_real_;a$contrast <- "early_minus_late";a$ifn <- NULL;as.data.table(a)[,period:=paste0("first_vs_",cuts[j])]
  }
  out <- rbindlist(lapply(1:S,function(j)rbindlist(lapply(es[[j]],function(q){q$ifn <- NULL;as.data.table(q)}))[,period:=paste(cuts[j],ends[j],sep="-")]))
  rbindlist(c(list(out),lapply(unique(c(3,S)),compare)))
 })
 reduceMI(rbindlist(rows),c("period","contrast"))[,c("cohort","disease"):=list(k,ds)]
}
# Estimate a paired ordinal time slope over the prespecified windows. In W7
# also fit the combined >72-month risk set for the common cross-country test.
hrs_trend <- function(obj,ds){
 r <- risk(obj,ds,"");i <- r$i;e <- r$e[i,];hh <- obj$d$hh[i];G <- obj$G
 cuts <- if(obj$key=="hrs_w7")c(0,24,72,120) else c(0,24,72)
 parts <- rbindlist(lapply(seq_along(cuts),function(j){
   end <- c(cuts[-1],Inf)[j];ii <- which(e$time>cuts[j]|(j==1 & e$time==0))
   # Preserve exact baseline-month events as a positive interval ending at 0.
   data.table(id=ii,start=if(j==1)-0.5 else cuts[j],stop=pmin(e$time[ii],end),event=e$status[ii]*(e$time[ii]<=end),ord=(j-1)/(length(cuts)-1))
 }))
 versions <- list(pre=r$x$ref[i],harm=r$x$harm[i])
 rows <- lapply(seq_len(20),function(m){
  Z <- obj$A[[m]][i,,drop=FALSE]
  fits <- lapply(versions,function(x){
   v <- x[parts$id];X <- cbind(trend=v*parts$ord,baseline=v,Z[parts$id,,drop=FALSE])
   f <- coxph(Surv(start,stop,event)~X,parts,cluster=hh[parts$id],ties="breslow",singular.ok=FALSE)
   list(b=unname(coef(f)[1]),psi=wsum(residuals(f,type="dfbeta")[,1],hh[parts$id],G))
  })
  make <- function(n,b,ps) data.table(contrast=n,b=b,V=sum(ps^2),bref=NA_real_,N=length(i),events=sum(e$status))
  a <- fits$pre;b <- fits$harm
  out <- rbind(make("trend_pre",a$b,a$psi),make("trend_harm",b$b,b$psi),make("trend_harm_minus_pre",b$b-a$b,b$psi-a$psi))
  out[,period:="normalized_window_rank"]
  if(obj$key=="hrs_w7"){
   earlylate <- lapply(versions,function(v){
    lapply(c(FALSE,TRUE),function(late){
      ii <- if(late)which(e$time>72) else seq_along(i)
      y <- e[ii,];if(late)y$time <- y$time-72 else {y$status <- y$status*(y$time<=24);y$time <- pmin(y$time,24)}
      coxfit(cbind(v[ii],thin(Z[ii,,drop=FALSE])),y,hh[ii],G,"Cox")
    })
   })
   q <- Map(function(h,p)list(b=h$b-p$b,psi=h$psi-p$psi),earlylate$harm,earlylate$pre)
   u <- make("early_minus_late",q[[1]]$b-q[[2]]$b,q[[1]]$psi-q[[2]]$psi)[,period:="first_vs_pooled72"]
   out <- rbind(out,u)
  }
  out
 })
 reduceMI(rbindlist(rows),c("period","contrast"))[,c("cohort","disease"):=list(obj$key,ds)]
}
all <- sev <- ph <- list()
for(k in names(samples)){
 obj <- getobj(k);t <- switch(k,hrs_w10=10L,hrs_w7=7L,charls_w1=1L)
 all[[k]] <- rbindlist(mapjobs(shared,function(ds)cached(paste("split",k,ds,sep="_"),function()splitcell(obj,ds))))
 if(t>1)all[[k]] <- rbind(all[[k]],rbindlist(mapjobs(shared,function(ds)cached(paste("phtrend",k,ds,sep="_"),function()hrs_trend(obj,ds)))))
 sev[[k]] <- severity(obj,t)
 if(t>1)ph[[k]] <- rbindlist(lapply(shared,function(ds){
  p <- readRDS(file.path(work,"mortality",paste(k,ds,"mort.official.Cox.A.rds",sep=".")))$imputations
  q <- dcast(p[contrast%in%c("beta_ref","beta_harm")],imputation~contrast,value.var="PH")
  q[,.(cohort=k,disease=ds,imputation,p_pre=beta_ref,p_harm=beta_harm,chi2_pre=qchisq(beta_ref,1,lower.tail=FALSE),chi2_harm=qchisq(beta_harm,1,lower.tail=FALSE))]
 }))
 message("09 completed ",k)
}
tt <- rbindlist(all);severity_table <- rbindlist(sev);ph <- rbindlist(ph)
sec <- fread(file.path(TAB,"step3_secondary_outcomes_distortion.csv"))[disease%in%shared & outcome%in%c("fi_v2","adl","iadl","dep") & model=="A"&window=="official"& (contrast=="total" | (cohort=="charls_w1"&engine=="CSevent_PE"&contrast%in%c("shapley01","shapley10")))]
stopifnot(nrow(sec)==352)
fwrite(tt,file.path(TAB,"step4a_time_split_mortality.csv"));fwrite(sec,file.path(TAB,"step4a_competing_risk_decomp.csv"));fwrite(severity_table,file.path(TAB,"step4a_severity_gradient.csv"))
dumpj(list(seed=20261211,excluded="HRS W7 memry independent flags",wald=tt[contrast=="early_minus_late"],paired_time_slope=tt[period=="normalized_window_rank"],schoenfeld=ph,ph_summary=ph[,.(median_chi2_pre=median(chi2_pre),median_chi2_harm=median(chi2_harm),median_chi2_change=median(chi2_harm-chi2_pre),pre_median_p=median(p_pre),harm_median_p=median(p_harm)),by=.(cohort,disease)],split_counts="CHARLS descriptive counts use strict-bound midpoints; regression integrates exact or interval likelihood across all boundaries.",severity="Observed first ADL/IADL difficulty among baseline negatives, Aalen-Johansen 24/48 months, death competing; independent censoring assumed."),"step4a_mechanism.json")

