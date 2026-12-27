import os,sys,tempfile,json,subprocess
from pathlib import Path
root=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    corpus={"release/a.md":"Response was 4 mV.","archive/release/a.md":"Response was 5 mV.",".old.md":"Response was 7 mV.","notes.md":"Response was 6 mV."}
    (p/"corpus").write_text("".join("===== FILE: "+k+" =====\n"+v+"\n" for k,v in corpus.items()))
    cases=[("release/a.md",4,True),("./release/a.md",4,True),("release/a.md",5,False),("archive/release/a.md",5,True),("a.md",5,False),("a.md",4,False),("old.md",7,False),(".old.md",7,True),("../notes.md",6,False),("notes.md",6,True),("/notes.md",6,False),("release\\a.md",4,True)]
    (p/"ev").write_text(json.dumps([dict(source_path=k,locator="L1",quote=f"Response was {n} mV.") for k,n,_ in cases]))
    subprocess.run([sys.executable,root/"scripts/quote_check.py","--corpus",p/"corpus","--evidence",p/"ev","--out",p/"out"],capture_output=True)
    results=json.loads((p/"out").read_text())["results"]
    checks=[(r["status"]=="ok")==ok for r,(_,_,ok) in zip(results,cases)]
    print(sum(checks),len(cases))
    assert len(results)==len(cases) and all(checks)
