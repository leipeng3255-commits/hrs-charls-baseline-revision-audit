"""Shared I/O and provenance for the Step 2 scripts."""
import hashlib, json, os, re, sys, tempfile
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'data_cache/step2_env'))
import pyreadstat
RAW=ROOT/'00_isolated_raw'
NEW=RAW/'charls_raw_tables'
CACHE=ROOT/'data_cache'
AUD=ROOT/'01_audit'
OUT=ROOT/'02_outputs'
C=RAW/'h_charls/H_CHARLS_D_Data.dta'
H=RAW/'hrs/randhrs1992_2022v1.dta'
D=['hibp','diab','heart','strok','lung','arthr','cancr','psych']
ITEMS=dict(zip('hibp dyslip diab cancr lung liver heart strok kidney digest psych memry arthr asthma'.split(),range(1,15)))
def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def jsonout(p,obj):
    tmp=p.with_name('.tmp_'+p.name)
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=1,allow_nan=False,default=lambda x:x.item())+'\n')
    os.replace(tmp,p)
def meta(p):
    return pyreadstat.read_dta(p,metadataonly=True,user_missing=True,usecols=None if p!=H else [],encoding=None)[1]
def hmeta():
    # Restrict the metadata probe to catalogued fields when requesting data.
    return pyreadstat.read_dta(H,metadataonly=True,user_missing=True,usecols=[])[1]
def read(p,cols,idcol=None,letter=False):
    assert cols
    d,m=pyreadstat.read_dta(p,usecols=list(dict.fromkeys(cols)),user_missing=True,output_format='dict',disable_datetime_conversion=True)
    x=pd.DataFrame(d)
    if idcol:
        assert x[idcol].notna().all() and x[idcol].is_unique, (p.name,idcol)
        x=x.set_index(idcol)
    if not letter:
        x=x.apply(pd.to_numeric,errors='coerce')
    return x
def parquet(x,p):
    assert x.index.is_unique
    tmp=p.with_name('.tmp_'+p.name);x.to_parquet(tmp,compression='zstd');os.replace(tmp,p)
def align(x,idx):
    assert idx.is_unique and x.index.is_unique
    return x.reindex(idx)
def ym(y,m):
    return (12*y+m).where(y.between(1900,2040)&m.between(1,12))
def pct(a,b):return None if not b else round(100*int(a)/int(b),4)
