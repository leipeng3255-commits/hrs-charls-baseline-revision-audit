"""Assemble and verify separate public software and private submission archives."""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from zipfile import ZIP_DEFLATED, ZipFile

ROOT=Path(__file__).resolve().parents[1]
AUD=ROOT/"01_audit"
OUT=ROOT/"02_outputs"
PUBLIC=ROOT/"release_github_zenodo"
TEMPLATES=ROOT/"config/open_release_templates"
PUBZIP="HRS_CHARLS_Revision_Audit_GitHub_Zenodo_v1.0.0.zip"
MANIFEST="final_release_manifest_sha256.json"
RESTRICTED={".dta",".parquet",".rds",".rdata",".sav",".zip",".csv",".pdf",".xlsx",".docx",".db",".pkl",".dat",".xpt"}
def read(p):return json.loads(p.read_text())
def dump(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+".tmp")
    tmp.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    tmp.replace(p)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def clean_files(p):
    return sorted(f for f in p.rglob("*") if f.is_file() and not any(n.startswith(".") or n=="__pycache__" for n in f.relative_to(p).parts))
def replace_function(s,start,end,replacement):
    a=s.index(start);b=s.index(end,a)
    return s[:a]+replacement+"\n\n"+s[b:]
def portable(p):
    s=p.read_text()
    if p.name.startswith("01_step1"):
        s=replace_function(s,"V = Path(", "H = RAW/", "RAW = ROOT/'00_isolated_raw'\nOUT = ROOT/'01_audit'")
        s=replace_function(s,"def stage():","def environment():","from portable_sources import stage_one as stage")
        s=s.replace("assert V.is_mount()","assert RAW.is_dir()").replace("Path.home()/'.local/bin/python-sci'","Path(sys.executable)").replace("readonly_mount=True","readonly_inputs=True")
    elif p.name.startswith("02_charls"):
        s=replace_function(s,"def isolate():","def replay():","from portable_sources import stage_two as isolate")
    elif p.name.startswith("17_reproduce"):
        return (TEMPLATES/"runner.py.in").read_text()
    elif p.name=="step5_common.py":
        s=s.replace("assert root.parent.is_mount()","assert (root/'01_audit').is_dir()")
    elif p.name.startswith("15_make"):
        # Use the current manuscript checklist in the public table set as well.
        s=replace_function(s,"BOX=[","if __name__==", """def box():
    source=root/'config/manuscript_templates/box1.md.in'
    d=document(False)
    for line in source.read_text().splitlines():
        if line.startswith('# '):d.add_heading(line[2:],0)
        elif line.startswith('## '):head(d,line[3:])
        elif line.startswith('**'):
            tag,body=line[2:].split('** ',1)
            para=d.add_paragraph();para.add_run(tag+' ').bold=True;para.add_run(body)
        elif line:d.add_paragraph(line)
    d.save(pub/'Box1_checklist.docx')
    (pub/'Box1_checklist.md').write_text(source.read_text())""")
    elif p.name.startswith("16_step5"):
        s=s.replace("        assert subset and all(",'''        # The entry point verifies the public code manifest. Verify private scientific inputs here.
        subset={k:v for k,v in subset.items() if not k.startswith('src/') and not Path(k).name.startswith('._')}
        assert subset and all(''')
    elif p.name.startswith("18_render"):
        s=replace_function(s,"    flag=stat.UF_IMMUTABLE","    assert all(sha(root/k)","    dump(manifest,hashes)")
    elif p.name=="test_pipeline_synthetic.py":
        s=s.replace("dest=ROOT/'01_audit/synthetic_smoke_test.json';dest.parent.mkdir(exist_ok=True)",
                    '''target=os.environ.get("SYNTHETIC_AUDIT_LOG")
    if not target:
        print(f"Synthetic PE and Fine–Gray PASS ({elapsed:.2f} s)");return
    dest=Path(target);dest.parent.mkdir(parents=True,exist_ok=True)''')
    elif p.suffix==".R":
        s=s.replace('path.expand("~/.local/bin/python-sci")','Sys.getenv("ANALYSIS_PYTHON", unset="python3")')
    return s
