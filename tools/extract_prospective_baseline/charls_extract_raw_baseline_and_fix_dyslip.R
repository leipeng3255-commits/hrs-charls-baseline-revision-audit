# Baseline respondent IDs must remain strings: numeric conversion loses leading zeros.
charls_w1 <- function(id, da007) {
  stopifnot(is.character(id), all(grepl("^[0-9]{11}$",id)), !anyDuplicated(id),
            is.numeric(da007),length(id)==length(da007))
  id12 <- paste0(substr(id,1,9),"0",substr(id,10,11))
  stopifnot(!anyDuplicated(id12))
  data.frame(id12=id12, raw=ifelse(da007==1,1L,ifelse(da007==2,0L,NA_integer_)))
}
# Example: charls_w1(health$ID, health$da007_2_) for dyslipidemia.
# Verify uniqueness on both sides before merging by id12. Do not fill nonmatches with zero.
correct_dyslip_syntax <- function(source_lines) {
  # Operate on an in-memory COPY of the Version D source. Match only assignments
  # to dyslipidemia in the identified W3/W4 historical update blocks. The W4
  # line offsets can differ across line readers. A small margin plus the exact
  # target and predicate guards resolves the same original assignments.
  index <- intersect(c(8818:8837,10750:10771),seq_along(source_lines))
  hit <- index[grepl("^\\s*replace .*dyslip[ef]\\s*=",source_lines[index]) &
               grepl("da007_w2_1_4_|da010_w2_2_4_",source_lines[index])]
  stopifnot(length(hit)==14,any(hit<10000),any(hit>10000))
  source_lines[hit] <- sub("(da007_w2_1_|da010_w2_2_)4_","\\12_",source_lines[hit],perl=TRUE)
  stopifnot(all(grepl("da007_w2_1_2_|da010_w2_2_2_",source_lines[hit])))
  source_lines
}
# Check the original file hash against the disclosure note. Compare the results
# of the published and corrected scripts in separate work areas.
