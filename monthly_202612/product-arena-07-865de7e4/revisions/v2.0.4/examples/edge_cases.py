"""Synthetic, isolated projects for the static lint CLI."""
from pathlib import Path
import subprocess,sys,json,tempfile
root=Path(__file__).resolve().parents[1]
cases=[
('valid',r'\cite{A}\bibliography{main}',set()),
('unloaded',r'\cite{B}\bibliography{main}',{'cite_key_missing_in_bib'}),
('absent',r'\cite{A}',{'no_bibliography'}),
('biblatex',r'\cite{B}\addbibresource[location=local]{b.bib}',set()),
('biblatex_missing',r'\cite{B}\addbibresource{ghost.bib}',{'missing_bib_file','no_bibliography'}),
('two',r'\cite{A,B}\bibliography{main,b}',set()),
('duplicate',r'\cite{A}\bibliography{main,copy}',{'duplicate_bib_key'}),
('inline',r'\verb|\cite{ghost}|',set()),
('sample',r'\begin{verbatim}\input{ghost}\cite{ghost}\end{verbatim}',set()),
('multi_ref',r'\label{x}\label{y}\cref{x,y}',set()),
('missing_ref',r'\label{x}\cref{x,y}',{'ref_without_label'}),
('extension',r'\includegraphics{fig.pdf}',set()),
('inline_bib',r'\cite{A}\begin{thebibliography}{9}\bibitem{A}Example.\end{thebibliography}',set())]
failed=[]
for name,body,expected in cases:
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)
  (p/'article.tex').write_text('\\documentclass{article}\n\\begin{document}\n'+body+'\n\\end{document}\n')
  for k,v in [('main','A'),('copy','A'),('b','B')]:
   (p/(k+'.bib')).write_text('@article{'+v+', title={Demo}}')
  (p/'fig.pdf').touch() # file-presence check only
  args=[sys.executable,str(root/'scripts/tex_lint.py'),'--project',td,'--out',str(p/'out.json')]
  proc=subprocess.run(args,capture_output=True,timeout=20)
  out=json.loads((p/'out.json').read_text())
  got={x['type'] for x in out['errors']+out['warnings'] if not x['type'].startswith(('missing_title','missing_author','missing_keywords','missing_abstract'))}
  if got!=expected or proc.returncode!=int(bool(out['errors'])) or (name=='missing_ref' and not any('{y}' in x['message'] for x in out['errors']+out['warnings'])):
   failed.append(name)
print(len(cases)-len(failed), '/', len(cases), failed)
sys.exit(bool(failed))
