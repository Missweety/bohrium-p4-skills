"""Convert visually verified pixel coordinates to values. No image recognition."""
import json, math, sys
from pathlib import Path
from doc_extract import probe_image

def number(v):
    if type(v) not in (int,float) or not math.isfinite(v):
        raise ValueError('finite numeric coordinate required')
    return v

def convert(axis,p,delta,size):
    (a,b),(c,d)=axis['ticks']
    a,b,c,d,p,delta=map(number,(a,b,c,d,p,delta))
    if a==c or b==d or min(a,c)<0 or max(a,c)>=size or delta<=0:
        raise ValueError('invalid tick span or pixel tolerance')
    if p-delta<min(a,c) or p+delta>max(a,c):
        raise ValueError('uncertainty extends outside calibrated interval')
    log=axis['scale']=='log'
    if axis['scale'] not in ('log','linear') or (log and min(b,d)<=0):
        raise ValueError('invalid scale')
    if log:
        b,d=math.log10(b),math.log10(d)
    def project(q):
        value=b+(q-a)/(c-a)*(d-b)
        return number(10.0**value if log else value)
    if not isinstance(axis.get('unit'),str) or not axis['unit'].strip():
        raise ValueError('record unit or dimensionless explicitly')
    return dict(value=project(p),unit=axis['unit'],pixel_interval=sorted([project(p-delta),project(p+delta)]))

def run(image,record):
    meta=probe_image(image)
    if not meta.get('width') or not meta.get('height') or meta['sha256']!=record['sha256']:
        raise ValueError('image identity or dimensions unavailable')
    if not record.get('points') or not str(record.get('panel') or '').strip():
        raise ValueError('panel and measured positions required')
    observations=[]
    for point in record['points']:
        if not str(point.get('series') or '').strip():
            raise ValueError('series label required')
        observations.append({key:convert(record[key],point[key],point['tolerance_px'],meta[dim])
                             for key,dim in [('x','width'),('y','height')]})
    return dict(source=Path(image).name,basis='derived_from_supplied_pixel_marks',calibration=record,observations=observations)

if __name__=='__main__':
    obj=run(sys.argv[1],json.loads(Path(sys.argv[2]).read_text()))
    print(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2))
