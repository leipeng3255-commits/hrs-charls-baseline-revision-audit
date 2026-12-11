source("src/step3_engine.R");compile_pe()
stopifnot(file.exists("02_outputs/tables/step3_mortality_distortion.csv"))
directory <- file.path(work,"secondary");checks <- list()
for(k in names(samples)){
  obj <- cohort(k);C <- k=="charls_w1";jobs <- list()
  for(o in c("fi_v2","adl","iadl","dep","dep_sens")){
    diseases <- c(shared,if(k=="hrs_w7")"memry" else if(C&&o=="fi_v2")c("memry","dyslip","dyslip_bugfixed","liver","kidney","digest","asthma"))
    jobs[[o]] <- expand.grid(dis=diseases,outcome=o,tag=if(C&&o!="fi_v2")c("","_ext") else "",engine=c("FG",if(C)c("CSevent_PE","CSdeath_PE") else c("CSevent_Cox","CSdeath_Cox")),model=c("U","A","B"),stringsAsFactors=FALSE)
  }
  run_jobs(obj,do.call(rbind,jobs),directory,5)
  if(k!="hrs_w7")checks[[k]] <- validation(obj,"arthr","fi_v2","","FG",file.path(work,"bootstrap"),20461211L+1000L*C)
  message(k," secondary results complete");rm(obj);gc()
}
out <- collect(directory,"secondary")
out[,variance_method:=ifelse(engine=="FG","household IF including censoring KM","household IF")]
for(z in checks){
  if(abs(z$ratio-1)>.1){
    mask <- with(out,cohort==z$cohort & outcome==z$outcome & disease==z$disease & model==z$model & engine=="FG" & contrast=="total" & window=="official")
    stopifnot(sum(mask)==1);dt <- out[mask];r <- z$ratio
    # Validate on M1 and transport its measured bootstrap/IF within-imputation
    # SE ratio to this same validated contrast; leave MI between-variance intact.
    W <- dt$within*r^2;B <- dt$between;v <- W+1.05*B
    df <- if(B>0)19*(1+W/(1.05*B))^2 else Inf
    se <- sqrt(v);lo <- dt$estimate-qt(.975,df)*se;hi <- dt$estimate+qt(.975,df)*se
    out[mask,`:=`(within=W,se=se,df=df,lo=lo,hi=hi,ratio_lo=exp(lo),ratio_hi=exp(hi),p=2*pt(-abs(dt$estimate/se),df),variance_method="paired household bootstrap-calibrated within-MI variance")]
  }
}
fwrite(out,"02_outputs/tables/step3_secondary_outcomes_distortion.csv")
p <- "01_audit/se_validation_bootstrap.json";old <- fromJSON(p,simplifyVector=FALSE);old$finegray <- checks
write_json(old,p,digits=NA,auto_unbox=TRUE)
# Serialize every individual-imputation estimate, paired variance and PH test.
for(type in c("mortality","secondary")){
  items <- list.files(file.path(work,type),pattern="\\.rds$",full.names=TRUE)
  dt <- rbindlist(lapply(items,function(p){
    obj <- readRDS(p);meta <- obj$pooled[1,.(cohort,window,outcome,disease,engine,model)]
    cbind(meta[rep(1,nrow(obj$imputations))],obj$imputations)
  }))
  fwrite(dt,file.path("01_audit",paste0("step3_",type,"_by_imputation.csv.gz")),compress="gzip")
}
status <- system2(Sys.getenv("ANALYSIS_PYTHON", unset="python3"),c("-B","src/step3_deliver.py"))
stopifnot(status==0L)
