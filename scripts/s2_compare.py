import sys, numpy as np, rasterio
sys.path.insert(0,"/home/claude/hakuba/scripts")
from s2lib import *
from PIL import Image, ImageDraw
bbox=(137.70,36.55,137.95,36.84)
ids=["S2C_53SQA_20250310_0_L2A","S2A_53SQA_20240315_0_L2A","S2A_53SQA_20250119_0_L2A","S2B_53SQA_20240130_0_L2A","S2A_53SQA_20240214_0_L2A"]
ims=[]
for i in ids:
    it=item(i); p=it["properties"]
    off=p.get("earthsearch:boa_offset_applied"); print(i,"offset_applied",off,"baseline",p.get("s2:processing_baseline"))
    bands=[]
    with rasterio.Env(**ENV):
        for b in ("red","green","blue"):
            with rasterio.open(it["assets"][b]["href"]) as ds:
                ub=transform_bounds("EPSG:4326",ds.crs,*bbox); w=from_bounds(*ub,transform=ds.transform)
                bands.append(ds.read(1,window=w,out_shape=(900,620),boundless=True).astype(np.float32))
    dn=np.stack(bands,-1)
    refl=dn/10000.0 if off else (dn-1000.0)/10000.0
    print("  refl pct 1/50/99:",np.percentile(refl,[1,50,99]).round(3))
    im=Image.fromarray((tone(refl)**(1/1.0)*255).astype(np.uint8))
    d=ImageDraw.Draw(im); d.rectangle([0,0,620,14],fill=(0,0,0)); d.text((3,2),i,fill=(255,255,0)); ims.append(im)
sheet=Image.new("RGB",(620*len(ims),900))
for k,t in enumerate(ims): sheet.paste(t,(k*620,0))
sheet.save("data/s2_compare.jpg",quality=88); print(sheet.size)
