"""Portable entry point. Work with a new private workspace for every authorized replay."""
from datetime import datetime, timezone
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def read(path):
    return json.loads(path.read_text())
def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
def under(base,name):
    path=base/name
    if Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError("Expected a relative input name")
    return path
def verify_package():
    manifest=ROOT/"audit_summary/final_release_manifest_sha256.json"
    for name,value in read(manifest).items():
        if sha(under(ROOT,name))!=value:raise ValueError("Public package checksum mismatch: "+name)
def setting(key,cfg):
    value=os.getenv("HRS_CHARLS_"+key.upper()) or cfg.get(key)
    if not value:raise ValueError("Set HRS_CHARLS_"+key.upper()+" or config/paths.json")
    path=(ROOT/Path(os.path.expandvars(value)).expanduser()).resolve(strict=True)
    if not path.is_dir():raise ValueError("Expected directory: "+key)
    return path
def cache_inputs(base,dest):
    # The source and cache are distinct. Only read existing Gate 1–4 products.
    names={"01_audit/file_inventory.json","01_audit/env_check.json"}
    for stage in range(1,5):
        name=f"01_audit/step{stage}_manifest_sha256.json"
        items=read(base/name)
        for k,v in items.items():
            if Path(k).name.startswith("._") or k.startswith("src/"):continue
            if stage==1 and k not in {"01_audit/step1_audit_metrics.json",*names}:continue
            if sha(under(base,k))!=v:raise ValueError("Frozen input checksum mismatch: "+k)
            names.add(k)
        names.add(name)
    for k in sorted(names):
        source=under(base,k)
        target=under(dest,k)
        target.parent.mkdir(parents=True,exist_ok=True)
        if k.startswith("data_cache/"):target.symlink_to(source)
        else:shutil.copyfile(source,target)
def main(mode):
    verify_package()
    env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1","ANALYSIS_PYTHON":sys.executable,
         "OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1","VECLIB_MAXIMUM_THREADS":"1",
         "SOURCE_DATE_EPOCH":str(int(datetime(2026,12,11,tzinfo=timezone.utc).timestamp())),"PYTHONHASHSEED":"20261211"}
    if mode=="--smoke-test":
        subprocess.run([sys.executable,"-B","tests/test_pipeline_synthetic.py"],cwd=ROOT,env=env,check=True)
        return
    if mode not in ("--full","--from-cache"):raise SystemExit("Choose --smoke-test, --from-cache or --full")
    cfg=read(ROOT/"config/paths.json") if (ROOT/"config/paths.json").is_file() else {}
    work=setting("workdir",cfg)
    if work.is_relative_to(ROOT):raise ValueError("Use a private work directory outside the release.")
    source=setting("raw" if mode=="--full" else "cache",cfg)
    if work.is_relative_to(source):raise ValueError("Keep the replay workspace outside the input directory.")
    dest=Path(tempfile.mkdtemp(prefix="revision_audit_",dir=work))
    print("Private reproduction workspace:",dest,flush=True)
    for folder in ["src","config","tests","tools"]:
        shutil.copytree(ROOT/folder,dest/folder,ignore=shutil.ignore_patterns("._*","__pycache__","paths.json"))
    for name in ["AGENTS.md","run_all.sh"]:shutil.copyfile(ROOT/name,dest/name)
    for folder in ["01_audit","02_outputs/tables","02_outputs/figures","02_outputs/tables_publication","data_cache/step3_Rlib","data_cache/step3_tmp","data_cache/step4_work","manuscript/cover_letters"]:
        (dest/folder).mkdir(parents=True,exist_ok=True)
    env["TMPDIR"]=str(dest/"data_cache/step3_tmp")
    if mode=="--full":
        (dest/"00_isolated_raw").symlink_to(source,target_is_directory=True)
        for i in range(1,13):
            script=next((dest/"src").glob(f"{i:02d}_*"))
            cmd=["Rscript","--vanilla"] if script.suffix==".R" else [sys.executable,"-B"]
            subprocess.run([*cmd,str(script)],cwd=dest,env=env,check=True)
    else:cache_inputs(source,dest)
    env["SYNTHETIC_AUDIT_LOG"]=str(dest/"01_audit/synthetic_smoke_test.json")
    subprocess.run([sys.executable,"-B","tests/test_pipeline_synthetic.py"],cwd=dest,env=env,check=True)
    for i in (13,14,15,16,18,19):
        script=next((dest/"src").glob(f"{i:02d}_*.py"))
        subprocess.run([sys.executable,"-B",str(script)],cwd=dest,env=env,check=True)
if __name__=="__main__":
    if len(sys.argv)!=2:raise SystemExit("Supply one mode")
    main(sys.argv[1])
