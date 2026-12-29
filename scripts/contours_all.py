# 10 m contour lines for every resort (laser scan), one file per resort, for the Elevation view.
import json, math, numpy as np, cv2, os
from skimage import measure
from shapely.geometry import LineString
D=np.load("data/dem_all.npy"); o=json.load(open("data/dem_all.json")); S=json.load(open("data/sets.json"))
N=2**14*512; OX=o["gx0"]*512; OY=o["gy0"]*512
def px(lon,lat):
    x=(lon+180)/360*N; s=math.sin(math.radians(lat)); y=(0.5-math.log((1+s)/(1-s))/(4*math.pi))*N; return x-OX,y-OY
def lonlat(col,row):
    X=(col+0.5+OX)/N; Y=(row+0.5+OY)/N; return X*360-180, math.degrees(math.atan(math.sinh(math.pi*(1-2*Y))))
B=cv2.GaussianBlur(D,(0,0),1.3); tot=0; index={}
for a,i in sorted(S["info"].items(),key=lambda q:int(q[0])):
    if int(a)<0: continue
    w,s,e,n=i["bbox"]; x0,y1=px(w,s); x1,y0=px(e,n); x0,y0,x1,y1=int(x0),int(y0),int(math.ceil(x1)),int(math.ceil(y1))
    blk=B[y0:y1,x0:x1]; lo=int(math.floor(blk.min()/10)*10)+10; hi=int(blk.max()); out=[]
    for lv in range(lo,hi,10):
        for c in measure.find_contours(blk,lv):
            if len(c)<6: continue
            ls=LineString([lonlat(x+x0,y+y0) for y,x in c])
            if ls.length<0.0012: continue
            ls=ls.simplify(0.00003,preserve_topology=False); out.append({"e":lv,"c":[[round(x,5),round(y,5)] for x,y in ls.coords]})
    pth=f"site/contours_{i['name']}.json"
    with open(pth,"w") as f: f.write("[\n"+",\n".join(json.dumps(r,separators=(",",":")) for r in out)+"\n]\n")
    sz=os.path.getsize(pth); tot+=sz; index[int(a)]={"name":i["name"],"bbox":i["bbox"]}
    print(f"{i['name']:12s} {len(out):4d} lines {sz/1e6:.2f} MB  {lo}-{hi} m")
print("total",round(tot/1e6,2),"MB"); json.dump(index,open("data/contour_index.json","w"))
