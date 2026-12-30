from pathlib import Path
import tempfile,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from resultkit import Run
bad=[]
for name in ('good','same_size','duplicate','outside','swap_link','empty'):
 with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);out=root/'out'; run=Run(str(out),'test')
    other=root/'other';other.write_text('test')
    f=out/'image.svg';f.write_text('test')
    if name=='outside':f=other
    run.add_output(str(f),'figure')
    if name=='duplicate':run.add_output(str(f),'other')
    if name=='same_size':f.write_text('edit')
    if name=='swap_link':f.unlink();f.symlink_to(other)
    if name=='empty':f.write_text('')
    data=run.payload('success')
    if (data['status']=='success')!=(name=='good') or data['self_check']['ok']!=(name=='good'):bad.append(name)
print(6-len(bad),'/ 6',bad)
sys.exit(int(bool(bad)))
