"""Isolated CLI audit of a changed answer, evidence card, input file and output directory."""
import json,os,subprocess,sys,tempfile
from pathlib import Path
root=Path(os.environ.get("SKILL_ROOT",Path(__file__).resolve().parents[1])).resolve()
results=[]
with tempfile.TemporaryDirectory() as tmp:
 base=Path(tmp);work=base/"work";mat=base/"mat";mat.mkdir();work.mkdir()
 def run(*args,script="kernel.py"):
    return subprocess.run([sys.executable,"-B",root/"scripts"/script,*args],cwd=base,capture_output=True,timeout=20)
 def save(file,obj):file.write_text(json.dumps(obj),encoding="utf8")
 def load(file):return json.loads(file.read_text(encoding="utf8"))
 source="Trial X voltage increased to 4 mV."
 save(base/"case.json",dict(case_id="synth",question="Which result?",materials=["mat"],output_contract=["answer","evidence"]))
 (mat/"notes.md").write_text(source+"\nTrial Y voltage decreased to 6 mV.\n")
 assert run("init","--case",base/"case.json","--out",work).returncode==0
 assert run("index","--materials",mat,"--out",work).returncode==0
 corpus=(work/"corpus.txt").read_text()
 for mode in ["normal","annotated","missing_check","missing_claims","no_verdict","stale_answer","wrong_card","wrong_claim","stale_corpus","mismatched_md","reused_out","not_covered","missing_log","new_fact","nonempty_hits","post_edit","post_audit","post_card","post_deleted_log"]:
    out=base/mode;out.mkdir()
    (work/"corpus.txt").write_text(corpus)
    zero=mode in {"not_covered","missing_log","new_fact","nonempty_hits","post_deleted_log"}
    answer="not covered: no matching voltage record" if zero and mode!="new_fact" else source
    evidence=[] if zero else [dict(claim=source,subject="Trial X",metric="voltage",evidence_schema_version=2,source_path="notes.md",locator="L1",quote=source)]
    save(work/"quotes.json",evidence)
    qc=work/"quote_check.json";cl=work/"claims.json"
    assert run("--evidence",work/"quotes.json","--corpus",work/"corpus.txt","--out",qc,script="quote_check.py").returncode==0
    (work/"answer.txt").write_text(answer)
    assert run("verify","--text",work/"answer.txt","--evidence-dir",work,"--out",work).returncode==0
    log=work/"search_log.json"
    save(log,[dict(query="missing",facet="voltage",empty=zero and mode!="nonempty_hits")])
    if mode=="missing_log":log.unlink()
    if mode=="missing_check":qc.unlink()
    if mode=="missing_claims":cl.unlink()
    if mode=="no_verdict":save(cl,{})
    if mode=="stale_corpus":(work/"corpus.txt").write_text("new version")
    if mode=="stale_answer":answer=source.replace("4","6")
    if mode=="wrong_card":evidence[0]["locator"]="L2"
    if mode=="wrong_claim":evidence[0]["claim"]=source.replace("increased","decreased")
    if mode=="annotated":answer+=" [D03 · v2 · L1]"
    if mode=="reused_out":(out/"answer.md").write_text("Old draft")
    draft=dict(status="ok",fields=dict(answer=answer,evidence=evidence))
    if mode=="mismatched_md":draft["artifacts"]={"answer.md":"Different answer"}
    save(work/"draft.json",draft)
    emit=run("emit",*(() if mode=="normal" else ("--work-dir",work)),"--draft",work/"draft.json","--contract-dir",work,"--out",out)
    result=load(out/"result.json")
    if mode=="post_edit":(out/"answer.md").write_text("Other answer")
    if mode=="post_audit":save(out/"claims.json",{"verdict":"review"})
    if mode=="post_deleted_log":(out/"search_log.json").unlink(missing_ok=True)
    if mode=="post_card":
        result["evidence"][0]["source_path"]="other.md"
        save(out/"result.json",result)
    check=run("check","--out",out,"--contract-dir",work)
    if mode.startswith("post_"):ok=check.returncode==1 and emit.returncode==0
    elif mode in {"normal","annotated","reused_out","not_covered"}:
        ok=emit.returncode==check.returncode==0 and result["status"]=="ok" and (out/"answer.md").read_text().strip()==answer
    else:ok=emit.returncode!=0 and result["status"]=="partial" and bool(result["limits"])
    results.append((mode,ok))
failed=[k for k,v in results if not v];print(len(results)-len(failed),len(results),failed);sys.exit(bool(failed))
