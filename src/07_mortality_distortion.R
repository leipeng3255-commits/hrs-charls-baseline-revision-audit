source("src/step3_engine.R");compile_pe()
stopifnot(file.exists("01_audit/mice_convergence_diagnostics.json"))
directory <- file.path(work,"mortality");checks <- list()
# Validate both PE derivatives on a real data subset with deterministic parameter perturbations.
verify_derivatives <- function(obj){
  d <- obj$d[1:350,];e <- load_endpoint(d,"charls_w1","mort","_ext");x <- cbind(as.numeric(scale(d$age)),d$female)
  sel <- complete.cases(x);x <- x[sel,,drop=FALSE];e <- e[sel,];a <- pe_parts(e$L,e$R,e$code,seq(0,120,24));p <- c(.1,.1,rep(-6,6))
  ev <- function(p)piece_eval(p,t(x),a$left,a$gap,a$kind,a$bin,rep(1.,nrow(x)),TRUE,FALSE)
  h <- 1e-5;v <- ev(p);dirs <- diag(length(p))*h
  grad <- sapply(seq_along(p),function(j)(ev(p+dirs[,j])$ll-ev(p-dirs[,j])$ll)/(2*h))
  I <- sapply(seq_along(p),function(j)(ev(p-dirs[,j])$g-ev(p+dirs[,j])$g)/(2*h))
  a <- list(max_gradient_error=max(abs(grad-v$g)),max_hessian_error=max(abs(I-v$I)))
  stopifnot(max(unlist(a))<.0001);a
}
for(k in names(samples)){
  obj <- cohort(k);C <- k=="charls_w1"
  diseases <- c(shared,if(k=="hrs_w7")"memry" else if(C)c("memry","dyslip","dyslip_bugfixed","liver","kidney","digest","asthma"))
  if(C){test <- verify_derivatives(obj);write_json(test,file.path(work,"pe_derivatives.json"),digits=NA)}
  jobs <- expand.grid(dis=diseases,outcome="mort",tag=if(C)c("","_ext") else "",engine=if(C)c("PE","midCox") else "Cox",model=c("U","A","B"),stringsAsFactors=FALSE)
  run_jobs(obj,jobs,directory,4);message(k," mortality cells complete")
  if(k!="hrs_w7"){
    for(s in if(C)c("hibp","arthr","digest") else c("hibp","arthr"))for(tag in if(C)c("","_ext") else ""){
      checks[[length(checks)+1L]] <- validation(obj,s,"mort",tag,if(C)"PE" else "Cox",file.path(work,"bootstrap"),20261211L+length(checks)*1000L)
    }
  }
  rm(obj);gc()
}
out <- collect(directory,"mortality")
mid <- merge(out[engine=="PE"&contrast=="total"],out[engine=="midCox"&contrast=="total"],by=c("cohort","window","disease","model"),suffixes=c("_PE","_mid"))
cmp <- mid[,.(cohort,window,disease,model,ratio_PE,ratio_mid,relative_difference=abs(ratio_mid/ratio_PE-1))]
hr_agreement <- merge(out[engine=="PE" & contrast %in% c("beta_ref","beta_harm")],out[engine=="midCox" & contrast %in% c("beta_ref","beta_harm")],by=c("cohort","window","disease","model","contrast"),suffixes=c("_PE","_mid"))
max_hr <- max(abs(hr_agreement$ratio_mid/hr_agreement$ratio_PE-1))
write_json(list(max_relative_HR_difference=max_hr,derivatives=fromJSON(file.path(work,"pe_derivatives.json")),midpoint_comparison=cmp,max_relative_difference=max(cmp$relative_difference)),file.path("01_audit","step3_mortality_internal_validation.json"),digits=NA,auto_unbox=TRUE)
write_json(list(mortality=checks),"01_audit/se_validation_bootstrap.json",digits=NA,auto_unbox=TRUE)

status <- system2(Sys.getenv("ANALYSIS_PYTHON", unset="python3"),c("-B","src/step3_deliver.py","--mortality-workbook"))
stopifnot(status==0L)
