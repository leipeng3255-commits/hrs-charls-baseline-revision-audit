# RAND HRS Longitudinal File 2022 V1. Pass the numeric respondent-level
# ever-diagnosed variable and its SAME-WAVE dispute flag, not a current-condition item.
hrs_prospective <- function(ever, flag) {
  stopifnot(is.numeric(ever), is.numeric(flag), length(ever)==length(flag))
  baseline <- ifelse(ever %in% c(0,1), as.integer(ever), NA_integer_)
  # f=6 records an earlier positive overwritten after denial. f=5 indicates
  # an earlier missing value rewritten to no: the prior answer is unknown.
  baseline[which(flag==6)] <- 1L
  baseline[which(flag==5)] <- NA_integer_
  baseline
}
# Example only: with RAND data already loaded, use
# h10_pre <- hrs_prospective(hrs$r10hibpe, hrs$r10hibpf)
# Keep all original variables and labels. An absent flag variable is a
# disease/wave limitation; do not silently supply a vector of zeros.
stopifnot(identical(hrs_prospective(c(0,0,1,NA),c(6,5,1,NA)),c(1L,NA_integer_,1L,NA_integer_)))
