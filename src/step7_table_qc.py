"""Fingerprint numeric cells at their original row and column in both formats."""
from pathlib import Path
from zipfile import ZipFile
import hashlib,json,re
from lxml import etree as ET
from openpyxl import load_workbook
def numeric_snapshot(folder):
    result={}
    def record(key,rows):
        h=hashlib.sha256();count=0
        for i,row in enumerate(rows):
            for j,v in enumerate(row):
                if isinstance(v,(float,int)) or (isinstance(v,str) and re.fullmatch(r'(?:P [=<] )?[-+−\d][-\d.,/\[\] ()%–+eE−]*|Infinity|—†?',v)):
                    h.update(json.dumps([i,j,v],ensure_ascii=True).encode()+b'\n');count+=1
        result[key]={'cells':count,'sha256':h.hexdigest()}
    files=sorted(folder.glob('Supplementary_Tables*.xlsx'))
    assert len(files)==1
    wb=load_workbook(files[0],read_only=True,data_only=True)
    for sheet in wb:record('Excel/'+sheet.title,sheet.values)
    wb.close()
    ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    with ZipFile(files[0].with_suffix('.docx')) as z:
        xml=ET.fromstring(z.read('word/document.xml'))
        for i,tab in enumerate(xml.findall('.//w:tbl',ns)):
            record('Word/table'+str(i+1),([ ''.join(c.itertext(tag='{'+ns['w']+'}t')) for c in r.findall('w:tc',ns)] for r in tab.findall('w:tr',ns)))
    assert all(sum(v['cells'] for k,v in result.items() if k.startswith(t))>10000 for t in ['Word','Excel'])
    return result
