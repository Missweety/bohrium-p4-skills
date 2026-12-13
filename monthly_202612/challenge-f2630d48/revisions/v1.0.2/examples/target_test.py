from pathlib import Path
import json,tempfile,subprocess,sys,xml.etree.ElementTree as ET,copy
def run(root,artifact_dir):
    pos=root/'examples/positive'
    base=json.loads((pos/'case.json').read_text())
    svg=(pos/'figure.svg.txt').read_text()
    checks=[]
    for name in ('normal','distinct','same_as_new','wrong_find','dup_action','same_node','dup_xml','unnamed_dup','blank_en','swap'):
        task=copy.deepcopy(base)
        text=svg.replace('<text x="210"', '<text id="L1" x="210"')
        labs=task['labels']
        if name=='distinct':text=text.replace('</svg>','<text x="415" y="320" id="keep">Nucleas</text></svg>')
        if name=='same_as_new':text=text.replace('</svg>','<text x="415" y="320" id="keep">Nucleus</text></svg>')
        if name=='wrong_find':labs[0]['find']='Completely different label'
        if name=='dup_action':labs[1]['id']=labs[0]['id']='newID'
        if name=='same_node':labs.append(dict(labs[0],id='other'))
        if name=='dup_xml':text=text.replace('<text x="540"', '<text id="L1" x="540"')
        if name=='unnamed_dup':text=text.replace('id="L1"','').replace('</svg>','<text x="415" y="320">Nucleas</text></svg>')
        if name=='blank_en':labs[1]['text']['en']='  '
        if name=='swap':
            task['language_mode']='en'
            labs[0]['text']['en'],labs[1]['text']['en']=labs[1]['find'],labs[0]['find']
        with tempfile.TemporaryDirectory() as d:
            d=Path(d)
            out=d/'out'
            (d/'case.json').write_text(json.dumps(task))
            (d/'figure.svg').write_text(text)
            p=subprocess.run([sys.executable,str(root/'scripts/main.py'),'--case',str(d),'--out',str(out)],capture_output=True,text=True,timeout=40)
            r=json.loads((out/'result.json').read_text()) if (out/'result.json').exists() else {}
            f=out/'figure.svg'
            if name in ['normal','distinct','same_as_new','swap']:
                ok=p.returncode==0 and r.get('status')=='success' and f.exists() and (out/'preview.png').is_file() and (out/'label_audit.json').is_file()
                if f.exists():
                    nodes=list(ET.parse(f).iter())
                    def text_of(x):return ''.join(x.itertext())
                    if name in ('distinct','same_as_new'):
                        ok &= [(e.get('x'),e.get('y'),text_of(e)) for e in nodes if e.get('id')=='keep']==[('415','320','Nucleas' if name=='distinct' else 'Nucleus')]
                    if name=='swap':
                        ok &= all(''.join(text_of(e) for e in nodes if e.get('data-label-id')==x['id'])==x['text']['en'] for x in labs[:2])
                    ok &= all(x.get('pass') for x in r.get('checks',[]))
            else:
                code={'wrong_find':'label_source_mismatch','dup_action':'label_id_duplicate','same_node':'target_reused','dup_xml':'label_ambiguous','unnamed_dup':'label_ambiguous','blank_en':'label_text_missing'}[name]
                ok=p.returncode==2 and r.get('status')=='blocked' and not f.exists() and not r.get('outputs') and (r.get('reason') or {}).get('code')==code
            checks.append(dict(name=name,ok=bool(ok),status=r.get('status'),reason=(r.get('reason') or {}).get('code'),failed=[q.get('id') for q in r.get('checks',[]) if not q.get('pass')]))
    if artifact_dir:(artifact_dir/(root.name+'.json')).write_text(json.dumps(checks,indent=2))
    print(sum(x['ok'] for x in checks),'/',len(checks))
    for x in checks:
        if not x['ok']:print(x)
    return all(x['ok'] for x in checks)
if __name__=='__main__':
    sys.exit(0 if run(Path(__file__).resolve().parents[1],None) else 1)
