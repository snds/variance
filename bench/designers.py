"""What designers do at other weights, read from their own drawings alone.

    python bench/designers.py <cache dir> <work dir>

For Material (wght 100 to 700) and Phosphor (thin, light, bold), on the same
1000 icons bench/score.py picks: pieces and holes per weight, the bounding
box, the line weight, and the narrowest gap between two pieces. The rules in
variance/rules.py take their numbers from this (research 12): how far a gap
may narrow at bold (Material 0.94 of its regular width, Phosphor 0.77), and
how often a designer changes an icon's parts.
Writes <work dir>/designer-<set>.json and prints the summary.
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from multiprocessing import Pool
from scipy import ndimage as ndi
from variance import raster as R, fit as F
from bench import score as SC
EIGHT=np.ones((3,3),bool)
MINA=100  # raster px at 480 = 0.25 px^2 at 24 px
def topo(m):
    return F.topology(m, MINA)
def mingap(m):
    lab,n=ndi.label(m,structure=EIGHT)
    if n<2: return None
    # narrowest gap between two pieces: min over pixels of the sum of the
    # distances to each, from one distance field per piece
    best=1e9
    labs=[i for i in range(1,n+1) if (lab==i).sum()>=MINA]
    if len(labs)<2: return None
    dts=[ndi.distance_transform_edt(lab!=i) for i in labs]
    for a in range(len(labs)):
        for b in range(a+1,len(labs)):
            best=min(best,float((dts[a]+dts[b]).min()))
    return best*2  # units
def one(a):
    name,paths=a
    out={"name":name}
    for w,p in paths.items():
        try:
            m=R.mask(R.drawing_polys(open(p).read()))
        except Exception as e: out[str(w)]={"err":str(e)}; continue
        ys,xs=np.nonzero(m)
        out[str(w)]={"topo":topo(m),"bbox":[int(xs.min()),int(ys.min()),int(xs.max()),int(ys.max())] if len(xs) else None,
                     "lw":F.line_weight(m),"gap":mingap(m),"ink":int(m.sum())}
    return out
def collect(cache, sid):
    jobs=[]
    if sid=="material":
        for name,src,refs,fill in SC.sources(cache,"material",1000):
            paths={w:os.path.join(cache,f"material-{w}","package","outlined",name+".svg") for w in (100,200,300,400,500,600,700)}
            jobs.append((name,{w:p for w,p in paths.items() if os.path.exists(p)}))
    else:
        a=os.path.join(cache,"phosphor","package","assets")
        for name,src,refs,fill in SC.sources(cache,"phosphor",1000):
            paths={100:os.path.join(a,"thin",f"{name}-thin.svg"),200:os.path.join(a,"light",f"{name}-light.svg"),400:src,700:os.path.join(a,"bold",f"{name}-bold.svg")}
            jobs.append((name,{w:p for w,p in paths.items() if os.path.exists(p)}))
    with Pool(4) as pool: return pool.map(one,jobs,chunksize=8)

def summary(rows, ws):
    lines=[]
    for w in ws:
        k=str(w); ok=[r for r in rows if k in r and "topo" in r[k] and "topo" in r.get("400",{})]
        same=sum(r[k]["topo"]==r["400"]["topo"] for r in ok)
        fewer_p=sum(r[k]["topo"][0]<r["400"]["topo"][0] for r in ok); fewer_h=sum(r[k]["topo"][1]<r["400"]["topo"][1] for r in ok)
        lw=[r[k]["lw"]/r["400"]["lw"] for r in ok if r[k]["lw"] and r["400"]["lw"]]
        gaps=[r[k]["gap"]/r["400"]["gap"] for r in ok if r["400"]["gap"] and r[k]["gap"] and r[k]["topo"][0]==r["400"]["topo"][0]]
        lines.append(f"wght {w}: same parts {same}/{len(ok)}, fewer pieces {fewer_p}, fewer holes {fewer_h}, "
                     f"line weight x{np.median(lw):.2f}, narrowest gap x{np.median(gaps):.2f} (p10 {np.percentile(gaps,10):.2f})")
    return lines

if __name__=="__main__":
    cache, work = sys.argv[1], sys.argv[2]
    for sid, ws in (("phosphor",(100,200,700)),("material",(100,200,300,500,600,700))):
        rows=collect(cache,sid); json.dump(rows,open(os.path.join(work,f"designer-{sid}.json"),"w"))
        print(sid); print("\n".join("  "+l for l in summary(rows, ws)))
