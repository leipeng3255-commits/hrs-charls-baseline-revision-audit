"""Exercise production estimators in an isolated directory containing no study data."""
import csv,json,os,shutil,subprocess,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        for sub in ['src','01_audit','data_cache/step3_Rlib','data_cache/step3_work/cpp']:(p/sub).mkdir(parents=True,exist_ok=True)
        for f in ['step3_engine.R','step3_pe.cpp']:shutil.copyfile(ROOT/'src'/f,p/'src'/f)
        (p/'01_audit/covariate_missingness.json').write_text('{}')
        subprocess.run(['Rscript','--vanilla',str(ROOT/'tests/test_pipeline_synthetic.R')],cwd=p,check=True,timeout=30,env={**os.environ,'VECLIB_MAXIMUM_THREADS':'1','TMPDIR':tmp})
        rows=list(csv.DictReader((p/'synthetic_results.csv').open()))
        assert [r['engine'] for r in rows]==['PE','FG']
        for r in rows:
            assert int(r['N'])==1200 and 0<float(r['paired_variance']) and all(int(r[k])>0 for k in ('exact','interval','incident','competing','backfill','denial'))
            assert abs(float(r['total'])-float(r['backfill_component'])-float(r['denial_component']))<1e-10
    elapsed=time.monotonic()-start;assert elapsed<30
    log={'status':'PASS','elapsed_seconds':elapsed,'seed':20261211,'source_data':'synthetic only','verified':rows}
    target=os.environ.get("SYNTHETIC_AUDIT_LOG")
    if not target:
        print(f"Synthetic PE and Fine–Gray PASS ({elapsed:.2f} s)");return
    dest=Path(target);dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(log,indent=2)+'\n');print(f'Synthetic PE and Fine–Gray PASS ({elapsed:.2f} s)')
if __name__=='__main__':main()
