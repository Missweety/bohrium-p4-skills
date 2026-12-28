from pathlib import Path
import os,sys,tempfile
sys.path.insert(0,str(Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"))
import run_case as m
checks=[]
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/"curve.csv"
 def run(col,group=None):
  p.write_text(col+",displacement,force\n1,0,0\n1,1,1\n1,2,2\n2,0,8\n2,1,4\n2,2,0\n1,3,\n3,0,1\n")
  return m.analyze_csv(p,dict(group_column=group) if group else {},3.5)
 for col,group in [("specimen_id",None),("试样编号",None),("batch","batch")]:
  a=run(col,group);t=a["traces"]
  checks.extend([a["group_column"]==col,len(t)==2,[r["direction"] for r in t]==["increasing","decreasing"],t[0].get("missing_rows")==[8],a.get("short_groups")=={"3":1},[r["peak_row"] for r in t]==[4,5]])
 for g in ("unknown","force"):
  try:run("batch",g);checks.append(False)
  except ValueError:checks.append(True)
 flags=[dict(index=i,row=i+2,x=i,y=i+1,local_median=i+2,residual=v,robust_z=v) for i,v in enumerate([1,8,2])]
 seg=m.compress_flags(flags)[0]
 checks.extend([seg.get("row_start")==2,seg["row_end"]==4,seg["row"]==3,seg["x"]==1,seg["local_median"]==3,seg["points"]==3])
 checks.extend([m.auc_norm([0,2,1],[0,2,1]) is None,m.auc_norm([2,1,0],[2,1,0])==1,m.auc_norm([0,1,2],[0,1,2])==1])
print(sum(checks),len(checks),[i for i,v in enumerate(checks) if not v]);assert all(checks)
