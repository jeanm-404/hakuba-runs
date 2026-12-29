# Fill the tile sets and contour index into the page: scripts/index.src.html -> site/index.html
import json
S=json.load(open("data/sets.json"))
z14=" ".join(f"{x}_{y}" for x,y in S["z14"]); fine=" ".join(f"{x}_{y}" for x,y in S["fine"]); z13=" ".join(f"{x}_{y}" for x,y in S["z13"])
s=open("scripts/index.src.html",encoding="utf-8").read()
for tok,val in (("__Z14__",z14),("__FINE__",fine),("__Z13__",z13)):
    assert s.count(tok)==1,tok; s=s.replace(tok,val)
open("site/index.html","w",encoding="utf-8").write(s); print("site/index.html",len(s)//1024,"KB; z13",len(S["z13"]),"z14",len(S["z14"]),"fine",len(S["fine"]))
