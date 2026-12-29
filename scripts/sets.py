# Tile sets for the rollout: z17 tiles (0.5 m) near runs and lifts of every resort, and the z14 tiles (1 m, terrain) that hold them.
import json, math, sys
from shapely.geometry import LineString, box
from shapely.ops import unary_union
NAMES={7:"cortina",5:"norikura",1:"tsugaike",2:"iwatake",0:"happo",4:"hakuba47",8:"goryu",9:"sanosaka",3:"kashimayari",6:"jiigatake"}
R=6378137.0
def merc(lon,lat): return R*math.radians(lon), R*math.log(math.tan(math.pi/4+math.radians(lat)/2))
def tile_box(z,x,y):
    s=2*math.pi*R/2**z; return box(-math.pi*R+x*s, math.pi*R-(y+1)*s, -math.pi*R+(x+1)*s, math.pi*R-y*s)
def tiles_hit(geom,z):
    s=2*math.pi*R/2**z; a,b,c,d=geom.bounds
    out=set()
    for x in range(int((a+math.pi*R)//s), int((c+math.pi*R)//s)+1):
        for y in range(int((math.pi*R-d)//s), int((math.pi*R-b)//s)+1):
            if geom.intersects(tile_box(z,x,y)): out.add((x,y))
    return out
def build(buf_fine=110.0, buf_hi=260.0):
    runs=json.load(open("site/runs.json")); lifts=json.load(open("site/lifts.json"))
    k=1/math.cos(math.radians(36.7))                       # Mercator metres per ground metre here
    per={}
    for rec in runs+lifts:
        a=rec.get("a")
        if a is None or len(rec["c"])<2: continue
        per.setdefault(a,[]).append(LineString([merc(*p) for p in rec["c"]]))
    fine=set(); hi14=set(); info={}
    for a,ls in per.items():
        u=unary_union(ls); f=tiles_hit(u.buffer(buf_fine*k),17); h=tiles_hit(u.buffer(buf_hi*k),14)|{(x>>3,y>>3) for x,y in f}
        info[a]={"name":NAMES.get(a,str(a)),"fine":len(f),"z14":len(h),"bbox":[round(v,5) for v in bounds_ll(u.buffer(buf_hi*k))]}
        fine|=f; hi14|=h
    fine|={(x,y) for x in range(115727,115739) for y in range(51117,51127)}      # the Norikura block already published
    hi14|={(x>>3,y>>3) for x,y in fine}
    return fine,hi14,info
def bounds_ll(g):
    a,b,c,d=g.bounds; f=lambda x,y:(math.degrees(x/R), math.degrees(2*math.atan(math.exp(y/R))-math.pi/2))
    w,s=f(a,b); e,n=f(c,d); return [w,s,e,n]
if __name__=="__main__":
    fine,hi14,info=build()
    for a,i in sorted(info.items(),key=lambda q:-q[1]["fine"]): print(a,i)
    print("fine z17 tiles:",len(fine),"| z14 tiles:",len(hi14),"-> z16",len(hi14)*16,"z15",len(hi14)*4,"| z13 parents:",len({(x>>1,y>>1) for x,y in hi14}))
    xs=[x for x,y in hi14]; ys=[y for x,y in hi14]; print("z14 x",min(xs),max(xs),"y",min(ys),max(ys),"(core z14 x 14456-14471, y 6384-6403)")
    json.dump({"fine":sorted(fine),"z14":sorted(hi14),"info":info},open("data/sets.json","w"))
    for y in range(min(ys),max(ys)+1): print("".join("#" if (x,y) in hi14 else "." for x in range(min(xs),max(xs)+1)))
