import os,sys,tempfile,csv,statistics
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"))
import run_case as m
from sklearn.datasets import load_iris
data=load_iris()
checks=[]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp)
 for suffix,sep,scale in [(".csv",",",False),(".tsv","\t",True)]:
  p=d/("iris"+suffix)
  features=["a","b","c","d"]
  with p.open("w",newline="") as f:
   w=csv.writer(f,delimiter=sep);w.writerow(features+["species"])
   for row,label in zip(data.data,data.target):w.writerow([*row,label])
  files=[dict(path=str(p),abs=str(p),suffix=suffix)]
  plan=dict(features=features,label="species",models=[dict(name="knn"),dict(name="logistic",params={"max_iter":1000})],seeds=[17,23,29,31,41],test_size=0.2,standardize=scale)
  r=m.classification_run(files,{"classification":plan},d,d)
  runs=r.get("run_details",[])
  checks.extend([r.get("status")=="ok",r.get("plan",{}).get("standardize")==scale,len(runs)==10])
  checks.append(bool(runs) and all(sum(v["train_class_counts"].values())==120 and sum(v["test_class_counts"].values())==30 and not any(v["train_missing_by_feature"].values()) for v in runs))
  pairs=list(zip(runs[::2],runs[1::2]))
  checks.append(len(pairs)==5 and all(a["test_rows"]==b["test_rows"] and a["train_rows"]==b["train_rows"] and not set(a["test_rows"])&set(a["train_rows"]) for a,b in pairs))
  diffs=[a["accuracy"]-b["accuracy"] for a,b in pairs]
  s=r.get("paired_comparison",{})
  checks.append(len(diffs)==5 and abs(statistics.mean(diffs)-s["mean_difference"])<1e-10 and abs(statistics.stdev(diffs)-s["sd_ddof1"])<1e-10)
  for bad in [dict(test_size=0),dict(standardize="false"),dict(seeds=[])]:
   result=m.classification_run(files,{"classification":dict(plan,**bad)},d,d)
   checks.append(result["status"]=="partial" and not result.get("runs"))
print(sum(checks),len(checks),[i for i,v in enumerate(checks) if not v]);assert all(checks)
