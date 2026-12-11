* W1 health file already in memory. Never convert its string ID to numeric.
confirm string variable ID
isid ID
assert strlen(ID)==11 & regexm(ID,"^[0-9]+$")
generate str12 id12=substr(ID,1,9)+"0"+substr(ID,10,2)
isid id12
generate byte dyslip_raw=cond(da007_2_==1,1,cond(da007_2_==2,0,.))
* Within a working COPY of the Harmonized CHARLS D generator, replace only
* dyslipidemia historical-update predicates in the audited blocks.
* W3: da007_w2_1_4_ -> da007_w2_1_2_; W4: da010_w2_2_4_ -> da010_w2_2_2_.
* Executable illustrations inside the respective W3/W4 generator contexts:
capture program drop corrected_dyslip_update
program define corrected_dyslip_update
    syntax , Wave(integer) Prior(integer)
    if !inlist(`wave',3,4) | !inrange(`prior',1,`wave'-1) exit 198
    if `wave'==3 {
        replace r`prior'dyslipf=5 if preload==0 & da007_w2_1_2_==2 & r`prior'dyslipf==0
        replace r`prior'dyslipf=6 if preload==1 & da007_w2_1_2_==2 & r`prior'dyslipf==0
        replace r`prior'dyslipe=1 if preload==0 & da007_w2_1_2_==2 & r`prior'dyslipe==0
        replace r`prior'dyslipe=0 if preload==1 & da007_w2_1_2_==2 & r`prior'dyslipe==1
    }
    if `wave'==4 {
        replace r`prior'dyslipf=6 if preload==1 & da010_w2_2_2_==99 & r`prior'dyslipf==0
        replace r`prior'dyslipe=0 if preload==1 & da010_w2_2_2_==99 & r`prior'dyslipe==1
    }
end
* Call once for each prior wave under the original eligibility and preload rules.
