import sys,os,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"))
import run_case as m
import openpyxl
with tempfile.TemporaryDirectory() as t:
 p=Path(t)/"example.xlsx";w=openpyxl.Workbook();s=w.active
 s["A1"]="values"
 for n in range(2,15):s.cell(n,1,n);s.cell(n,2,"=A%d*2"%n)
 s["C2"]="=example";s["C2"].data_type="s"
 s["AP501"]="=2*3"
 w.create_sheet("second")["B600"]="=3+4"
 w.create_sheet("wide")["ANZ1"]="untested"
 w.save(p);w.close();r=m.workbook_analysis(p);a,b,c=r["sheets"]
 checks=[r["formula_cells"]==15,r["formulas_without_cached_value"]==15,a["formulas_found"]==14,len(a["formula_samples"])==10,a.get("missing_cache")==14,b["formulas_found"]==1,c.get("truncated") is True,r["status"]=="partial",a["numeric_summaries"][0]["n"]==13,a["numeric_summaries"][0]["mean"]==8]
 print(sum(checks),len(checks),[i for i,v in enumerate(checks) if not v]);assert all(checks)
