import os,sys,tempfile,json,subprocess
from pathlib import Path
root=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
ok=[]
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)
 (p/'files').write_text('{"files_readable":2}')
 for mode in ["support","mixed","refute","unknown","other_topic","hidden","english","english_ok","weak","shared"]:
  rows=[dict(id="E01",subq="Q1",source_path="a.md",stance="support",grade="A",admissible=True),
        dict(id="E02",subq="Q1",source_path="b.md",stance="support",grade="B",admissible=True)]
  log=[dict(query="optics",subq="Q2",empty=True,hits=0)]
  if mode in ["mixed","refute","unknown"]:rows[1]["stance"]=mode
  if mode in ["hidden","other_topic"]:rows.append(dict(id="E03",subq="Q1" if mode=="hidden" else "Q3",stance="refute",grade="A",source_path="c.md",admissible=True))
  if mode=="shared":
   for r in rows:r["study_id"]="S1"
  if mode in ["weak","english"]:rows[1]["stance"]="mixed"
  sentence=("Results consistently show a difference" if mode.startswith("english") else "结果存在分歧" if mode=="weak" else "结果一致表明存在差异")+" [E01,E02]。"
  expected=mode in ("support","other_topic","weak","english_ok")
  body=['范围','Q1','[E01,E02]',sentence,'E01 E02 E03' if len(rows)==3 else 'E01 E02','Q20 零命中' if mode=='wrong_subq' else 'Q2 零命中','复核','仅限输入材料']
  (p/'report').write_text('\n'.join('## '+title+'\n'+text+'\n' for title,text in zip(['研究问题','拆解','证据矩阵','综合结论','冲突','研究空白','待验证','限制'],body)))
  (p/'rank').write_text(json.dumps(dict(ranked=rows,gaps=['Q2'],conflicts=[])))
  (p/'log').write_text(json.dumps(log))
  a=subprocess.run([sys.executable,root/'scripts/report_audit.py','--strict','--report',p/'report','--rank',p/'rank','--search-log',p/'log','--evidence',p/'files','--out',p/'out'],capture_output=True)
  ok.append((a.returncode==0)==expected)
print(sum(ok),len(ok),[i for i,v in enumerate(ok) if not v]);assert all(ok)
