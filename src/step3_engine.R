.libPaths(c(normalizePath("data_cache/step3_Rlib"),.libPaths()))
suppressPackageStartupMessages({library(survival);library(data.table);library(jsonlite)})
setDTthreads(1);set.seed(20261211)
work <- "data_cache/step3_work"
samples <- c(hrs_w10="hrs_w10_2010",hrs_w7="hrs_w7_2004",charls_w1="charls_w1_2011")
shared <- c("hibp","diab","heart","strok","lung","arthr","cancr","psych")
config <- fromJSON("01_audit/covariate_missingness.json",simplifyVector=FALSE)
compile_pe <- function(){
  if(!exists("piece_eval",envir=.GlobalEnv))Rcpp::sourceCpp("src/step3_pe.cpp",cacheDir=file.path(work,"cpp"),rebuild=FALSE,env=.GlobalEnv,verbose=FALSE)
}
cohort <- function(key){
  label <- samples[[key]];a <- as.data.frame(fread(file.path(work,paste0(label,".csv")),na.strings=c("","NA")))
  mi <- readRDS(file.path("data_cache",paste0("mice_",key,".rds")))
  stopifnot(identical(as.integer(a$rowkey),mi$rowkey),!anyDuplicated(a$rowkey))
  sel <- a$analysis50;d <- a[sel,,drop=FALSE];d$hh <- as.integer(factor(d$hh))
  vars <- config[[label]]
  # Dummy columns retain the same reference and scale in all imputations.
  design <- function(covs,nm){
    if("hukou"%in%names(covs))covs$hukou <- as.integer(as.character(covs$hukou)=="1")
    mm <- model.matrix(reformulate(unlist(vars[[nm]],use.names=FALSE)),covs[sel,,drop=FALSE])[,-1,drop=FALSE]
    for(j in seq_len(ncol(mm)))if(diff(range(mm[,j]))>4)mm[,j] <- as.numeric(scale(mm[,j]))
    unname(mm)
  }
  list(d=d,key=key,G=max(d$hh),A=lapply(mi$covariates,design,nm="model_A"),B=lapply(mi$covariates,design,nm="model_B"))
}
load_endpoint <- function(d,key,outcome,tag){
  col <- function(n)d[[paste0(n,tag)]]
  if(outcome=="mort"){
    code <- col("death");L <- col("L");R <- col("R_strict");mid <- if(key=="charls_w1")ifelse(is.finite(R),(L+R)/2,L) else col("followup_mid");exact <- col("followup_exact")
  }else{
    code <- col(paste0("event_",outcome));L <- col(paste0("L_",outcome));R <- col(paste0("R_",outcome))
    death <- !is.na(code)&code==2;R[death] <- col("R_strict")[death]
    mid <- ifelse(is.finite(R),(L+R)/2,L);exact <- mid
  }
  data.frame(code=code,L=L,R=R,mid=mid,exact=exact)
}
exposures <- function(d,k,dis){
  china <- k=="charls_w1";base <- if(dis=="dyslip_bugfixed")"dyslip" else dis
  v <- function(s)d[[paste0(base,"_x_",s)]]
  ref <- v(if(china)"raw" else "pre");h <- v(if(dis=="dyslip_bugfixed")"harm_bugfixed" else "harm")
  up <- ifelse(ref==0 & h==1,1,ref);down <- ifelse(ref==1 & h==0,0,ref)
  ans <- if(china)list(ref=ref,harm=h,only01=up,only10=down) else list(ref=ref,harm=h,cum=v("prosp_cum"))
  ans$excl <- ifelse(ref==h,ref,NA)
  if(dis=="dyslip_bugfixed")ans$official <- v("harm")
  ans
}
wsum <- function(x,i,n) {
  out <- numeric(n); if(!length(i))return(out)
  s <- rowsum(x,i,reorder=FALSE);out[as.integer(rownames(s))] <- s[,1];out
}
pe_parts <- function(L,R,event,cuts){
  duration <- function(t)t(vapply(cuts,function(cut)pmax(0,t-cut),numeric(length(t))))
  left <- duration(L);right <- duration(ifelse(is.finite(R),R,L))
  K <- length(cuts)
  if(K>1){left[-K,] <- left[-K,,drop=FALSE]-left[-1,,drop=FALSE];right[-K,] <- right[-K,,drop=FALSE]-right[-1,,drop=FALSE]}
  kind <- ifelse(event==0,0L,ifelse(L==R,1L,2L))
  list(left=left,gap=right-left,kind=as.integer(kind),bin=as.integer(findInterval(L,cuts,left.open=TRUE,all.inside=FALSE)-1L) |> pmax(0L))
}
pefit <- function(X,e,hh,G,cuts,ifunc=TRUE){
  p <- ncol(X);a <- pe_parts(e$L,e$R,e$status,cuts);k <- length(cuts);n <- nrow(X)
  par <- c(rep(0,p),rep(log(sum(e$status)/max(1,sum(ifelse(is.finite(e$R),(e$R+e$L)/2,e$L)))),k))
  xt <- t(X);f <- rep(1.,n)
  ev <- function(th,information=TRUE,scores=FALSE)piece_eval(th,xt,a$left,a$gap,a$kind,a$bin,f,information,scores)
  done <- FALSE
  for(iter in 1:80){
    z <- ev(par);delta <- tryCatch(solve(z$I,z$g),error=function(err)qr.solve(z$I+diag(1e-8,length(par)),z$g))
    if(max(abs(z$g))<1e-6 || (max(abs(delta))<1e-7 && max(abs(z$g))<.001)){done <- TRUE;break}
    if(sum(delta*z$g)<=0)break
    fac <- 1;repeat{
      nextpar <- par+fac*delta; nextll <- ev(nextpar,FALSE)$ll
      if(is.finite(nextll)&&nextll>=z$ll-1e-9)break
      fac <- fac/2;if(fac<1e-10)break
    };if(fac<1e-5)break;par <- nextpar
  }
  psi <- numeric(G); seg <- p+seq_len(k)
  if(!done || min(par[seg]) < -12){
    # Natural-scale baseline rates permit a zero-hazard boundary and avoid
    # indefinite Newton directions in very sparsely supported terminal bins.
    raw <- c(par[1:p],exp(pmin(pmax(par[seg],-10),0)+6))
    cachepar <- NULL; cacheval <- NULL
    calc <- function(v){
      if(identical(v,cachepar))return(cacheval)
      r <- pmax(v[seg],1e-12);th <- c(v[1:p],log(r)-6);v0 <- ev(th)
      if(!is.finite(v0$ll))return(list(ll=-1e80,g=rep(0,length(v)),I=diag(length(v))))
      jac <- c(rep(1,p),1/r)
      info <- v0$I*tcrossprod(jac);diag(info)[seg] <- diag(info)[seg]+v0$g[seg]/r^2
      cachepar <<- v;cacheval <<- list(ll=v0$ll,g=v0$g*jac,I=info);cacheval
    }
    lower <- c(rep(-Inf,p),rep(1e-12,k))
    opt <- nlminb(raw,function(v)-calc(v)$ll,function(v)-calc(v)$g,
                  hessian=function(v)calc(v)$I,lower=lower,
                  control=list(iter.max=160,eval.max=500,rel.tol=1e-13,x.tol=1e-10))
    r <- opt$par[seg];par <- c(opt$par[1:p],log(r)-6);v0 <- calc(opt$par)
    boundary <- r<1e-8 & v0$g[seg]<=.001;free <- c(rep(TRUE,p),!boundary)
    if(max(abs(v0$g[free]))>.05)stop("PE constrained fit score ",max(abs(v0$g[free])),"; ",opt$message)
    if(ifunc){
      z <- ev(par,TRUE,TRUE);U <- z$U*c(rep(1,p),1/r)
      psi <- wsum(as.vector(solve(v0$I[free,free,drop=FALSE])[1,,drop=FALSE]%*%U[free,,drop=FALSE]),hh,G)
    }
  }else if(ifunc){z <- ev(par,TRUE,TRUE);inv <- solve(z$I);psi <- wsum(as.vector(inv[1,,drop=FALSE]%*%z$U),hh,G)}
  list(b=par[1],psi=psi,conditional=psi,ph=NA_real_,n=n,events=sum(e$status))
}
# Infinitesimal jackknife contribution of the estimated censoring KM to
# Breslow Fine-Gray coefficients, on the exposure coordinate of I^-1.
km_adjust <- function(g,e,X,fit) {
  n <- nrow(e);j <- g$who; times <- sort(unique(e$time)); ntime <- length(times);idx <- match(e$time,times)
  cens <- e$code==0;nc <- tabulate(idx[cens],ntime);nn <- tabulate(idx,ntime)
  Y <- rev(cumsum(rev(nn)))-(nn-nc)
  keep <- nc>0 & Y>nc
  surv <- cumprod(ifelse(nc>0,1-nc/pmax(Y,1),1))
  rate <- exp(as.vector(X%*%coef(fit))-sum(fit$means*coef(fit)))
  z <- as.vector(X%*%fit$naive.var[,1])
  stopidx <- match(g$fgstop,times);startidx <- findInterval(g$fgstart,times)
  risk <- rate[j]*g$fgwt
  active <- function(v)cumsum(wsum(v,startidx+1L,ntime+1L)-wsum(v,stopidx+1L,ntime+1L))[seq_len(ntime)]
  total <- active(risk);avg <- active(risk*z[j])/pmax(total,1e-200)
  inc <- tabulate(idx[e$code==1],ntime)/pmax(total,1e-200)
  accum <- function(v)c(0,cumsum(v))[1L+stopidx]-c(0,cumsum(v))[1L+startidx]
  deriv <- -risk*(z[j]*accum(inc)-accum(inc*avg))
  ext <- which(e$code[j]==2 & startidx>=idx[j] & g$fgwt<1-1e-13)
  conditional <- wsum(deriv+g$fgstatus*(z[j]-avg[stopidx]),j,n)
  if(!length(ext))return(list(conditional=conditional,adjust=numeric(n)))
  hi <- startidx[ext];lo <- idx[j[ext]]-1L
  S <- c(1,surv);ratio <- S[hi+1L]/S[lo+1L];wrong <- abs(ratio-g$fgwt[ext])>1e-8
  if(any(wrong)){lo[wrong] <- lo[wrong]+1L;ratio <- S[hi+1L]/S[lo+1L]}
  if(any(!is.finite(ratio))||max(abs(ratio-g$fgwt[ext]))>1e-6)stop("KM weight reconciliation")
  cj <- cumsum(wsum(deriv[ext],lo+1L,ntime+1L)-wsum(deriv[ext],hi+1L,ntime+1L))[seq_len(ntime)]
  a <- b <- numeric(ntime);a[keep] <- cj[keep]*nc[keep]/(Y[keep]*(Y[keep]-nc[keep]));b[keep] <- cj[keep]/(Y[keep]-nc[keep])
  list(conditional=conditional,adjust=c(0,cumsum(a))[1L+idx-as.integer(!cens)]-as.numeric(cens)*b[idx])
}
fgexpand <- function(e){
  e$who <- seq_len(nrow(e));e$state <- factor(e$code,0:2,c("censor","incident","death"))
  survival::finegray(Surv(time,state)~who,data=e,etype="incident")
}
coxfit <- function(X,e,hh,G,engine,ifunc=TRUE,ph=FALSE,g=NULL,initial=NULL){
  n <- nrow(X); fg <- engine=="FG"
  if(fg){if(is.null(g))g <- fgexpand(e);j <- g$who;mat <- X[j,,drop=FALSE];y <- Surv(g$fgstart,g$fgstop,g$fgstatus);ww <- g$fgwt;grp <- hh[j]}
  else {mat <- X;y <- Surv(e$time,e$status);ww <- rep(1.,n);grp <- hh}
  if(length(initial)!=ncol(X))initial <- numeric(ncol(X))
  fit <- if(ifunc)coxph(y~mat,weights=ww,cluster=grp,ties="breslow",singular.ok=FALSE,x=TRUE,init=initial,nocenter=NULL,na.action=na.pass) else coxph(y~mat,weights=ww,robust=FALSE,ties="breslow",singular.ok=FALSE,init=initial,nocenter=NULL,na.action=na.pass)
  stopifnot(is.finite(coef(fit)[1]))
  psi <- cond <- numeric(G);pval <- NA_real_;global <- NA_real_
  if(ifunc){
    if(fg){
      projected <- km_adjust(g,e,X,fit);cond <- wsum(projected$conditional,hh,G);psi <- cond+wsum(projected$adjust,hh,G)
    }else{
    if(length(coef(fit))==1L){dfb <- residuals(fit,type="dfbeta",weighted=TRUE)}
    else dfb <- residuals(fit,type="dfbeta",weighted=TRUE)[,1L]
    cond <- wsum(as.numeric(dfb),grp,G);psi <- cond
    }
    if(ph){z <- cox.zph(fit,terms=FALSE)$table;pval <- z[1,"p"];global <- z[nrow(z),"p"]}
  }
  list(b=unname(coef(fit)[1]),coefficients=unname(coef(fit)),psi=psi,conditional=cond,ph=pval,global=global,n=n,events=sum(e$status))
}
fit_one <- function(cobj,ds,outcome,tag,engine,model,m,boot=NULL,ifunc=TRUE,limited=FALSE,starts=NULL){
  d <- cobj$d;k <- cobj$key;C <- k=="charls_w1";x <- exposures(d,k,ds)
  e <- load_endpoint(d,k,outcome,tag);secondary <- outcome!="mort";G <- cobj$G
  e$status <- as.integer(e$code==if(engine%in%c("CSdeath_PE","CSdeath_Cox"))2 else 1)
  e$time <- if(!secondary&&engine=="Cox")e$exact else e$mid
  if(secondary && grepl("PE$",engine)){
    e$L <- ifelse(e$status==0 & e$code!=0,e$mid,e$L)
    e$R[e$status==0 & !is.na(e$status)] <- Inf
  }
  use <- !is.na(e$code)&is.finite(e$L)&!is.na(x$ref)&!is.na(x$harm)
  if(!is.null(x$cum))use <- use & !is.na(x$cum)
  if(!grepl("PE$",engine))use <- use & is.finite(e$time)
  i <- which(use)
  if(!is.null(boot))i <- boot[use[boot]]
  cm <- if(model=="U")matrix(numeric(0),nrow(d),0) else cobj[[model]][[m]]
  run <- function(v,sub,gg,nm){
    jj <- i[sub];X <- cbind(exposure=v[jj],cm[jj,,drop=FALSE]);ee <- e[jj,,drop=FALSE]
    # Remove structurally constant nuisance columns within an eligible risk set.
    keep <- vapply(seq_len(ncol(X)),function(l)diff(range(X[,l]))>0,logical(1));stopifnot(keep[1]);X <- X[,keep,drop=FALSE]
    if(grepl("PE$",engine))pefit(X,ee,d$hh[jj],G,if(tag=="_ext")seq(0,120,24) else seq(0,72,24),ifunc)
    else {
      result <- coxfit(X,ee,d$hh[jj],G,engine,ifunc,engine=="Cox"&&outcome=="mort"&&ifunc,gg,if(!is.null(starts))starts[[nm]] else NULL)
      if(!is.null(starts))starts[[nm]] <- result$coefficients
      result
    }
  }
  terms <- if(limited)c("ref","harm") else names(x)
  g <- if(engine=="FG")fgexpand(e[i,,drop=FALSE]) else NULL
  result <- list()
  for(nm in terms){
    good <- !is.na(x[[nm]][i])
    identical_nm <- names(result)[vapply(names(result),function(j)identical(x[[j]][i],x[[nm]][i]),logical(1))]
    result[[nm]] <- if(length(identical_nm))result[[identical_nm[1]]] else run(x[[nm]],good,if(all(good))g else NULL,nm)
  }
  result
}
contrast <- function(f) {
  w <- list(total=c(harm=1,ref=-1))
  if("cum"%in%names(f))w$cumulative <- c(cum=1,ref=-1)
  if("excl"%in%names(f))w$exclusion <- c(excl=1,ref=-1)
  if("only01"%in%names(f)){
    w$shapley01 <- c(only01=.5,ref=-.5,harm=.5,only10=-.5)
    w$shapley10 <- c(only10=.5,ref=-.5,harm=.5,only01=-.5)
  }
  if("official"%in%names(f))w$official_minus_fixed <- c(official=1,harm=-1)
  for(nm in names(f))w[[paste0("beta_",nm)]] <- setNames(1,nm)
  ans <- lapply(names(w),function(nm){
    weights <- w[[nm]];fits <- f[names(weights)];b <- sum(weights*vapply(fits,"[[",numeric(1),"b"))
    influence <- function(key)Reduce("+",Map(function(p,a)p[[key]]*a,fits,weights))
    target <- fits[[1]]; base <- if(nm=="official_minus_fixed")f$harm else f$ref
    data.frame(contrast=nm,b=b,W=sum(influence("psi")^2),W_cond=sum(influence("conditional")^2),bref=base$b,N=target$n,events=target$events,Nref=base$n,events_ref=base$events,PH=if(startsWith(nm,"beta_"))target$ph else NA_real_,PHglobal=if(startsWith(nm,"beta_")&&length(target$global))target$global else NA_real_)
  });out <- rbindlist(ans)
  if("shapley01"%in%out$contrast)stopifnot(abs(out[contrast=="total",b]-out[contrast%in%c("shapley01","shapley10"),sum(b)])<1e-10)
  out
}
pool <- function(dt){
  dt[,{
    M <- .N;Q <- mean(b);between <- var(b);within <- mean(W);v <- within+(1+1/M)*between
    df <- if(between>0)(M-1)*(1+within/((1+1/M)*between))^2 else Inf
    se <- sqrt(v);q <- qt(.975,df)
    list(M=M,N=N[1],events=events[1],Nref=Nref[1],events_ref=events_ref[1],beta_reference=mean(bref),estimate=Q,se=se,within=within,between=between,df=df,lo=Q-q*se,hi=Q+q*se,ratio=exp(Q),ratio_lo=exp(Q-q*se),ratio_hi=exp(Q+q*se),p=if(se>0)2*pt(-abs(Q/se),df) else if(Q==0)1 else 0,relative_pct=100*expm1(Q),beta_shift_pct=if(abs(mean(bref))>1e-12)100*Q/mean(bref) else NA_real_,PH_min=if(all(is.na(PH)))NA_real_ else min(PH),PH_median=if(all(is.na(PH)))NA_real_ else median(PH))
  },by=contrast]
}
atomic <- function(x,path){tmp <- paste0(path,".",Sys.getpid(),".tmp");saveRDS(x,tmp,compress=FALSE);stopifnot(file.rename(tmp,path))}
run_cell <- function(obj,dis,outcome,tag,engine,model,directory){
  file <- file.path(directory,paste(obj$key,dis,outcome,if(tag=="")"official" else "ext",engine,model,"rds",sep="."));if(file.exists(file))return(file)
  ims <- if(model=="U")1L else 1:20
  starts <- new.env(parent=emptyenv())
  rows <- lapply(ims,function(m)transform(contrast(fit_one(obj,dis,outcome,tag,engine,model,m,starts=starts)),imputation=m))
  if(model=="U")rows <- lapply(1:20,function(m)transform(rows[[1]],imputation=m))
  dt <- rbindlist(rows);p <- pool(dt);p[,c("cohort","disease","outcome","window","engine","model"):=list(obj$key,dis,outcome,if(tag=="_ext")"extended" else "official",engine,model)]
  atomic(list(pooled=p,imputations=dt),file);file
}
run_jobs <- function(obj,jobs,directory,cores){
  dir.create(directory,showWarnings=FALSE,recursive=TRUE)
  ans <- parallel::mclapply(seq_len(nrow(jobs)),function(i){
    r <- jobs[i,];tryCatch(run_cell(obj,r$dis,r$outcome,r$tag,r$engine,r$model,directory),error=function(e)stop(paste(unlist(r),collapse="/"),": ",conditionMessage(e)))
  },mc.cores=cores,mc.preschedule=FALSE)
  errors <- vapply(ans,function(z)is.null(z)||inherits(z,"try-error"),logical(1))
  if(any(errors))stop(paste(head(unlist(ans[errors]),3),collapse="\n"))
}
validation <- function(obj,dis,outcome,tag,engine,directory,seed){
  dir.create(directory,showWarnings=FALSE,recursive=TRUE)
  name <- paste(obj$key,dis,outcome,if(tag=="")"official" else "ext",engine,sep=".")
  batches <- file.path(directory,paste0(name,".",sprintf("%02d",1:20),".rds"))
  finish <- file.path(directory,paste0(name,".json"));if(file.exists(finish))return(fromJSON(finish))
  households <- unname(split(seq_len(nrow(obj$d)),obj$d$hh))
  original <- contrast(fit_one(obj,dis,outcome,tag,engine,"A",1L,limited=TRUE))[contrast=="total"]
  ret <- parallel::mclapply(seq_along(batches),function(batch){
    p <- batches[batch];if(file.exists(p))return(readRDS(p))
    reps <- seq(25L*(batch-1L)+1L,25L*batch)
    a <- vapply(reps,function(j){
      set.seed(seed+j)
      ii <- unlist(households[sample.int(length(households),replace=TRUE)],use.names=FALSE)
      v <- fit_one(obj,dis,outcome,tag,engine,"A",1,ii,FALSE,TRUE)
      v$harm$b-v$ref$b
    },numeric(1));atomic(a,p);a
  },mc.cores=4,mc.preschedule=FALSE)
  stopifnot(all(lengths(ret)==25),!any(vapply(ret,inherits,logical(1),"try-error")))
  draws <- unlist(ret);stopifnot(length(draws)==500,all(is.finite(draws)))
  se <- sd(draws);result <- list(cohort=obj$key,disease=dis,outcome=outcome,window=if(tag=="")"official" else "extended",engine=engine,model="A",imputation=1,B=length(draws),households=obj$G,N=original$N,seed=seed,delta=original$b,bootstrap_se=se,analytic_se=sqrt(original$W),conditional_se=sqrt(original$W_cond),ratio=se/sqrt(original$W),conditional_ratio=se/sqrt(original$W_cond),bootstrap_draws=draws)
  write_json(result,finish,auto_unbox=TRUE,digits=NA);message(name," bootstrap/analytic ",round(result$ratio,4));result
}
collect <- function(directory,kind){
  files <- list.files(directory,pattern="\\.rds$",full.names=TRUE)
  out <- rbindlist(lapply(files,function(p)readRDS(p)$pooled))
  setcolorder(out,c("cohort","window","outcome","disease","engine","model","contrast"))
  setorderv(out,c("cohort","window","outcome","disease","engine","model","contrast"))
  stopifnot(!anyDuplicated(out[,1:7]))
  fwrite(out,paste0("02_outputs/tables/step3_",kind,"_distortion.csv"))
  out
}
