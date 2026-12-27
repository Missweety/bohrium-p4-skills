import sys,os,tempfile,json,subprocess
from pathlib import Path
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as t:
 d=Path(t);out=d/"result"
 data=[("A","1","mAh/g"),("A","1","mAh/g"),("A","1","mAh/g"),("B","1","mAh/g"),("B","1","mAh/g"),("A","1 mAh/g","mAh/g"),("Z","5","nonsense"),("Z","5","nonsense"),("D","1 mAh/g","kg"),("D","1 mAh/g","kg")]
 case=dict(case_id="repeats",fields=[dict(name="capacity",value_from="raw",unit_from="u",unit="mAh/g")],key_fields=["material"],rows=[dict(material=s,source_id=s,row_id=str(i),raw=v,u=u) for i,(s,v,u) in enumerate(data)])
 (d/"case.json").write_text(json.dumps(case))
 a=subprocess.run([sys.executable,root/"scripts/main.py",d,out],capture_output=True)
 rows=json.loads((out/"clean_table.json").read_text())["rows"]
 checks=[r.get("duplicate_of")==v for r,v in zip(rows,[None,"0","0",None,"3","0",None,None,None,None])]
 checks.append(rows[0].get("merged_row_ids")==["1","2","5"])
 print(sum(checks),len(checks),[i for i,v in enumerate(checks) if not v]);assert len(rows)==10 and all(checks)
