* Example: data are already loaded. Verify the release and wave-specific label.
confirm numeric variable r10hibpe
confirm numeric variable r10hibpf
generate byte hibp_pre = r10hibpe if inlist(r10hibpe,0,1)
replace hibp_pre = 1 if r10hibpf == 6
replace hibp_pre = . if r10hibpf == 5
label variable hibp_pre "Hypertension known at baseline before retrospective denial"