def assemble(dest):
    expected=set()
    def write(name,s):
        target=dest/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(s);expected.add(name)
    def metadata(name,obj):write(name,json.dumps(obj,indent=2,ensure_ascii=False)+"\n")
    for folder,ext in [("src",{".R",".py",".cpp"}),("tests",{".py",".R"}),("tools/extract_prospective_baseline",{".do",".R"})]:
        for f in clean_files(ROOT/folder):
            if folder=="src" and f.name.startswith(("21_","22_","23_")):continue  # Private release-management tools
            if f.suffix not in ext:raise ValueError("Unexpected source extension: "+f.name)
            write(f.relative_to(ROOT).as_posix(),portable(f))
    write("src/portable_sources.py",(TEMPLATES/"sources.py.in").read_text())
    for f in clean_files(ROOT/"config/manuscript_templates"):
        write(f.relative_to(ROOT).as_posix(),f.read_text())
    for name in ["codebook_locked.json","manuscript_meta.json","supplement_numeric_baseline.json"]:
        write("config/"+name,(ROOT/"config"/name).read_text())
    step1=[]
    for row in read(AUD/"file_inventory.json")["isolated"]:
        path=row["path"]
        group={"hrs":"HRS","h_charls":"H_CHARLS","charls2011":"W1"}[Path(path).parts[1]]
        step1.append({"path":path,"sha256":row["sha256"],"group":group})
    step2=[{"path":"00_isolated_raw/charls_raw_tables/"+row["name"],"sha256":row["sha256"]} for row in read(AUD/"step2_raw_sources.json")]
    metadata("config/source_layout.json",{"step1":step1,"step2":step2})
    metadata("config/paths.example.json",{"raw":"../private-inputs/isolated","cache":"../private-inputs/frozen-project","workdir":"../private-work"})
    meta=read(ROOT/"config/manuscript_meta.json")
    for source,target in [("README.md.in","README.md"),("LICENSE.in","LICENSE"),("gitignore.in",".gitignore"),("run_all.sh.in","run_all.sh")]:
        contents=(TEMPLATES/source).read_text()
        if target=="README.md":
            for field in ("ethics","acknowledgments"):
                token="{{"+field+"}}"
                assert contents.count(token)==1
                contents=contents.replace(token,meta[field])
            if meta.get("zenodo_doi"):
                contents+="\nSoftware release v1.0.0: "+meta["repository_url"]+"/releases/tag/v1.0.0 — https://doi.org/"+meta["zenodo_doi"]+"\n"
            assert not re.search(r"[\u3400-\u9fff]",contents)
        write(target,contents)
    (dest/"run_all.sh").chmod(0o755)
    write("AGENTS.md","Keep restricted inputs and all study outputs in a private workspace. Run the synthetic test with bash run_all.sh --smoke-test.\n")
    title=meta["title"]
    quote=lambda value:json.dumps(value,ensure_ascii=False)
    description="Software and synthetic tests for a cross-national audit of retrospective revision of baseline disease histories and associations with mortality and disability."
    # CFF 1.2 has no funding field. Keep the full funding statement in its abstract.
    citation=["cff-version: 1.2.0",'message: "Please cite this software and the accompanying study."',
              "type: software","title: "+quote(title),'version: "1.0.0"',"license: MIT",
              "abstract: "+quote(description+" "+meta["funding"]),"authors:"]
    creators=[]
    for author in meta["authors"]:
        institution=meta["affiliations"][author["affiliation"]]
        citation.extend(["  - family-names: "+quote(author["family"]),
                         "    given-names: "+quote(author["given"]),"    affiliation: "+quote(institution)])
        if author.get("email"):
            citation.append("    email: "+quote(author["email"]))
        creators.append({"name":author["family"]+", "+author["given"],"affiliation":institution})
        if author.get("orcid"):
            creators[-1]["orcid"]=author["orcid"].split("/")[-1]
            citation.append("    orcid: "+quote("https://orcid.org/"+creators[-1]["orcid"]))
    links={}
    if meta.get("zenodo_doi"):
        citation.extend(["doi: "+quote(meta["zenodo_doi"]),"repository-code: "+quote(meta["repository_url"])])
        links["related_identifiers"]=[{"identifier":meta["repository_url"]+"/releases/tag/v1.0.0","relation":"isIdenticalTo","scheme":"url"}]
    write("CITATION.cff","\n".join(citation)+"\n")
    metadata(".zenodo.json",{**links,"title":title,"description":description+" "+meta["funding"],"upload_type":"software",
             "version":"1.0.0","license":"mit","creators":creators,
             "keywords":["longitudinal cohorts","information bias","harmonization","survival analysis","competing risks","reproducibility"]})
    for name in ["manuscript_number_audit.json","step7_style_and_abbr_lint.json"]:
        assert read(AUD/name)["status"]=="PASS"
        write("audit_summary/"+name,(AUD/name).read_text())
    return expected
