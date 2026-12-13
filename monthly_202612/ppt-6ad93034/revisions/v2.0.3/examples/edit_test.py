from pathlib import Path
import json,sys,subprocess,tempfile,hashlib
from pptx import Presentation
from pptx.util import Inches
from selftest import PAPER
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as temp:
 d=Path(temp);src=d/'input';src.mkdir()
 (src/'paper.md').write_text(PAPER)
 (src/'task.md').write_text('请用论文起草组会幻灯片，保留起始稿中的标识。')
 def run(name,**extra):
    case=dict(case_id='synthetic-edit',materials=['paper.md'],max_slides=12,output_contract={'required':['status','sources']},**extra)
    (src/'case.json').write_text(json.dumps(case))
    out=d/name
    subprocess.run([sys.executable,root/'scripts/run_case.py','--input',src,'--output',out,'--work',d/(name+'-work')],capture_output=True,check=True,timeout=90)
    return out,json.loads((out/'result.json').read_text())
 base,res=run('new')
 n=len(Presentation(base/'deck.pptx').slides)
 assert n>1
 starter=Presentation()
 for i in range(n):
    slide=starter.slides.add_slide(starter.slide_layouts[1])
    slide.shapes.title.text='OLD'
    slide.shapes.add_textbox(Inches(.4),Inches(7),Inches(3),Inches(.3)).text='KEEP-%d'%i
    slide.notes_slide.notes_text_frame.text='NOTE-%d'%i
 path=src/'starter.pptx';starter.save(path);original=path.read_bytes()
 out,result=run('edit',starting_deck=path.name)
 deck=Presentation(out/'deck.pptx')
 assert len(deck.slides)==n and path.read_bytes()==original
 lane=json.loads((out/'lane_slides.json').read_text())
 for i,slide in enumerate(deck.slides):
    assert slide.shapes.title.text!='OLD'
    assert any(s.has_text_frame and s.text=='KEEP-%d'%i for s in slide.shapes)
    notes=slide.notes_slide.notes_text_frame.text
    assert 'NOTE-%d'%i in notes
    assert all(ev['quote'] in notes for ev in lane['slides'][i]['evidence'])
 assert (out/'deck.pdf').read_bytes().startswith(b'%PDF')
 assert len(list((out/'preview').glob('*.png')))==n
 invalid,r=run('missing',starting_deck='missing.pptx')
 assert r['status']!='success' and not (invalid/'deck.pptx').exists()
 print('PASS editable pages, notes, evidence, render, missing input:',n)
