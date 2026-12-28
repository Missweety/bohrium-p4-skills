"""Independent CSV reread, OLS cross-check and raw, non-interpolated SVG."""
from pathlib import Path
from html import escape
from statistics import linear_regression
import math

def cross_check(out,t,read_table,to_float):
    _,rows,_=read_table(Path(t["source"]))
    pairs=[]
    for r in rows:
        if t["group_column"] and r[t["group_column"]]!=t["id"]:continue
        x,y=to_float(r[t["x_column"]]),to_float(r[t["y_column"]])
        if x is not None and y is not None:pairs.append((x,y,r["__row__"]))
    xs,ys,lines=zip(*pairs)
    slope=linear_regression(xs,ys).slope if len(set(xs))>1 else None
    peak=max(pairs,key=lambda a:a[1])
    ok=len(lines)==t["n"] and peak[2]==t["peak_row"] and round(peak[1],6)==t["peak_y"]
    ok=ok and (slope is None and t["slope"] is None or slope is not None and t["slope"] is not None and math.isclose(slope,t["slope"],abs_tol=5.1e-7,rel_tol=1e-8))
    check=dict(id=t["id"],source=t["source"],n=len(lines),peak_row=peak[2],peak_y=peak[1],slope=slope,passed=ok,method="reread CSV, statistics.linear_regression, no rescaling")
    def limits(vals):
        lo,hi=min(vals),max(vals)
        pad=(hi-lo)*.06 if hi!=lo else max(abs(hi)*.06,1)
        return lo-pad,hi+pad
    x0,x1=limits(xs);y0,y1=limits(ys)
    def px(x):return 114+(x-x0)/(x1-x0)*782
    def py(y):return 390-(y-y0)/(y1-y0)*308
    pieces=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 490" width="960" height="490" font-family="sans-serif" font-size="14" fill="#173851">','<rect width="960" height="490" fill="white"/>']
    add=pieces.append
    name=escape(Path(t["source"]).name+" · "+t["id"])
    add(f'<text x="114" y="29" font-size="18" font-weight="600">{name}</text>')
    add(f'<text x="114" y="56">n = {len(lines)}   ·   peak {peak[1]:.6g}  (row {peak[2]})</text>')
    for k in range(6):
        x=x0+(x1-x0)*k/5;y=y0+(y1-y0)*k/5
        add(f'<path d="M{px(x):.2f} 82 V390 M114 {py(y):.2f} H896" stroke="#dde5eb" fill="none"/>')
        add(f'<text x="{px(x):.2f}" y="417" text-anchor="middle">{x:.4g}</text>')
        add(f'<text x="103" y="{py(y)+4:.2f}" text-anchor="end">{y:.4g}</text>')
    add(f'<text x="505" y="448" text-anchor="middle">{escape(t["x_column"])}</text>')
    add(f'<text transform="translate(24 236) rotate(-90)" text-anchor="middle">{escape(t["y_column"])}</text>')
    step=max(1,math.ceil(len(pairs)/2000))
    shown=sorted(set(range(0,len(pairs),step))|{len(pairs)-1,lines.index(peak[2])})
    for i in shown:
        x,y,n=pairs[i];color="#c53c1c" if n==peak[2] else "#00798c"
        add(f'<circle cx="{px(x):.2f}" cy="{py(y):.2f}" r="{5 if n==peak[2] else 2.7}" fill="{color}"><title>row {n}: ({x}, {y})</title></circle>')
    add(f'<text x="114" y="477" fill="#52697b">Observed points only · {len(shown)} of {len(lines)} shown · Red marks peak</text></svg>')
    (out/'representative.svg').write_text('\n'.join(pieces),encoding='utf-8')
    check['points_shown']=len(shown)
    return check
