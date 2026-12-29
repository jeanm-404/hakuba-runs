import sys, numpy as np
sys.path.insert(0,"/home/claude/hakuba/scripts")
from s2lib import *
from PIL import Image, ImageDraw
bbox=(137.775,36.655,137.865,36.72)
ims=[]
for i in ["S2C_53SQA_20250310_0_L2A","S2A_53SQA_20250119_0_L2A","S2B_53SQA_20240130_0_L2A"]:
    refl,crs,ub,off=read_rgb(item(i),bbox); print(i,refl.shape,"offset",off)
    im=Image.fromarray((tone(refl)*255).astype(np.uint8))
    d=ImageDraw.Draw(im); d.text((4,3),i,fill=(255,255,0)); ims.append(im)
w=sum(i.width for i in ims); sheet=Image.new("RGB",(w,max(i.height for i in ims))); x=0
for t in ims: sheet.paste(t,(x,0)); x+=t.width
sheet.save("data/s2_crops.jpg",quality=90); print(sheet.size)
