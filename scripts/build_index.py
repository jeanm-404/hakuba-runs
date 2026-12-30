# Fill the tile sets and contour index into the page: scripts/index.src.html -> site/index.html
import hashlib, json, os, re
S=json.load(open("data/sets.json"))
z14=" ".join(f"{x}_{y}" for x,y in S["z14"]); fine=" ".join(f"{x}_{y}" for x,y in S["fine"]); z13=" ".join(f"{x}_{y}" for x,y in S["z13"])
s=open("scripts/index.src.html",encoding="utf-8").read()
SH=json.load(open("data/share.json")) if os.path.exists("data/share.json") else {"url":"","key":""}      # Supabase project for shared photos; both values are public
for tok,val in (("__Z14__",z14),("__FINE__",fine),("__Z13__",z13),("__SHARE_URL__",SH["url"]),("__SHARE_KEY__",SH["key"])):
    assert s.count(tok)==1,tok; s=s.replace(tok,val)
EX=" ".join(sorted(f[:-4] for f in os.listdir("site/extra") if f.endswith(".bin"))) if os.path.isdir("site/extra") else ""      # the private layer, see pack_layer.mjs
assert s.count("__EXTRA__")==1; s=s.replace("__EXTRA__",EX)
open("site/index.html","w",encoding="utf-8").write(s); print("site/index.html",len(s)//1024,"KB; z13",len(S["z13"]),"z14",len(S["z14"]),"fine",len(S["fine"]))

# What the home screen app saves for use without a signal: every file with a hash of its content and its size. sw.js serves them.
SKIP={"sw.js","offline.json","manifest.webmanifest","icon-180.png","icon-512.png",".DS_Store"}; CDN={"js":925380,"css":69413}; L={}
for u in sorted(set(re.findall(r'(?:src|href)="(https://cdnjs[^"]+)"',s))): L[u]=["x"+hashlib.sha256(u.encode()).hexdigest()[:15],CDN[u.rsplit(".",1)[1]]]
for d,_,fs in os.walk("site"):
    for f in fs:
        if f not in SKIP: p=os.path.join(d,f); b=open(p,"rb").read(); L[os.path.relpath(p,"site").replace(os.sep,"/")]=[hashlib.sha256(b).hexdigest()[:16],len(b)]
open("site/offline.json","w").write(json.dumps(dict(sorted(L.items())),separators=(",",":"))); print("site/offline.json",len(L),"files,",round(sum(v[1] for v in L.values())/1e6),"MB")

