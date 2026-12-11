source("src/step4_common.R")
Rcpp::sourceCpp("src/step4_sim.cpp",cacheDir=file.path(W,"sim_cpp"))
v2 <- fromJSON("02_outputs/step2_metrics.json",simplifyVector=FALSE)
v3 <- fromJSON("02_outputs/step3_metrics.json",simplifyVector=FALSE)
sev <- fread(file.path(TAB,"step4a_severity_gradient.csv"),colClasses=c(group="character"))
mort <- fread(file.path(TAB,"step3_mortality_distortion.csv"))
cal <- list();obs <- list()
for(k in c("hrs_w10","charls_w1")){
 obj <- getobj(k);d <- obj$d;C <- k=="charls_w1";tag <- if(C)"_ext" else "";t <- if(C)1 else 10
 e <- load_endpoint(d,k,"mort",tag);z <- if(C)e$mid else e$exact
 N <- v2$strobe[[if(C)"C1" else "H10"]]$final
 wc <- v3$mortality_window_counts[[paste0(samples[[k]],tag)]]
 stopifnot(wc$base_n==N,N==nrow(d))
 # Anchor the parametric 12-year risk to the observed crude death fraction;
 # early share uses recorded times, separately from the endpoint count.
 early <- sum(e$code==1 & z<=24,na.rm=TRUE)/sum(e$code==1 & is.finite(z))
 fi <- as.numeric(scale(d[[paste0("fi_v2_w",t)]]))
 sigma <- unname(coef(coxph(Surv(z,e$code)~fi+age+female,data=d))[1])
 std <- sd(d[[paste0("fi_v2_w",t)]],na.rm=TRUE)
 g <- dcast(sev[cohort==k],disease~group,value.var="fi_mean")
 down <- median((g[["10"]]-g[["11"]])/std,na.rm=TRUE)
 up <- if(C)median((g[["01"]]-g[["00"]])/std,na.rm=TRUE) else NA_real_
 cal[[k]] <- list(N=N,mort=wc$death/N,early_share=early,sigma=sigma,down=min(0,down),up=if(C)max(0,up) else NA_real_,observed_down=down,observed_up=up)
 obs[[k]] <- rbindlist(lapply(shared,function(ds){
  r <- risk(obj,ds,tag);i <- r$i;ever <- r$x$ref[i];h <- r$x$harm[i]
  survived <- z[i]>24
  q <- mort[cohort==k & disease==ds & model=="A"& engine==(if(C)"PE" else "Cox") & contrast=="total" & window==(if(C)"extended" else "official")]
  stopifnot(nrow(q)==1)
  data.table(cohort=k,disease=ds,p01_obs=mean(h[ever==0&survived]==1),p10_obs=mean(h[ever==1&survived]==0),p01_all=mean(h[ever==0]==1),p10_all=mean(h[ever==1]==0),p0_obs=mean(ever),RHR_obs=q$ratio)
 }))
}
cal$hrs_w10$up <- cal$charls_w1$up # hypothetical HRS upward-rewrite axis uses the measured CHARLS gradient
obs <- rbindlist(obs);p01 <- c(0,.01,.02,.04,.06,.10,.14);p10 <- c(0,.05,.10,.15,.20,.30,.40)
grid <- CJ(cohort=names(cal),dgm=2:3,p01=p01,p10=p10)[,c("p0","trueHR","reps","type","disease"):=list(.25,1.5,300L,"grid",NA_character_)]
key <- obs[(cohort=="hrs_w10"&disease=="lung")|(cohort=="charls_w1"&disease%in%c("hibp","cancr"))]
anchor <- key[,CJ(dgm=1:3,p0=c(.1,.25,.5),trueHR=c(1.2,1.5,2)),by=.(cohort,disease,p01=p01_obs,p10=p10_obs)]
anchor[,c("reps","type"):=list(500L,"anchor")]
jobs <- rbindlist(list(grid,anchor),use.names=TRUE)
u <- qnorm(((1:1000)-.5)/1000)
sim <- function(j){
 a <- jobs[j];cc <- cal[[a$cohort]];sigma <- if(a$dgm==3)cc$sigma else 0
 mult <- exp(sigma*u)
 h0 <- function(target)uniroot(function(h)mean((1-a$p0)*exp(-h*mult)+a$p0*exp(-h*mult*a$trueHR))-(1-target),c(0,10),tol=1e-12)$root
 early <- h0(cc$mort*cc$early_share);late <- h0(cc$mort)
 intercept <- function(p,b,x){
  if(p==0)return(-Inf)
  if(p==1)return(Inf)
  surv <- if(a$dgm==1)rep(1,length(u)) else exp(-early*mult*a$trueHR^x)
  uniroot(function(v)weighted.mean(plogis(v+b*u),surv)-p,c(-45,45),tol=1e-12)$root
 }
 su <- if(a$dgm==3)cc$up else 0;sdn <- if(a$dgm==3)cc$down else 0
 z <- simulate_cell(15000L,a$reps,20261211L+j,a$dgm,a$p0,a$trueHR,early/24,(late-early)/120,sigma,intercept(a$p01,su,0),intercept(a$p10,sdn,1),su,sdn)
 stopifnot(max(abs(z[,"shapley01"]+z[,"shapley10"]-z[,"delta"]))<1e-10)
 cbind(a,as.data.table(as.list(colMeans(z))),data.table(N=15000,seed=20261211L+j,MCSE_RHR=sd(z[,1])/sqrt(nrow(z)),MCSE_coverage=sd(z[,"coverage_true"])/sqrt(nrow(z)),direction_reversal=if(mean(z[,"delta"])>0)mean(z[,"under_freq"]) else mean(z[,"over_freq"])))
}
rows <- rbindlist(mapjobs(seq_len(nrow(jobs)),function(j)cached(sprintf("sim_%04d",j),function()sim(j))))
gr <- rows[type=="grid"];an <- rows[type=="anchor"];fwrite(gr,file.path(TAB,"step4c_simulation_grid.csv"));fwrite(an,file.path(TAB,"step4c_dgm_comparison.csv"))
pred <- rbindlist(lapply(1:nrow(obs),function(j){a <- obs[j];rbindlist(lapply(2:3,function(m){
 s <- gr[cohort==a$cohort & dgm==m]
 x <- min(max(p01),max(0,a$p01_obs));y <- min(max(p10),max(0,a$p10_obs))
 ss <- s[,.(z=approx(p10,RHR_harm,xout=y,ties="ordered")$y),by=p01]
 pred <- approx(ss$p01,ss$z,xout=x)$y
 cbind(a,data.table(dgm=m,predicted=pred,in_grid=(x==a$p01_obs&y==a$p10_obs)))
}))}))
stats <- function(a)a[,.(n=.N,R2=1-sum((RHR_obs-predicted)^2)/sum((RHR_obs-mean(RHR_obs))^2),MAE=mean(abs(RHR_obs-predicted))),by=.(cohort,dgm)]
dumpj(list(seed=20261211,calibration=cal,mapping=pred,fit=stats(pred),fit_in_grid=stats(pred[in_grid==TRUE]),grid_cells=nrow(gr),comparison_cells=nrow(an),repetitions=sum(rows$reps),notes="Breslow binary Cox on monthly events; administrative censoring at 144 months. Conditional revision probabilities among survivors at 24 months. Fixed true HR is conditional on latent severity, fitted Cox is marginal. Group-mean FI differences in SD units calibrate severity tilt, censored Cox calibrates mortality loading. HRS hypothetical upward tilt borrowed from CHARLS. Bilinear grid interpolation clamps outside points; separate in-grid metrics. R2 predictive, can be negative. Reversal is opposite to each cell's mean direction; over/under denote paired shift from raw. Clinical causality is not identified."),"step4c_simulation.json")
