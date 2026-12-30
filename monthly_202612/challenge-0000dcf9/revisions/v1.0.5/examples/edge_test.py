import os,sys,json
from pathlib import Path
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
import spec,pixels
from PIL import Image
ok=[]
for value in [0,'0',1.5,-1,False,float('inf'),float('nan'),'bad']:
    raw=json.loads((root/'examples/positive/case.json').read_text())
    raw['rounds'][0]['change']['tolerance']=value
    valid=type(value)!=bool and value in [0,'0',1.5]
    try:ok.append(spec.normalize(raw,'.')['rounds'][0]['change']['tolerance']==float(value) and valid)
    except spec.LocalEditError:ok.append(not valid)
    except Exception:ok.append(False)
for op in ['fill_color','replace_color','hatch']:
    for tol in [0,1]:
        im=Image.new('RGB',(3,1),(8,8,8));im.putpixel((1,0),(9,8,8))
        r=pixels.apply_change(im,dict(type=op,from_color='#080808',value='#FF0000',tolerance=tol),(0,0,2,1))
        ok.append(r['changed_pixels']==1+tol and r['image'].getpixel((2,0))==(8,8,8) and im.getpixel((0,0))==(8,8,8))
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);assert all(ok)