def sidecars(root):
    for f in root.rglob("*"):
        if f.is_file() and (f.name.startswith("._") or f.name==".DS_Store"):f.unlink()
def files(root):
    return sorted(f for f in root.rglob("*") if f.is_file() and ".git" not in f.relative_to(root).parts)
def inspect(root,expected):
    allfiles=files(root)
    actual={f.relative_to(root).as_posix() for f in allfiles}
    if actual!=expected:raise ValueError(("Unexpected public inventory",actual^expected))
    private="\u5927\u5f6d"
    id_number=re.compile(r"(?<![\w.])\d{9,12}(?![\w.])")
    id_assignment=re.compile(r'''(?ix)(?<![\w])["']?(?:hhidpn|hhid|person_?id|participant_?id|respondent_?id|household_?id|id12|id)["']?\s*[:=]\s*["']?\d{3,}''')
    bad=[]
    for p in root.rglob("*"):
        if ".git" in p.relative_to(root).parts:continue
        name=p.relative_to(root).as_posix()
        if p.is_symlink() or private in name:bad.append((name,"path"))
        if p.is_dir():continue
        if p.suffix.lower() in RESTRICTED:bad.append((name,"restricted type"))
        s=p.read_text(encoding="utf-8")
        if "\0" in s or private in s or re.search(r"/(?:Volumes|Users|home)/[\w.-]+",s):bad.append((name,"binary or private path"))
        scan=s
        if name in {"config/manuscript_meta.json","CITATION.cff",".zenodo.json"}:
            # This public award number has the same length as a survey identifier.
            # Allow it only in its full named-program citation in these metadata files.
            award="National College Students' Innovation and Entrepreneurship Training Program (Grant No. "+"202610"+"379020)"
            scan=s.replace(award,"National College Students' Innovation and Entrepreneurship Training Program")
        if name in {"CITATION.cff",".zenodo.json"} and not s.isascii():bad.append((name,"non-ASCII metadata"))
        if id_number.search(scan) or id_assignment.search(s):bad.append((name,"candidate participant identifier"))
        if p.suffix==".py":ast.parse(s,filename=name)
        if p.suffix==".json":
            obj=json.loads(s)
            if name.startswith("audit_summary/"):
                identifiers={"hhid","pn","hhidpn","id12","id","respondent_id","person_id","household_id","participant_id"}
                def visit(value):
                    if isinstance(value,dict):
                        if identifiers.intersection(k.lower() for k in value):bad.append((name,"person-level field in public audit"))
                        for v in value.values():visit(v)
                    if isinstance(value,list):
                        for v in value:visit(v)
                visit(obj)
    if bad:raise ValueError(("Privacy gate failed",bad))
    return {"files_scanned":len(allfiles),"restricted_files":0,"private_path_matches":0,"candidate_personal_id_records":0,"unexpected_files":0,"symlinks":0,
            "method":"Explicit source/aggregate inventory, UTF-8 text validation, path and restricted-extension checks, participant-ID assignments and cohort identifier-length pattern scan."}
def public_manifest(root):
    target=root/"audit_summary"/MANIFEST
    dump(target,{p.relative_to(root).as_posix():sha(p) for p in files(root) if p!=target and not p.name.startswith("._") and p.name!=".DS_Store"})
def zip_checked(target,base,members):
    members=sorted(members)
    tmp=target.with_suffix(".tmp")
    with ZipFile(tmp,"w",compression=ZIP_DEFLATED) as z:
        for p in members:z.write(p,p.relative_to(base).as_posix())
    with ZipFile(tmp) as z:
        assert z.testzip() is None
        assert z.namelist()==[p.relative_to(base).as_posix() for p in members]
        for p in members:
            with z.open(p.relative_to(base).as_posix()) as stream:assert hashlib.file_digest(stream,"sha256").hexdigest()==sha(p)
    tmp.replace(target)
    return {"name":target.name,"members":len(members),"sha256":sha(target)}
