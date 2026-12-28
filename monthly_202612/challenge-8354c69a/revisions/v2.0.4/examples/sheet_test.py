import sys,os,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"))
import run_case as m
import openpyxl
with tempfile.TemporaryDirectory() as t:
 p=Path(t)/"example.xlsx";w=openpyxl.Workbook();s=w.active
 s["A1"]="电压 (V)"
 for v in (1,2,3,True,"=SUM(A2:A4)"):s.append([v])
 w.create_sheet("backup").sheet_state="hidden"
 w.save(p);w.close();a,b=m.workbook_analysis(p)["sheets"];c=a["numeric_summaries"][0]
 checks=[a.get("sheet_state")=="visible",b.get("sheet_state")=="hidden",c.get("header")=="电压 (V)",c["n"]==3,c["mean"]==2]
 print(sum(checks),len(checks));assert all(checks)
