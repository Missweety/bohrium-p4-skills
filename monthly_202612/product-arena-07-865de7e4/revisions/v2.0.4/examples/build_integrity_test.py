#!/usr/bin/env python3
"""Same-input lint severity and real-process fake-engine build integrity tests."""
from pathlib import Path
import argparse,json,os,stat,subprocess as sp,sys,tempfile
ROOT=Path(__file__).resolve().parents[1]
LINT=[
 ('valid',r'A \cite{A}\bibliography{main}',True,''),
 ('missing_ref',r'\ref{ghost}',False,'ref_without_label'),
 ('missing_figure',r'\includegraphics{ghost.pdf}',False,'missing_figure'),
 ('cjk_without_support','中文正文',False,'cjk_without_ctex'),
 ('label_order',r'\begin{figure}\label{fig:x}\caption{X}\end{figure}',True,'label_before_caption'),
]
BUILD=['success','stale','log_error','invalid_pdf','rerun']
FAKE=r'''#!/usr/bin/env python3
import os,sys
if '--version' in sys.argv:
 print('pdflatex synthetic-test-engine 1.0');sys.exit(0)
job=os.path.splitext(os.path.basename(sys.argv[-1]))[0]
mode=os.environ.get('FAKE_TEX_MODE','success')
if mode!='stale':
 with open(job+'.pdf','wb') as f:f.write(b'%PDF-1.4\n% synthetic\n' if mode!='invalid_pdf' else b'not-a-pdf')
if mode=='log_error':
 open(job+'.log','w').write('! Undefined control sequence.\nl.1 \\bad\n')
elif mode=='rerun':
 open(job+'.log','w').write('LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.\n')
else:open(job+'.log','w').write('')
sys.exit(0)
'''

def run(skill,label,artifacts):
 details=[]
 for name,body,expected_ok,kind in LINT:
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);(p/'main.tex').write_text('\\documentclass{article}\n\\begin{document}\n'+body+'\n\\end{document}\n');(p/'main.bib').write_text('@article{A,title={Demo}}')
   proc=sp.run([sys.executable,'-B',skill/'scripts/tex_lint.py','--project',p,'--out',p/'lint.json'],capture_output=True,text=True,timeout=20)
   report=json.loads((p/'lint.json').read_text());types={x['type'] for x in report['errors']+report['warnings']}
   ok=(not report['errors'])==expected_ok and (not kind or kind in types)
   details.append({'case':name,'pass':ok,'errors':report['errors'],'warnings':report['warnings']})
 for mode in BUILD:
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);bin=p/'bin';bin.mkdir();exe=bin/'pdflatex';exe.write_text(FAKE);exe.chmod(exe.stat().st_mode|stat.S_IXUSR)
   (p/'main.tex').write_text('\\documentclass{article}\n\\begin{document}Demo\\end{document}\n');(p/'refs.bib').write_text('@article{A,title={Demo}}')
   if mode=='stale':(p/'main.pdf').write_bytes(b'%PDF-old\n')
   env=dict(os.environ,PATH=str(bin)+os.pathsep+os.environ.get('PATH',''),FAKE_TEX_MODE=mode,PYTHONDONTWRITEBYTECODE='1')
   proc=sp.run([sys.executable,'-B',skill/'scripts/build_tex.py','--tex',p/'main.tex','--engine','pdflatex','--max-passes','3','--out',p/'build.json'],capture_output=True,text=True,timeout=30,env=env)
   report=json.loads((p/'build.json').read_text())
   if mode=='success':ok=proc.returncode==0 and report['compiled'] and 'refs.bib' in (report.get('project_sha256') or {})
   elif mode=='stale':ok=proc.returncode!=0 and not report['compiled'] and any(e['type']=='stale_pdf' for e in report['errors'])
   elif mode=='log_error':ok=proc.returncode!=0 and not report['compiled'] and any(e['type']=='undefined_command' for e in report['errors'])
   elif mode=='invalid_pdf':ok=proc.returncode!=0 and not report['compiled'] and any(e['type']=='invalid_pdf' for e in report['errors'])
   else:ok=proc.returncode==0 and report['compiled'] and report['passes']==3
   details.append({'case':'build_'+mode,'pass':ok,'compiled':report.get('compiled'),'passes':report.get('passes'),'errors':report.get('errors')})
   dest=artifacts/label/('build_'+mode);dest.mkdir(parents=True,exist_ok=True);(dest/'build.json').write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf-8')
 failed=[d['case'] for d in details if not d['pass']];report={'label':label,'passed':len(details)-len(failed),'total':len(details),'failed':failed,'cases':details}
 artifacts.mkdir(parents=True,exist_ok=True);(artifacts/(label+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf-8');print(label,'%d/%d'%(report['passed'],report['total']),'failed:',failed);return int(bool(failed))
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--skill-dir',type=Path,default=ROOT);ap.add_argument('--label',default='candidate');ap.add_argument('--artifacts',type=Path,default=ROOT/'artifacts/build_integrity');a=ap.parse_args();raise SystemExit(run(a.skill_dir.resolve(),a.label,a.artifacts.resolve()))