def submission(final=False):
    paths=clean_files(ROOT/"manuscript")
    if final:paths=[p for p in paths if p.name!="references_seed.bib"]
    extensions=(".pdf",".svg",".png") if final else (".pdf",".svg")
    figures=sorted(p for p in (OUT/"figures").glob("Figure*") if p.suffix in extensions)
    tables=sorted(p for p in (OUT/"tables_publication").glob("*") if re.match(r"(?:Table[123]_|Supplementary_Tables_S1_to_S8\.)",p.name) and p.suffix in (".xlsx",".docx"))
    assert len(figures)==6*len(extensions) and len({p.stem for p in figures})==6 and len(tables)==8
    must={"Manuscript_Main_IJE","Manuscript_Expanded_Review","Box1_checklist"}
    assert all({p.stem for p in paths if p.suffix==s}>=must for s in (".md",".docx"))
    assert len([p for p in paths if p.name.startswith("Cover_Letter_")])==3
    assert {"STROBE_RECORD_Checklist.docx","Gateway_Dissemination_Bug_Note.md"}<={p.name for p in paths}
    name="Step7_Submission_Package.zip"
    if final:
        assert {"references_verified.bib","references_verified.ris"}<={p.name for p in paths}
        name="Final_IJE_Submission_Package_v1.0.0.zip"
    return zip_checked(OUT/name,ROOT,paths+figures+tables)
def refresh_local():
    target=AUD/MANIFEST
    prior=read(target)
    names=set(prior)
    for folder in ["config","src","01_audit","02_outputs","manuscript"]:
        names.update(p.relative_to(ROOT).as_posix() for p in clean_files(ROOT/folder))
    names.update(p.relative_to(ROOT).as_posix() for p in files(PUBLIC))
    names.discard(target.relative_to(ROOT).as_posix())
    hashes={n:sha(ROOT/n) for n in sorted(names)}
    flag=getattr(stat,"UF_IMMUTABLE",0)
    if flag and hasattr(os,"chflags"):os.chflags(target,target.stat().st_flags & ~flag)
    try:dump(target,hashes)
    finally:
        if flag and hasattr(os,"chflags"):os.chflags(target,target.stat().st_flags | flag)
    assert all(sha(ROOT/k)==v for k,v in read(target).items())
    return len(hashes)
def check_replay(work):
    if not work.is_dir() or work.resolve().is_relative_to(ROOT):
        raise ValueError("Choose an existing private workspace outside the project.")
    with tempfile.TemporaryDirectory(prefix="verify_step7_",dir=work) as folder:
        env={**os.environ,"ANALYSIS_PYTHON":sys.executable,"HRS_CHARLS_CACHE":str(ROOT),"HRS_CHARLS_WORKDIR":folder}
        proc=subprocess.run(["bash","run_all.sh","--from-cache"],cwd=PUBLIC,env=env,text=True,capture_output=True)
        if proc.returncode:raise RuntimeError(proc.stdout[-1200:]+proc.stderr[-2400:])
        replay,=Path(folder).glob("revision_audit_*")
        names=["Manuscript_Main_IJE.md","Manuscript_Expanded_Review.md","Box1_checklist.md","Gateway_Dissemination_Bug_Note.md"]
        for n in names:assert sha(replay/"manuscript"/n)==sha(ROOT/"manuscript"/n),n
        for n in ["step7_style_and_abbr_lint.json","manuscript_number_audit.json"]:
            a,b=(read(r/"01_audit"/n) for r in (ROOT,replay))
            assert a==b,n
        assert read(replay/"01_audit/step5_visual_qc.json")["supplement_numeric_readback"]==read(AUD/"step5_visual_qc.json")["supplement_numeric_readback"]
    return {"status":"PASS","identical_markdown":names,"numerical_audit_equal":True,"style_audit_equal":True,"supplement_numeric_readback_equal":True,"real_model_refits":0}

