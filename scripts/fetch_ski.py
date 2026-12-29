# Stream OpenSkiMap GeoJSON and keep features touching the Hakuba Valley box.
import sys, json, requests, ijson
W,S,E,N=137.70,36.55,137.95,36.84
def coords(g):
    t=g.get("type"); c=g.get("coordinates")
    if t=="Point": yield c
    elif t in("LineString","MultiPoint"): yield from c
    elif t in("Polygon","MultiLineString"):
        for r in c: yield from r
    elif t=="MultiPolygon":
        for p in c:
            for r in p: yield from r
    elif t=="GeometryCollection":
        for gg in g.get("geometries",[]): yield from coords(gg)
for name in ["ski_areas","lifts","runs"]:
    r=requests.get(f"https://tiles.openskimap.org/geojson/{name}.geojson",stream=True,timeout=120)
    r.raise_for_status(); r.raw.decode_content=True
    keep=[]; n=0
    for f in ijson.items(r.raw,"features.item",use_float=True):
        n+=1
        g=f.get("geometry") or {}
        try:
            if any(W<=c[0]<=E and S<=c[1]<=N for c in coords(g)): keep.append(f)
        except Exception as e: pass
        if n%50000==0: print(name,n,len(keep)); sys.stdout.flush()
    json.dump({"type":"FeatureCollection","features":keep},open(f"data/{name}.geojson","w"),ensure_ascii=False)
    print("DONE",name,n,len(keep)); sys.stdout.flush()
