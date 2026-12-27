import sys,os,tempfile,json,subprocess
from pathlib import Path
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as t:
 d=Path(t);out=d/"result"
 data=[(a,b) for a,b in [("N/A","Cu"),("unknown","Fe"),("-","Zn"),("A","未知"),("B","--"),("C","Na"),("0","Li")] for _ in range(2)]
 case=dict(case_id="repeats",fields=[dict(name="capacity",value_from="raw",unit_from="u",unit="mAh/g")],key_fields=["material"],rows=[dict(material=m,source_id=s,row_id=str(i),raw="1",u="mAh/g") for i,(s,m) in enumerate(data)])
 (d/"case.json").write_text(json.dumps(case))
 a=subprocess.run([sys.executable,root/"scripts/main.py",d,out],capture_output=True)
 rows=json.loads((out/"clean_table.json").read_text())["rows"]
 checks=[r.get("duplicate_of")==({11:"10",13:"12"}.get(i)) for i,r in enumerate(rows)]
 print(sum(checks),len(checks));assert len(rows)==14 and all(checks)
