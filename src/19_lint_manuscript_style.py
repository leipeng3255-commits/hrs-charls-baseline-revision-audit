"""Check the published text, supplement and visible figure labels as independent reading units."""
import step8_citations as refstyle
import json
import re
from pathlib import Path
from zipfile import ZipFile
from lxml import etree
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
MS = ROOT / "manuscript"
OUT = ROOT / "02_outputs"
BLOCK = r"unity|predicates?|GATEWAY-PROSPECT|disputers|intake|provenance|terminal (?:official|median)|revision ledger|interview-era|anchors?|bracketed|indeterminate|defensible|adjudicat(?:ed|ion)|bmi_v2|self_health_v2|CSdeath_(?:PE|Cox)|CSevent_(?:PE|Cox)"
DEFENSIVE = r"cannot be added|do(?:es)? not measure diagnostic accuracy|not a decomposition|rather than a decomposition of an individual coefficient|should not be interpreted as an intervention|concerns the archived release|matters when comparing a large point estimate|clearer than a universal claim|does not yield a disease-specific correction factor"
FULL = {
    "HRS":"Health and Retirement Study", "CHARLS":"China Health and Retirement Longitudinal Study",
    "HR":"hazard ratio", "RHR":"ratio of hazard ratios", "sHR":"subdistribution hazard ratio",
    "R-sHR":"ratio of subdistribution hazard ratios","CI":"confidence intervals?",
    "STROBE":"Strengthening the Reporting of Observational Studies in Epidemiology",
    "RECORD":"Reporting of Studies Conducted Using Observational Routinely[- ]Collected Health Data",
    "CES-D":"Center for Epidemiologic Studies Depression Scale","ADL":"activities of daily living",
    "IADL":"instrumental activities of daily living","FI":"frailty index","IQR":"interquartile range",
    "ELSA":"English Longitudinal Study of Ageing","SHARE":"Survey of Health, Ageing and Retirement in Europe",
    "MHAS":"Mexican Health and Aging Study","KLoSA":"Korean Longitudinal Study of Ageing",
    "AI":"artificial intelligence","SE":"standard errors?","SD":"standard deviations?",
    "DGM":"data[- ]generating mechanisms?", "US":"United States", "NIA":"National Institute on Aging"
}
TOKENS = re.compile(r"(?<![\w-])("+"|".join(sorted(FULL,key=len,reverse=True))+r")s?(?!\w)")
def office_text(path):
    with ZipFile(path) as z:
        if path.suffix==".docx":
            root=etree.fromstring(z.read("word/document.xml"))
            return "\n".join("".join(p.xpath('.//*[local-name()="t"]/text()')) for p in root.xpath('//*[local-name()="p"]'))
        names=[n for n in z.namelist() if n=="xl/sharedStrings.xml" or re.fullmatch(r"xl/worksheets/sheet\d+\.xml",n)]
        return "\n".join(t for n in names for t in etree.fromstring(z.read(n)).xpath('//*[local-name()="t"]/text()'))

def supplement_labels(path):
    expected={"Education","Married or partnered","Race/ethnicity","Household registration (hukou)",
              "Ever smoked","Ever drank alcohol","Body mass index","Self-rated health",
              "Standardized cognition score","Proxy interview at baseline"}
    engines={"S2 bootstrap":{"Cox","Fine–Gray","Piecewise exponential"},
             "S3 estimates":{"Cox","Midpoint Cox","Piecewise exponential"},
             "S4 estimates":{"Cause-specific incident event","Cause-specific death","Fine–Gray"}}
    wb=load_workbook(path,read_only=True,data_only=True)
    try:
        rows=list(wb["S2 convergence"].values)
        assert {r[1] for r in rows if r[1] not in (None,"Variable")}==expected
        note="pmm, predictive mean matching; logreg, logistic regression; polyreg, polytomous logistic regression"
        assert any(note in str(row[0]) for row in rows)
        for sheet,labels in engines.items():
            rows=iter(wb[sheet].values)
            column="Engine" if sheet=="S2 bootstrap" else "Estimator"
            header=next(row for row in rows if column in row)
            idx=header.index(column)
            assert {r[idx] for r in rows if r[idx]}==labels,sheet
        word=office_text(path.with_suffix(".docx"))
        assert all(label in word for label in set.union(expected,*engines.values())) and note in word
        assert not re.search(r"\b(?:Nref|events_ref|midCox|FG|PE)\b",word)
        return {"status":"PASS","readable_covariates":len(expected),"model_label_sheets":list(engines),"imputation_note":"verified in Word and Excel"}
    finally:wb.close()

