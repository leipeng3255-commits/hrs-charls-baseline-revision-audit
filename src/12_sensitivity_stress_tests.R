source("src/step4_common.R")
stopifnot(system2(Sys.getenv("ANALYSIS_PYTHON", unset="python3"),c("-B","src/step4_stress_inputs.py"))==0)
addaux <- function(obj,all45=FALSE){
 k <- obj$key;label <- samples[[k]];mi <- readRDS(sprintf("data_cache/mice_%s.rds",k))
 sel <- if(all45)rep(TRUE,length(mi$rowkey)) else mi$analysis50
 obj$group <- lapply(mi$covariates,function(a){
  data.frame(age=as.numeric(as.character(a$age[sel]))>=65,sex=as.character(a$female[sel])=="1",education=as.numeric(as.character(a$education[sel]))>=2)
 })
 obj$d <- cbind(obj$d,as.data.frame(fread(file.path(W,paste0(label,"_stress.csv")))[sel,]))
 if(k=="charls_w1")for(w in 5:6)obj$d[[paste0("proxy_w",w)]] <- obj$d[[paste0("checked_proxy_w",w)]]
 obj
}
design <- function(d,C){
 eligible <- is.finite(d$weight)&d$weight>0&!is.na(d$psu)
 strata <- if(C)rep("all",nrow(d)) else as.character(d$strata)
 eligible <- eligible & !is.na(strata);unit <- interaction(strata,d$psu,drop=TRUE)
 levels_used <- unique(unit[eligible]);grp <- match(unit,levels_used)
 st <- strata[match(levels_used,unit)];list(valid=eligible,group=grp,S=st,G=length(st))
}
surveyV <- function(ifn,s){
 # Center PSU influences within each sampling stratum. Domain nonparticipants
 # contribute zero. For singleton strata center on the grand mean.
 gs <- split(ifn,s);sum(vapply(gs,function(g)if(length(g)>1)length(g)*var(g) else (g-mean(ifn))^2,numeric(1)))
}
cell <- function(obj,ds,tag,test){
 k <- obj$key;C <- k=="charls_w1";d <- obj$d;r <- risk(obj,ds,tag);i <- r$i;e <- r$e;x <- expo(r$x$ref,r$x$harm,C)
 t <- switch(k,hrs_w10=10,hrs_w7=7,charls_w1=1)
 des <- design(d,C);wt <- NULL;hh <- d$hh;G <- obj$G;eng <- NULL
 if(test=="survey"){i <- i[des$valid[i]];wt <- d$weight;hh <- des$group;G <- des$G}
 if(test=="self_only"){
  waves <- t:(if(C)if(tag=="_ext")6 else 4 else 16)
  flags <- lapply(waves,function(w){seen <- !is.na(d[[paste0("live_month_w",w)]])|w==t;proxy <- d[[paste0("proxy_w",w)]];!seen|(!is.na(proxy)&proxy==0)})
  valid <- Reduce("&",flags);i <- i[valid[i]]
 }
 if(test=="cumulative")x <- list(ref=r$x$cum,harm=r$x$harm)
 if(test%in%c("fi30","fibin")){
  e <- load_endpoint(d,k,test,"");e$status <- as.integer(e$code==1);e$time <- e$mid
  i <- which(!is.na(r$x$ref)&!is.na(r$x$harm)&(!is.na(r$x$cum)|C)&is.finite(e$time)&!is.na(e$code))
  if(C)i <- which(!is.na(r$x$ref)&!is.na(r$x$harm)&is.finite(e$time)&!is.na(e$code))
  x <- list(ref=r$x$ref,harm=r$x$harm);eng <- "FG"
 }
 fg <- if(identical(eng,"FG"))fgexpand(e[i,]) else NULL
 starts <- new.env()
 fitat <- function(ii,m){
  if(identical(eng,"FG")){
   z <- lapply(names(x),function(nm){q <- coxfit(cbind(x[[nm]][ii],thin(obj$A[[m]][ii,,drop=FALSE])),e[ii,],hh[ii],G,"FG",g=fg,initial=starts[[nm]]);starts[[nm]] <- q$coefficients;q});names(z) <- names(x);return(z)
  }
  fitted_versions(obj,x,ii,e,m,tag,wt,hh,G)
 }
 rows <- lapply(seq_len(20),function(m){
  sub <- test%in%c("age","sex","education")
  groups <- if(sub)list(low=i[!obj$group[[m]][[test]][i]],high=i[obj$group[[m]][[test]][i]]) else list(all=i)
  values <- lapply(groups,function(ii){
   fits <- fitat(ii,m);effects(fits,length(ii),sum(e$status[ii]),TRUE)
  })
  if(sub){
   diff <- Map(function(hi,lo){hi$b <- hi$b-lo$b;hi$bref <- NA_real_;hi$ifn <- hi$ifn-lo$ifn;hi$V <- sum(hi$ifn^2);hi$N <- hi$N+lo$N;hi$events <- hi$events+lo$events;hi},values$high,values$low)
   values$interaction <- diff
  }
  rbindlist(lapply(names(values),function(g)rbindlist(lapply(values[[g]],function(q){
   if(test=="survey")q$V <- surveyV(q$ifn,des$S);q$ifn <- NULL;as.data.table(q)
  }))[,level:=g]))
 })
 out <- reduceMI(rbindlist(rows),c("level","contrast"))
 if(test=="survey"){
  nu <- max(1,des$G-length(unique(des$S)));out[,design_df:=nu]
  # Use the more conservative of the complete survey and Rubin quantiles.
  h <- pmax(out$hi-out$estimate,qt(.975,nu)*out$se);out[,c("lo","hi","ratio_lo","ratio_hi","p"):=list(estimate-h,estimate+h,exp(estimate-h),exp(estimate+h),pmax(p,2*pt(-abs(estimate/se),nu),na.rm=TRUE))]
  out[,c("weight_nonpositive_or_missing","design_excluded_N","PSUs","strata_N"):=list(sum(!is.finite(d$weight)|d$weight<=0),sum(!des$valid),des$G,length(unique(des$S)))]
 }
 out[,c("cohort","disease","test","window","model"):=list(k,ds,test,if(tag=="_ext")"extended" else "official","A")]
 if(test%in%c("fi30","fibin")){b <- d[[paste0(test,"_baseline")]];out[,c("fi_valid","fi_frail","fi_prevalence"):=list(sum(!is.na(b)),sum(b==1,na.rm=TRUE),mean(b,na.rm=TRUE))]}
 out
}
res <- list()
for(k in names(samples)){
 obj <- addaux(getobj(k));C <- k=="charls_w1"
 for(tag in if(C)c("","_ext") else ""){
  tests <- c("survey","self_only",if(!C)"cumulative",if(k=="hrs_w10"|(C&&tag=="_ext"))c("age","sex","education"),if(tag=="")c("fi30","fibin"))
  for(test in tests){
   res[[paste(k,tag,test)]] <- rbindlist(mapjobs(shared,function(ds)cached(paste(if(C&&tag=="_ext"&&test=="self_only")"stress_proxy_verified" else "stress",k,tag,test,ds,sep="_"),function()cell(obj,ds,tag,test))),fill=TRUE)
   message(k," ",tag," ",test," complete")
  }
 }
}
obj <- getobj("charls_w1",TRUE)
for(tag in c("","_ext"))res[[paste("age45",tag)]] <- rbindlist(mapjobs(shared,function(ds)cached(paste("stress_all45",tag,ds,sep="_"),function()cell(obj,ds,tag,"age45"))))
early <- function(t,ds){
 a <- fread(file.path(W,paste0("early_w",t,".csv")));k <- paste0("hrs_w",t);x <- exposures(a,k,ds)
 use <- complete.cases(a[,.(time,death,hh,age,female,educ,race,married,smoke)])&!is.na(x$ref)&!is.na(x$harm)&!is.na(x$cum)
 d <- a[use];hh <- as.integer(factor(d$hh));X <- model.matrix(~age+female+factor(educ)+factor(race)+married+smoke,d)[,-1,drop=FALSE]
 xx <- list(ref=x$ref[use],harm=x$harm[use],excl=x$excl[use]);e <- data.frame(time=d$time,status=d$death)
 f <- lapply(xx,function(v){j <- which(!is.na(v));coxfit(cbind(v[j],X[j,,drop=FALSE]),e[j,],hh[j],max(hh),"Cox")})
 v <- rbindlist(effects(f,nrow(d),sum(e$status)));v[contrast=="exclusion",c("N","events"):=list(f$excl$n,f$excl$events)]
 reduceMI(v,"contrast")[,c("cohort","disease","test","window","model","level"):=list(k,ds,"early_wave","official","age sex education race marriage smoking; complete case","all")]
}
for(t in c(4,8))res[[paste0("early",t)]] <- rbindlist(mapjobs(shared,function(ds)early(t,ds)))
d <- fread(file.path(TAB,"step3_mortality_distortion.csv"))[disease%in%shared & engine%in%c("Cox","PE") & contrast%in%c("total","shapley01","shapley10","exclusion")]
ref <- d[,.(cohort,window,disease,model,contrast,M,N,events,estimate,se,lo,hi,ratio,ratio_lo,ratio_hi,p,beta_reference,relative_log_pct=beta_shift_pct,level="all",test="adjustment")]
out <- rbindlist(c(res,list(ref)),fill=TRUE);fwrite(out,file.path(TAB,"step4d_sensitivity_stress_matrix.csv"))
stopifnot(system2(Sys.getenv("ANALYSIS_PYTHON", unset="python3"),c("-B","src/step4_deliver.py"))==0)
