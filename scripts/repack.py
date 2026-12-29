# Keeps the published site under the artifact's 512-file limit. Run after build_img_all.py and contours_all.py.
#  - the valley's z13 winter tiles become six 2048 px sheets (img/a11_x_y.webp), cut straight from data/core_mosaic.png
#  - the per-resort 10 m contour files become one file (contours_resorts.json)
#  - terrain tiles that no longer belong to a resort tile set are dropped
import os, json, glob, numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS=None
core=np.asarray(Image.open("data/core_mosaic.png").convert("RGB"))          # z13/512 grid; origin z13 tile 7228,3192
for X in (1807,1808):
    for Y in (798,799,800):
        sh=np.zeros((2048,2048,3),np.uint8); y0=(Y*4-3192)*512; x0=(X*4-7228)*512; blk=core[y0:y0+2048,x0:x0+2048]; sh[:blk.shape[0],:blk.shape[1]]=blk
        Image.fromarray(sh).save(f"site/img/a11_{X}_{Y}.webp","WEBP",quality=86,method=6)
for f in glob.glob("site/img/13_*.webp")+glob.glob("site/raw/14_*.webp"): os.remove(f)
allc=[]
for f in sorted(glob.glob("site/contours_*.json")):
    if f.endswith("contours_resorts.json"): continue
    allc+=json.load(open(f)); os.remove(f)
if allc:
    with open("site/contours_resorts.json","w") as fo: fo.write("[\n"+",\n".join(json.dumps(r,separators=(",",":")) for r in allc)+"\n]\n")
S=json.load(open("data/sets.json")); Z14={tuple(t) for t in S["z14"]}; T13={(x>>1,y>>1) for x,y in Z14}
for f in glob.glob("site/dem/1[34]_*.webp"):
    z,x,y=map(int,os.path.basename(f)[:-5].split("_"))
    if (z==14 and (x,y) not in Z14) or (z==13 and (x,y) not in T13): os.remove(f)
print("site files:",sum(len(fs) for _,_,fs in os.walk("site")),"(limit 512 per artifact version)")
