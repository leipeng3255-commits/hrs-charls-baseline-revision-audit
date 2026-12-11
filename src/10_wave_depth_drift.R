source("src/step4_common.R");prep("drift")
one <- function(obj,ds,tag){
 k <- obj$key;C <- k=="charls_w1";r <- risk(obj,ds,tag);i <- r$i;e <- r$e;d <- obj$d;ref <- r$x$ref;h <- r$x$harm
 ks <- if(C)1:3 else if(k=="hrs_w7")c(1,2,3,4,6,9) else c(1,2,3,4,6)
 versions <- setNames(lapply(ks,function(depth){
  if(C){if(ds=="dyslip_bugfixed")obj$fixed[[paste0("fixed1_k",depth)]] else d[[paste0(ds,"_x_harm_k",depth)]]}
  else {cnt <- d[[paste0(ds,"_trigger_count")]];lag <- d[[paste0(ds,"_dispute_trigger_lag_k")]]
   ifelse(!is.na(lag)&cnt==1&lag<=depth&ref==1&h==0,0,ref)}
 }),paste0("k",ks))
 if(!C)versions$all_f6 <- h
 i <- i[Reduce("&",lapply(versions,function(x)!is.na(x[i])))]
 vals <- list(ref=ref)
 for(v in names(versions)){
  xx <- expo(ref,versions[[v]],C);for(n in setdiff(names(xx),"ref"))vals[[paste(v,n,sep="_")]] <- xx[[n]]
 }
 rows <- lapply(1:20,function(m){
  fit <- fitted_versions(obj,vals,i,e,m,tag)
  rbindlist(lapply(names(versions),function(v){
   f <- list(ref=fit$ref,harm=fit[[paste0(v,"_harm")]])
   if(C){f$up <- fit[[paste0(v,"_up")]];f$down <- fit[[paste0(v,"_down")]]}
   rbindlist(effects(f,length(i),sum(e$status[i])))[,version:=v]
  }))
 })
 y <- reduceMI(rbindlist(rows),c("version","contrast"))
 y[,c("cohort","disease","window"):=list(k,ds,if(tag=="_ext")"extended" else "official")]
 y[,n_up:=vapply(version,function(v)sum(ref[i]==0&versions[[v]][i]==1),integer(1))]
 y[,n_down:=vapply(version,function(v)sum(ref[i]==1&versions[[v]][i]==0),integer(1))]
 y[,unresolved:=if(C)0L else sum(ref[i]==1 & h[i]==0 & d[[paste0(ds,"_trigger_count")]][i]!=1)]
 y
}
results <- list()
for(k in names(samples)){
 obj <- getobj(k);C <- k=="charls_w1"
 if(C)obj$fixed <- fread(file.path(W,"dyslip_versions.csv"))[fread(file.path(work,"charls_w1_2011.csv"),select="analysis50")$analysis50]
 for(tag in if(C)c("","_ext") else ""){
  results[[paste(k,tag)]] <- rbindlist(mapjobs(c(shared,if(C)"dyslip_bugfixed"),function(ds)cached(paste("drift",k,tag,ds,sep="_"),function()one(obj,ds,tag))))
 }
 message("10 completed ",k)
}
out <- rbindlist(results);fwrite(out,file.path(TAB,"step4b_wave_depth_drift.csv"))
dumpj(list(seed=20261211,memry="Excluded from the shared eight-disease matrix.",hrs_rule="Unique trigger only through k; all_f6 retains every terminal revision. Conditional on valid fixed paired exposure and follow-up.",versions=out[contrast=="total",.(cohort,disease,window,version,N,n_up,n_down,unresolved,estimate,ratio)],charls="Official replay at each release, dyslip corrected branches also replayed at each release."),"step4b_drift.json")
