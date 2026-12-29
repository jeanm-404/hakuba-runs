# Roads from OpenStreetMap (ODbL) through the Overpass API: main roads for the whole map, small ones around the resorts and villages.
# python3 scripts/fetch_roads.py -> data/roads_osm.json (on a Mac with python.org Python: SSL_CERT_FILE=/etc/ssl/cert.pem)
import json, os, urllib.parse, urllib.request
ALL="36.37,137.50,37.08,138.12"; NEAR="36.50,137.76,36.86,137.97"
Q=f"""[out:json][timeout:90];(way["highway"~"^(motorway|trunk|primary|secondary|tertiary)(_link)?$"]({ALL});way["highway"~"^(unclassified|residential|living_street)$"]({NEAR}););out tags geom;"""
for host in ("https://overpass-api.de/api/interpreter","https://overpass.private.coffee/api/interpreter"):
    try:
        r=urllib.request.urlopen(urllib.request.Request(host,data=urllib.parse.urlencode({"data":Q}).encode(),headers={"User-Agent":"ski-map-build/1.0"}),timeout=100).read(); d=json.loads(r); break
    except Exception as e: print(host,repr(e)[:160]); d=None
assert d and d["elements"],"no roads came back"
os.makedirs("data",exist_ok=True); json.dump(d,open("data/roads_osm.json","w")); n={}
for w in d["elements"]: n[w["tags"]["highway"]]=n.get(w["tags"]["highway"],0)+1
print(len(d["elements"]),"ways",round(len(r)/1e6,1),"MB",dict(sorted(n.items(),key=lambda k:-k[1])),d.get("osm3s",{}).get("timestamp_osm_base"))
