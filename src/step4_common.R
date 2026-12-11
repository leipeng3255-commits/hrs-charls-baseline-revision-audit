# Load frozen Gate 3 statistical functions. Configuration is taken from the published metrics.
for(expr in parse("src/step3_engine.R")){
  if(is.call(expr)&&identical(expr[[1]],as.name("<-"))&&identical(expr[[2]],as.name("config")))next
  eval(expr,.GlobalEnv)
}
W <- "data_cache/step4_work"; TAB <- "02_outputs/tables"; AUD <- "01_audit"
config <- fromJSON(file.path(W,"config.json"),simplifyVector=FALSE)
set.seed(20261211);compile_pe()
prep <- function(mode){stopifnot(system2(Sys.getenv("ANALYSIS_PYTHON", unset="python3"),c("-B","src/step4_prepare.py",mode))==0)}
getobj <- function(k,all45=FALSE){
 label <- samples[[k]]
 mi <- readRDS(sprintf("data_cache/mice_%s.rds",k))
 a <- fread(file.path(work,paste0(label,".csv")))
 aux <- fread(file.path(W,paste0(label,"_aux.csv")))
 stopifnot(identical(a$rowkey,aux$rowkey),identical(mi$rowkey,a$rowkey),!anyDuplicated(a$rowkey))
 if(!all45){obj <- cohort(k);sel <- a$analysis50}
 else {
  sel <- a$analysis45;vars <- unlist(config[[label]]$model_A)
  mm <- lapply(mi$covariates,function(v){
   v$hukou <- as.integer(as.character(v$hukou)=="1")
   model.matrix(reformulate(vars),v[sel,,drop=FALSE])[,-1,drop=FALSE]
  })
  d <- as.data.frame(a[sel]);d$hh <- as.integer(factor(d$hh));obj <- list(key=k,d=d,G=max(d$hh),A=mm)
 }
 obj$d <- cbind(obj$d,as.data.frame(aux[sel,setdiff(names(aux),"rowkey"),with=FALSE]));obj
}
mapjobs <- function(items,fun){
 out <- parallel::mclapply(items,fun,mc.cores=min(4,length(items)),mc.preschedule=FALSE)
 if(any(vapply(out,function(z)is.null(z)||inherits(z,"try-error"),logical(1))))stop(paste(unlist(out[vapply(out,inherits,logical(1),"try-error")]),collapse="\n"))
 out
}
cached <- function(name,fun){p <- file.path(W,paste0(name,".rds"));if(file.exists(p))return(readRDS(p))
 z <- fun();atomic(z,p);z}