def build(cache_check_dir=None):
    if not TEMPLATES.is_dir():
        # A published checkout can independently verify and repackage its signed source set.
        entries=read(ROOT/"audit_summary"/MANIFEST)
        for n,v in entries.items():assert sha(ROOT/n)==v,n
        expected=set(entries)|{"audit_summary/"+MANIFEST}
        inspect(ROOT,expected)
        print(zip_checked(ROOT.parent/PUBZIP,ROOT,files(ROOT)))
        return
    if (PUBLIC/".git").exists():raise RuntimeError("Refusing to replace an active release checkout")
    temporary=Path(tempfile.mkdtemp(prefix="step7_stage_",dir=ROOT/"data_cache"))
    expected=assemble(temporary)
    sidecars(temporary);inspect(temporary,expected)
    public_manifest(temporary);expected.add("audit_summary/"+MANIFEST);sidecars(temporary)
    if PUBLIC.exists():
        old=read(PUBLIC/"audit_summary"/MANIFEST)
        for n,v in old.items():assert sha(PUBLIC/n)==v,"Refusing to replace edited release: "+n
        assert {p.relative_to(PUBLIC).as_posix() for p in files(PUBLIC) if not p.name.startswith("._")}==set(old)|{"audit_summary/"+MANIFEST}
        previous=Path(tempfile.mkdtemp(prefix="step7_previous_",dir=ROOT/"data_cache"))/"release"
        PUBLIC.rename(previous)
    temporary.rename(PUBLIC)
    log=AUD/"step7_synthetic_runtime.tmp"
    env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","R_LIBS","R_LIBS_USER","R_PROFILE_USER","HRS_CHARLS_RAW","HRS_CHARLS_CACHE","HRS_CHARLS_WORKDIR")}
    env.update(ANALYSIS_PYTHON=sys.executable,SYNTHETIC_AUDIT_LOG=str(log),COPYFILE_DISABLE="1")
    assert not any((PUBLIC/sub).exists() for sub in ("00_isolated_raw","data_cache","01_audit"))
    start=time.monotonic()
    proc=subprocess.run(["bash","run_all.sh","--smoke-test"],cwd=PUBLIC,env=env,check=True,text=True,capture_output=True,timeout=120)
    elapsed=time.monotonic()-start
    smoke=read(log);assert smoke["status"]=="PASS" and smoke["source_data"]=="synthetic only"
    dump(PUBLIC/"audit_summary/synthetic_smoke_test.json",smoke);log.unlink()
    expected.add("audit_summary/synthetic_smoke_test.json")
    public_manifest(PUBLIC);sidecars(PUBLIC)
    gate=inspect(PUBLIC,expected)
    for n,v in read(PUBLIC/"audit_summary"/MANIFEST).items():assert sha(PUBLIC/n)==v,n
    assert len(files(PUBLIC/"audit_summary"))==4
    result={"status":"PASS","privacy":gate,"smoke":{"status":"PASS","cwd":"release_github_zenodo","source":"synthetic only","engines":[r["engine"] for r in smoke["verified"]],"test_seconds":smoke["elapsed_seconds"],"command_seconds":elapsed,"stdout":proc.stdout.strip()},"real_model_refits":0,"public_upload":False,
            "software_archive":zip_checked(OUT/PUBZIP,PUBLIC,files(PUBLIC)),"submission_archive":submission()}
    if cache_check_dir:
        result["independent_cached_render"]=check_replay(cache_check_dir)
    dump(AUD/"zenodo_release_audit.json",result)
    count=refresh_local()
    number=read(AUD/"manuscript_number_audit.json")
    print(json.dumps({"status":"PASS","IJE_words":number["word_counts"]["Manuscript_Main_IJE"],"orphan_references":number["orphan_reference_count"],"numeric_mismatches":number["mismatches"],"style":read(AUD/"step7_style_and_abbr_lint.json")["counts"],"supplement":read(AUD/"step5_visual_qc.json")["supplement_numeric_readback"],"release_gate":result,"verified_local_manifest_entries":count,"directory":str(PUBLIC),"submission":str(OUT/result["submission_archive"]["name"]),"public_archive":str(OUT/PUBZIP)},indent=2,ensure_ascii=False))
if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-cache-dir",type=Path,help="Optionally compare a portable cache replay in an existing private work directory")
    build(parser.parse_args().check_cache_dir)
