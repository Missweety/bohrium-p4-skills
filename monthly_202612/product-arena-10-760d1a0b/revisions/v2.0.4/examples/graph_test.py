"""Test the published graph file independently from the inline summary."""
from pathlib import Path
import json,tempfile,sys,subprocess,copy
import selftest
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp)
 inp=selftest.build_positive(tmp)
 out=d/'output'
 subprocess.run([sys.executable,selftest.ENTRY,'--input',inp,'--output',out,'--work',d/'work'],capture_output=True,check=True)
 g=out/'knowledge_graph.json'
 result=out/'result.json'
 orig=json.loads(g.read_text())
 failed=[]
 for case in ['valid','order','duplicate_edge','empty_id','other_source','wrong_paragraph','reverse_self','wrong_edge_source','empty_graph','broken_graph']:
    obj=copy.deepcopy(orig)
    e=obj['edges'][0]
    n=obj['nodes'][0]
    if case=='order':obj['edges'].reverse()
    if case=='duplicate_edge':obj['edges'].append(e)
    if case=='empty_id':e['edge_id']=''
    if case=='other_source':n['source_id']='other'
    if case=='wrong_paragraph':n['paragraphs']=['missing']
    if case=='reverse_self':e['target']=e['source']
    if case=='wrong_edge_source':e['target']=next(x['node_id'] for x in obj['nodes'] if x['source_id']!=e['source_id'])
    if case=='empty_graph':obj['nodes']=[];obj['edges']=[]
    g.write_text('{' if case=='broken_graph' else json.dumps(obj))
    proc=subprocess.run([sys.executable,root/'scripts/audit_result.py','--graph',g,'--result',result,'--input',inp,'--out',d/'report'],capture_output=True)
    report=json.loads((d/'report').read_text())
    ok=case in ['valid','order']
    if proc.returncode!=int(not ok) or report['pass']!=ok or bool(report['errors'])==ok:failed.append(case)
 print(10-len(failed),'/ 10 failed:',failed)
 sys.exit(int(bool(failed)))