def main():
    problems=[]
    checked={}
    def fail(group,unit,term):
        problems.append({"check":group,"unit":unit,"term":term})
    def inspect_unit(name,value,required=()):
        value=re.sub(r"\[[A-Z_0-9]+\]","",value)
        seen=set()
        for match in TOKENS.finditer(value):
            token=match[1]
            if token in seen:continue
            seen.add(token)
            if not re.search(FULL[token]+r"\s*\(\s*$",value[:match.start()],re.I):
                fail("abbreviation",name,token)
        for token in set(required)-seen:fail("abbreviation",name,token)
        checked[name]=sorted(seen)
    files=[MS/(n+".md") for n in ["Manuscript_Main_IJE","Manuscript_Expanded_Review","Box1_checklist","Gateway_Dissemination_Bug_Note"]]
    letters=sorted((MS/"cover_letters").glob("Cover_Letter_*.docx"))
    supp=sorted((OUT/"tables_publication").glob("Supplementary_Tables_S1_to_S8.*"))
    assert len(letters)==3 and {p.suffix for p in supp}=={".xlsx",".docx"}
    figures={}
    for path in (OUT/"figures").glob("Figure*.svg"):
        key=re.match(r"Figure(S?\d+)_",path.name)[1]
        labels=" ".join("".join(n.itertext()) for n in etree.parse(str(path)).xpath('//*[local-name()="text"]'))
        figures[key]={m[1] for m in TOKENS.finditer(labels)}
    assert set(figures)=={"1","2","3","4","S1","S2"}
    files.append(MS/"STROBE_RECORD_Checklist.docx")
    meta=json.loads((ROOT/"config/manuscript_meta.json").read_text())
    citation_keys={row.split("\t")[0] for row in (ROOT/"config/manuscript_templates/references.tsv").read_text().splitlines()}
    doi_slots=set(re.findall(r"\[([^\[\]\n]+)\]",meta["code_availability"]))
    contact_blanks=[a["given"]+" "+a["family"] for a in meta["authors"] if a.get("email")==""]

    def check_slots(text,unit,allowed):
        brackets=set(re.findall(r"\[([^\[\]\n]+)\]",text))
        residue=re.sub(r"\[[^\[\]\n]+\]","",text)
        for value in brackets-allowed:fail("placeholder",unit,value)
        if "[" in residue or "]" in residue:fail("placeholder",unit,"unpaired bracket")
        assert allowed<=brackets,(unit,allowed-brackets)

    for path in files+letters+supp:
        name=path.name
        s=path.read_text() if path.suffix==".md" else office_text(path)
        # Preserve the published title of the cited Cigolle paper.
        scan=s.replace("Developing an Adjudication Method for the Health and Retirement Study","Developing a Method for the Health and Retirement Study")
        for label,pattern in [("prohibited",BLOCK),("defensive",DEFENSIVE)]:
            for m in re.finditer(r"\b(?:"+pattern+r")\b",scan,re.I):fail(label,name,m[0])
        if name.startswith("Box1"):
            assert s.splitlines()[0]=="# Box 1. Practical checklist for prospective analyses of harmonized aging cohorts"
            inspect_unit(name,s)
        if path in letters:
            assert s.count(meta["ethics"])==1,name
            check_slots(s,name,set())
        if name.startswith("Gateway_Dissemination"):check_slots(s,name,set())
        if not name.startswith("Manuscript"):continue
        word=office_text(path.with_suffix(".docx"))
        for label in ("Ethics","Acknowledgments"):
            paragraph=meta[label.lower()]
            for value in (s,word):
                assert value.splitlines().count(label+": "+paragraph)==1,(name,label)
            inspect_unit(name+"/"+label,paragraph,["HRS","CHARLS","NIA"] if label=="Acknowledgments" else [])
        for unit,value in [(name,s),(path.with_suffix(".docx").name,word)]:
            check_slots(value,unit,doi_slots)
        ordered,groups=refstyle.validate(path.with_suffix(".docx"),s,refstyle.records())
        assert set(ordered)==citation_keys
        def region(a,b):return s.split("\n## "+a,1)[1].split("\n## "+b,1)[0]
        abstract=region("Abstract","Key Messages").split("Keywords:")[0]
        body=region("Introduction","Declaration")
        inspect_unit(name+"/Abstract",abstract,["HRS","CHARLS","HR","RHR","CI","sHR"])
        inspect_unit(name+"/Main",body,[t for t in FULL if t not in ("AI","DGM","SD","IQR","SE","NIA")])
        inspect_unit(name+"/Declaration",region("Declaration","Box 1"),["AI"])
        inspect_unit(name+"/Key Messages",region("Key Messages","Introduction"))
        inspect_unit(name+"/Box",region("Box 1","Figure legends"))
        for unit in (abstract,body):
            for term,direction in [("backfill","no” to “yes"),("denial","yes” to “no")]:
                m=re.search(r"\b"+term+r"\b",unit,re.I)
                if not m or not unit[:m.start()].lower().endswith("changing an initial “"+direction+"” ("):
                    fail("direction",name,term)
        legends=region("Figure legends","References")
        chunks=re.split(r"(?m)^### Figure (S?\d+)\.",legends)
        assert set(chunks[1::2])==set(figures)
        for key,legend in zip(chunks[1::2],chunks[2::2]):inspect_unit(name+"/Figure "+key,legend,figures[key])
        paras=[p.strip() for p in body.split("\n## Discussion")[-1].strip().split("\n\n") if p.strip()]
        assert paras[-2].startswith("Limitations.") and body.count("Limitations.")==1
        assert not re.search(r"(?m)^(?:#{1,3} [^\n]+|[^.\n]{2,90})\?\s*$",body)
    record={"status":"FAIL" if problems else "PASS","files":[p.name for p in files+letters+supp],
            "supplement_labels":supplement_labels(next(p for p in supp if p.suffix==".xlsx")),"independent_units":checked,"remaining_fields":{"blank_corresponding_emails":contact_blanks,"zenodo_doi":sorted(doi_slots),"unresolved_citation_keys":[],"verified_references":len(citation_keys)},"counts":{k:sum(i["check"]==k for i in problems) for k in ["prohibited","abbreviation","defensive","direction","placeholder"]},"violations":problems}
    (ROOT/"01_audit/step7_style_and_abbr_lint.json").write_text(json.dumps(record,indent=2)+"\n")
    print(record["status"],record["counts"],problems[:30],flush=True)
    if problems:raise SystemExit(1)
if __name__=="__main__":main()
