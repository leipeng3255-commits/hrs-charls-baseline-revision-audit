.libPaths(c(normalizePath("data_cache/step3_Rlib"),.libPaths()))
suppressPackageStartupMessages({library(mice);library(survival);library(data.table);library(jsonlite)})
stopifnot(getRversion()=="4.6.1",file.exists("src/05_patch_fi_and_covs.py"))
setDTthreads(1)
root <- normalizePath("."); work <- file.path(root,"data_cache/step3_work")
seed <- 20261211L
samples <- c(hrs_w10="hrs_w10_2010",hrs_w7="hrs_w7_2004",charls_w1="charls_w1_2011")
configs <- fromJSON("01_audit/covariate_missingness.json",simplifyVector=FALSE)
nelson <- function(time,death) {
  ord <- sort(unique(time))
  events <- tabulate(match(time[death==1],ord),length(ord))
  risk <- rev(cumsum(rev(tabulate(match(time,ord),length(ord)))))
  cumsum(events/risk)[match(time,ord)]
}
psrf <- function(v) {
  if(any(!is.finite(v)))stop("Invalid MICE trajectory")
  within <- mean(apply(v,2,var));between <- var(colMeans(v))
  if(within==0)return(if(between==0)1 else Inf)
  sqrt((nrow(v)-1)/nrow(v)+between/within)
}
diag_chains <- function(chains,targets) {
  sapply(targets,function(k) {
    tr <- do.call(cbind,lapply(chains,function(z) as.numeric(z$chainMean[k,,1])))
    psrf(tr[seq(floor(nrow(tr)/2)+1,nrow(tr)),,drop=FALSE])
  })
}
run <- function(key) {
  label <- samples[[key]]; ch <- key=="charls_w1"
  d <- as.data.frame(fread(file.path(work,paste0(label,".csv")),na.strings=c("","NA")))
  stopifnot(!anyDuplicated(d$rowkey))
  cov <- unlist(configs[[label]]$model_B,use.names=FALSE)
  x <- d[,cov]; catcols <- intersect(c("female","education","married","race","rural_community","hukou","smoke_ever","drink_ever","proxy_baseline"),cov)
  x[catcols] <- lapply(x[catcols],factor)
  x$event <- if(ch)d$death_ext else d$death
  x$hazard <- nelson(if(ch)d$followup_mid_ext else d$followup_mid,x$event)
  if(ch){x$event_off <- d$death;x$hazard_off <- nelson(d$followup_mid,d$death)}
  x$burden <- d$burden_observed;x$core_known <- d$core_known
  stopifnot(all(complete.cases(x[,setdiff(names(x),cov)])))
  method <- setNames(rep("",ncol(x)),names(x))
  targets <- cov[colSums(is.na(x[cov]))>0]
  for(k in targets)method[k] <- if(!is.factor(x[[k]]))"pmm" else if(nlevels(x[[k]])==2)"logreg" else "polyreg"
  pred <- matrix(0,ncol(x),ncol(x),dimnames=list(names(x),names(x)));pred[targets,] <- 1;diag(pred) <- 0
  directory <- file.path(work,paste0("mi_",key));dir.create(directory,showWarnings=FALSE)
  chain <- function(i,it,prev=NULL) {
    path <- file.path(directory,sprintf("chain%02d_it%02d.rds",i,it))
    if(file.exists(path))return(readRDS(path))
    z <- if(is.null(prev)) mice(x,m=1,maxit=it,method=method,predictorMatrix=pred,seed=seed+100L*match(key,names(samples))+i,printFlag=FALSE,remove.collinear=FALSE,remove.constant=TRUE) else mice.mids(prev,maxit=it-prev$iteration,printFlag=FALSE)
    stopifnot(all(complete.cases(complete(z))))
    tmp <- paste0(path,".tmp");saveRDS(z,tmp,compress=FALSE);stopifnot(file.rename(tmp,path));z
  }
  dispatch <- function(fun) {
    out <- parallel::mclapply(1:20,fun,mc.cores=4,mc.set.seed=FALSE)
    stopifnot(all(vapply(out,inherits,logical(1),"mids")));out
  }
  z <- dispatch(function(i)chain(i,20)); rh <- diag_chains(z,targets);history <- list(it20=as.list(rh))
  for(it in c(35,50,80,120)){
    if(all(rh<1.05))break
    z <- dispatch(function(i)chain(i,it,z[[i]]));rh <- diag_chains(z,targets);history[[paste0("it",it)]] <- as.list(rh)
  }
  summary_values <- function(v)if(is.factor(v))as.list(prop.table(table(v))) else mean(v,na.rm=TRUE)
  complete_cov <- lapply(z,function(f)complete(f)[cov])
  compare <- lapply(setNames(cov,cov),function(k) {
    pooled <- do.call(c,lapply(complete_cov,"[[",k))
    list(method=method[[k]],n_missing=sum(is.na(x[[k]])),rate=mean(is.na(x[[k]])),observed=summary_values(x[[k]]),completed=summary_values(pooled))
  })
  method_all <- setNames(rep("",ncol(d)),names(d));method_all[names(method)] <- method
  diagnostic <- list(N=nrow(x),N50=sum(d$analysis50),M=20,iterations=z[[1]]$iteration,Rhat=as.list(rh),history=history,pass=all(rh<1.05),variables=compare,methods=as.list(method_all),predictorMatrix=pred,seed=seed,estimator="Classical between/within-chain PSRF on last half of 20 independent chain-mean trajectories",events_logged=sapply(z,function(f)NROW(f$loggedEvents)))
  write_json(diagnostic,file.path(directory,"diagnostics.json"),digits=NA,pretty=TRUE,auto_unbox=TRUE)
  stopifnot(diagnostic$pass)
  path <- file.path("data_cache",paste0("mice_",key,".rds"))
  saveRDS(list(rowkey=d$rowkey,analysis50=d$analysis50,covariates=complete_cov,diagnostics=diagnostic),path)
  message(key,": ",nrow(x)," rows, max Rhat=",max(rh));diagnostic
}
result <- lapply(setNames(names(samples),names(samples)),run)
write_json(result,"01_audit/mice_convergence_diagnostics.json",digits=NA,auto_unbox=TRUE,pretty=TRUE)
