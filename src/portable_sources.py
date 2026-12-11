"""Validate a researcher's authorized, read-only input files against the archived releases."""
import hashlib
import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def records(step):
    layout=json.loads((ROOT/"config/source_layout.json").read_text())
    rows=[]
    for item in layout[step]:
        relative=item["path"]
        path=ROOT/relative
        if path.stat().st_mode & 0o222 and not os.statvfs(path).f_flag & os.ST_RDONLY:
            raise PermissionError("Use read-only inputs: "+relative)
        with path.open("rb") as f:actual=hashlib.file_digest(f,"sha256").hexdigest()
        if actual!=item["sha256"]:raise ValueError("Wrong source release: "+relative)
        rows.append({**item,"source":relative,"bytes":path.stat().st_size,"name":path.name,"member":None})
    return rows
def stage_one():
    rows=records("step1")
    inventory={"original":rows,"members":[],"isolated":rows,"disk":"User-supplied prepared files","readonly_inputs":True}
    (ROOT/"01_audit/file_inventory.json").write_text(json.dumps(inventory,indent=2)+"\n")
    return inventory
def stage_two():
    rows=records("step2")
    (ROOT/"01_audit/step2_raw_sources.json").write_text(json.dumps(rows,indent=2)+"\n")