dumpj <- function(z,name)write_json(z,file.path(AUD,name),auto_unbox=TRUE,na="null",digits=NA,pretty=TRUE)
reduceMI <- function(d,by){
 d[,{
  q <- mean(b);w <- mean(V);B <- if(.N>1)var(b) else 0
  se <- sqrt(w+(1+1/.N)*B);df <- if(B>0)(.N-1)*(1+w/((1+1/.N)*B))^2 else Inf
  h <- qt(.975,df)*se
  list(M=.N,N=round(mean(N)),events=mean(events),estimate=q,se=se,lo=q-h,hi=q+h,ratio=exp(q),ratio_lo=exp(q-h),ratio_hi=exp(q+h),p=if(se>0)2*pt(-abs(q/se),df) else as.numeric(q==0),beta_reference=mean(bref),relative_log_pct=if(isTRUE(abs(mean(bref))>1e-10))100*q/mean(bref) else NA_real_)
 },by=by]
}
# Piecewise baseline, with exposure coefficient allowed to vary by period.
# Interval probabilities integrate all crossed periods. Scores remain at subject level.
tvpe <- function(x,Z,e,hh,G,cuts,period,wt=rep(1,length(x))){
 a <- pe_parts(e$L,e$R,e$status,cuts);l <- t(a$left);gap <- t(a$gap)
 K <- length(cuts);S <- max(period);p <- ncol(Z);n <- length(x)
 exact <- matrix(0,n,K);ii <- which(a$kind==1);exact[cbind(ii,a$bin[ii]+1)] <- 1
 interval <- a$kind==2;agg <- function(mat)do.call(cbind,lapply(seq_len(S),function(s)rowSums(mat[,period==s,drop=FALSE])))
 last <- NULL;val <- NULL
 calc <- function(th,personal=FALSE){
  if(!personal&&identical(th,last))return(val)
  ez <- as.vector(Z%*%th[S+seq_len(p)])
  et <- outer(x,th[period])+ez+matrix(th[S+p+seq_len(K)],n,K,byrow=TRUE)
  rate <- exp(pmin(et,600));dl <- rate*l;dg <- rate*gap
  delta <- rowSums(dg);total <- rowSums(dl)
  q <- numeric(n); use <- interval&delta<600
  q[use] <- 1/expm1(pmax(delta[use],1e-300))
  score <- exact-dl+dg*q;U <- cbind(x*agg(score),rowSums(score)*Z,score)*wt
  if(personal)return(U)
  ll <- sum(wt*(rowSums(exact*et)-total))+sum(wt[interval]*log(pmax(-expm1(-delta[interval]),1e-300)))
  last <<- th;val <<- list(ll=-ll,g=-colSums(U));val
 }
 init <- c(rep(0,S+p),rep(log(sum(e$status)/max(1,sum(ifelse(is.finite(e$R),(e$L+e$R)/2,e$L)))),K))
 fit <- nlminb(init,function(t)calc(t)$ll,function(t)calc(t)$g,lower=c(rep(-Inf,S+p),rep(-24,K)),control=list(iter.max=180,eval.max=350,rel.tol=1e-12))
 th <- fit$par;free <- th> -23.99;g <- calc(th)$g
 stopifnot(all(is.finite(th)),max(abs(g[free]))<.15)
 H <- optimHess(th,function(t)calc(t)$ll,function(t)calc(t)$g)[free,free,drop=FALSE]
 U <- calc(th,TRUE)[,free,drop=FALSE]
 z <- U%*%solve(H)[,seq_len(S),drop=FALSE]
 list(b=th[seq_len(S)],psi=sapply(seq_len(S),function(i)wsum(z[,i],hh,G)))
}
lin <- function(f,w,N,events,bref,contrast){
 b <- sum(w*vapply(f[names(w)],function(v)v$b,numeric(1)));ifn <- Reduce("+",Map(function(z,h)z$psi*h,f[names(w)],w))
 list(b=b,V=sum(ifn^2),N=N,events=events,bref=bref,contrast=contrast,ifn=ifn)
}
effects <- function(f,N,events,includeIF=FALSE){
 weights <- list(total=c(harm=1,ref=-1))
 if(!is.null(f$up)){weights$shapley01 <- c(up=.5,ref=-.5,harm=.5,down=-.5);weights$shapley10 <- c(down=.5,ref=-.5,harm=.5,up=-.5)}
 if(!is.null(f$excl))weights$exclusion <- c(excl=1,ref=-1)
 rows <- lapply(names(weights),function(n){z <- lin(f,weights[[n]],N,events,f$ref$b,n);if(!includeIF)z$ifn <- NULL;z})
 names(rows) <- names(weights);rows
}
expo <- function(ref,h,china){x <- list(ref=ref,harm=h);if(china){x$up <- ifelse(ref==0 & h==1,1,ref);x$down <- ifelse(ref==1 & h==0,0,ref)};x}
risk <- function(obj,ds,tag){
 d <- obj$d;x <- exposures(d,obj$key,ds);c <- obj$key=="charls_w1"
 e <- load_endpoint(d,obj$key,"mort",tag);e$status <- e$code;e$time <- if(c)e$mid else e$exact
 i <- which(!is.na(x$ref)&!is.na(x$harm)&!is.na(e$status)&is.finite(e$time)&(if(c)TRUE else !is.na(x$cum)))
 list(i=i,e=e,x=x)
}
thin <- function(Z){if(!ncol(Z))return(Z);q <- qr(cbind(1,Z));Z[,sort(q$pivot[seq_len(q$rank)][-1]-1),drop=FALSE]}
fitted_versions <- function(obj,x,i,e,m,tag="",weights=NULL,hh=obj$d$hh,G=obj$G,engine=NULL){
 C <- obj$key=="charls_w1";Z <- thin(obj$A[[m]][i,,drop=FALSE]);ee <- e[i,];cluster <- hh[i];out <- list()
 for(nm in names(x)){
  same <- names(out)[vapply(names(out),function(j)identical(x[[j]][i],x[[nm]][i]),logical(1))]
  if(length(same)){out[[nm]] <- out[[same[1]]];next}
  good <- !is.na(x[[nm]][i]);v <- x[[nm]][i][good];y <- ee[good,];cm <- thin(Z[good,,drop=FALSE]);group <- cluster[good];X <- cbind(v,cm)
  if(!is.null(weights)){
   ww <- weights[i][good];ww <- ww/mean(ww)
   if(C){cuts <- if(tag=="_ext")seq(0,120,24) else seq(0,72,24);f <- tvpe(v,cm,y,group,G,cuts,rep(1,length(cuts)),ww);f$psi <- as.vector(f$psi)}
   else {fit <- coxph(Surv(time,status)~X,y,weights=ww,cluster=group,ties="breslow",x=TRUE,robust=TRUE)
    f <- list(b=unname(coef(fit)[1]),psi=wsum(residuals(fit,type="dfbeta",weighted=TRUE)[,1],group,G))}
  }else if(identical(engine,"FG"))f <- coxfit(X,y,group,G,"FG")
  else if(C){
   cuts <- if(tag=="_ext")seq(0,120,24) else seq(0,72,24)
   f <- tryCatch(pefit(X,y,group,G,cuts),error=function(err){
    if(!grepl("singular|convergence|constrained fit score",conditionMessage(err)))stop(err)
    alt <- tvpe(v,cm,y,group,G,cuts,rep(1,length(cuts)));alt$psi <- as.vector(alt$psi);alt
   })
  }
  else f <- coxfit(X,y,group,G,"Cox")
  out[[nm]] <- f
 }
 out
}
