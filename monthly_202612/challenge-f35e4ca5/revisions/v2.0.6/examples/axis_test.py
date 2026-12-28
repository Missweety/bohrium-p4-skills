"""Synthetic 101x101 image, manual coordinates on normal and reversed axes."""
import sys, os, math, struct, zlib, tempfile, hashlib
from pathlib import Path
sys.path.insert(0,str(Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from calibrate import run,convert
def chunk(t,p):
    return struct.pack('>I',len(p))+t+p+struct.pack('>I',zlib.crc32(t+p))
pix=bytes(0 if i in [10,90] or j in [10,90] or i==50 and j==30 else 255 for j in range(101) for i in range(101))
raw=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',101,101,8,0,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(b'\0'+pix[i:i+101] for i in range(0,len(pix),101))))+chunk(b'IEND',b'')
x=dict(ticks=[[10,1],[90,100]],unit='mV',scale='log')
y=dict(ticks=[[90,0],[10,100]],unit='%',scale='linear')
with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/'plot.png';f.write_bytes(raw)
    rec=dict(sha256=hashlib.sha256(raw).hexdigest(),x=x,y=y,panel='a',points=[dict(series='s',x=50,y=30,tolerance_px=1)])
    p=run(f,rec)['observations'][0]
    assert math.isclose(p['x']['value'],10) and p['x']['unit']=='mV'
    assert p['y']['value']==75 and p['y']['pixel_interval']==[73.75,76.25]
    for changes in [dict(sha256='wrong'),dict(panel=''),dict(x=dict(x,ticks=[[10,0],[90,100]])),dict(x=dict(x,scale='unknown')),dict(y=dict(y,unit='')),dict(points=[dict(series='s',x=90,y=10,tolerance_px=1)])]:
        try:run(f,dict(rec,**changes))
        except ValueError:continue
        raise AssertionError(changes)
print('8/8')
