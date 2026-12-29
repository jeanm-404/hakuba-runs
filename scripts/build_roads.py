# data/roads_osm.json -> site/roads.json: three classes of road, joined up, thinned and cut to the map. Tunnels are left out: drawn on the
# ground they would cross the mountains. Each line is whole numbers: first point in 1e-5 degrees, then steps.
import json, os
from shapely.geometry import LineString, box
from shapely.ops import linemerge
CLS={"motorway":0,"trunk":0,"primary":0,"secondary":1,"tertiary":1}; B=box(137.50,36.37,138.12,37.08)
d=json.load(open("data/roads_osm.json")); by=[[],[],[]]; tun=0
for w in d["elements"]:
    t=w["tags"]
    if t.get("tunnel") not in (None,"no"): tun+=1; continue
    by[CLS.get(t["highway"].replace("_link",""),2)].append(LineString([(p["lon"],p["lat"]) for p in w["geometry"]]))
out=[]; pts=0
for k,ls in enumerate(by):
    m=linemerge(ls); m=[m] if m.geom_type=="LineString" else list(m.geoms); r=[]
    for l in m:
        l=l.intersection(B)
        for g in ([l] if l.geom_type=="LineString" else getattr(l,"geoms",[])):
            if g.is_empty or g.geom_type!="LineString": continue
            c=[(round(x*1e5),round(y*1e5)) for x,y in g.simplify(2e-5).coords]; c=[p for i,p in enumerate(c) if not i or p!=c[i-1]]
            if len(c)<2: continue
            f=list(c[0]); [f.extend((b[0]-a[0],b[1]-a[1])) for a,b in zip(c,c[1:])]; r.append(f); pts+=len(c)
    out.append(r)
json.dump(out,open("site/roads.json","w"),separators=(",",":")); print([len(r) for r in out],"lines",pts,"points",os.path.getsize("site/roads.json")//1024,"KB,",tun,"tunnels left out")
