# Standalone synthetic cohort. The caller supplies only source code and an empty configuration.
suppressPackageStartupMessages(library(data.table))
source("src/step3_engine.R")
compile_pe()
set.seed(20261211)
n <- 1200L; hh <- rep(seq_len(n/2),each=2);G <- max(hh)
z <- rnorm(n); x <- rbinom(n,1,.35); u <- rnorm(G,sd=.25)[hh]
death <- rexp(n,exp(.45*x+.18*z+u)/160)
censor <- runif(n,75,150);t <- pmin(death,censor);status <- as.integer(death<=censor)
change <- (t>24)&(runif(n)<ifelse(x==1,.24,.10));h <- ifelse(change,1L-x,x)
stopifnot(sum(x==0&h==1)>0,sum(x==1&h==0)>0,all(!change[t<=24]))
L <- t;R <- ifelse(status==1,t,Inf)
ic <- status==1 & runif(n)<.55
L[ic] <- floor(t[ic]/12)*12;R[ic] <- L[ic]+12
onset <- rexp(n,exp(.28*x+.14*z+u)/120)
ec <- ifelse(onset<t,1L,ifelse(status==1,2L,0L))
ee <- data.frame(code=ec,time=pmin(onset,t),status=as.integer(ec==1))
e <- data.frame(L=L,R=R,status=status)
versions <- list(ref=x,harm=h,only01=pmax(x,h),only10=pmin(x,h))
rows <- lapply(c("PE","FG"),function(engine){
 fg <- if(engine=="FG")fgexpand(ee) else NULL
 fits <- lapply(versions,function(v){
   X <- cbind(v,z)
   if(engine=="PE")pefit(X,e,hh,G,c(0,24,48,72,96)) else coxfit(X,ee,hh,G,"FG",g=fg)
 })
 a <- contrast(fits);err <- abs(a[contrast=="total",b]-sum(a[contrast%in%c("shapley01","shapley10"),b]))
 diff <- fits$harm$psi-fits$ref$psi;stopifnot(length(diff)==G,err<1e-10,sum(diff^2)>0,all.equal(sum(diff^2),a[contrast=="total",W])==TRUE)
 data.table(engine=engine,N=n,households=G,exact=sum(status==1&!ic),interval=sum(ic),incident=sum(ec==1),competing=sum(ec==2),backfill=sum(x<h),denial=sum(x>h),total=a[contrast=="total",b],backfill_component=a[contrast=="shapley01",b],denial_component=a[contrast=="shapley10",b],closure_error=err,paired_variance=sum(diff^2))
})
fwrite(rbindlist(rows),"synthetic_results.csv")
