# Contour lines for the Elevation view: every 100 m across the valley (10 m model), every 10 m at Norikura (laser scan).
import json, math, numpy as np, cv2, os
from skimage import measure
from shapely.geometry import LineString
def lonlat(col,row,z,ox,oy):
    n=2**z*512; X=(col+0.5+ox)/n; Y=(row+0.5+oy)/n
    return X*360-180, math.degrees(math.atan(math.sinh(math.pi*(1-2*Y))))
def lines(a,levels,z,ox,oy,tol,minlen,nd):
    out=[]
    for lv in levels:
        for c in measure.find_contours(a,lv):
            if len(c)<6: continue
            pts=[lonlat(x,y,z,ox,oy) for y,x in c]
            ls=LineString(pts)
            if ls.length<minlen: continue
            ls=ls.simplify(tol,preserve_topology=False)
            out.append({"e":int(lv),"c":[[round(x,nd),round(y,nd)] for x,y in ls.coords]})
    return out
def write(path,recs):
    with open(path,"w") as f: f.write("[\n"+",\n".join(json.dumps(r,separators=(",",":")) for r in recs)+"\n]\n")
    print(path,len(recs),"lines",round(os.path.getsize(path)/1e6,2),"MB",sum(len(r["c"]) for r in recs),"points")
core=np.load("data/dem_core_z14.npy"); H,W=core.shape; c15=cv2.GaussianBlur(core.reshape(H//2,2,W//2,2).mean((1,3)),(0,0),1.6)
write("site/contours.json",lines(c15,range(400,3000,100),12,3614*512,1596*512,0.00016,0.006,4))
D=np.load("data/dem_hi_norikura.npy"); o=json.load(open("data/dem_hi_norikura.json")); blk=cv2.GaussianBlur(D,(0,0),1.3)[512:-512,512:-512]
lo=int(math.floor(np.nanmin(blk)/10)*10); hi=int(np.nanmax(blk))
write("site/contours_norikura.json",lines(blk,range(lo,hi,10),14,(o["gx0"]+1)*512,(o["gy0"]+1)*512,0.00003,0.0012,5))
