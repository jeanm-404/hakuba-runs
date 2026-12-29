import requests, json, sys, numpy as np, rasterio
from rasterio.windows import from_bounds
from rasterio.warp import transform_bounds
from shapely.geometry import shape, box
from PIL import Image, ImageDraw
bbox=(137.70,36.55,137.95,36.84)
ids=[]
for rng in ["2025-12-20T00:00:00Z/2026-03-25T23:59:59Z","2024-12-20T00:00:00Z/2025-03-25T23:59:59Z","2023-12-20T00:00:00Z/2024-03-25T23:59:59Z"]:
    body={"collections":["sentinel-2-l2a"],"bbox":list(bbox),"datetime":rng,"limit":300,"query":{"eo:cloud_cover":{"lt":45},"s2:nodata_pixel_percentage":{"lt":5},"mgrs:grid_square":{"eq":"QA"}}}
    r=requests.post("https://earth-search.aws.element84.com/v1/search",json=body,timeout=60); r.raise_for_status()
    for f in r.json()["features"]:
        ids.append(f["id"]); print(f["id"],round(f["properties"]["eo:cloud_cover"],1),round(f["properties"].get("view:sun_elevation",0),1))
ids=sorted(set(ids))
tiles=[]
for i in ids:
    r=requests.get(f"https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/{i}",timeout=60)
    if r.status_code!=200: print(i,"HTTP",r.status_code); continue
    it=r.json(); g=shape(it["geometry"]); b=box(*bbox)
    cov=g.intersection(b).area/b.area
    href=it["assets"]["visual"]["href"]
    print(i, "bbox coverage %.2f"%cov, href)
    if cov<0.5: continue
    try:
        with rasterio.Env(GDAL_CURL_CA_BUNDLE="/root/.ccr/ca-bundle.crt",GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_HTTP_MAX_RETRY="3"), rasterio.open(href) as ds:
            ub=transform_bounds("EPSG:4326",ds.crs,*bbox)
            w=from_bounds(*ub,transform=ds.transform)
            arr=ds.read(window=w,out_shape=(3,420,300),boundless=True)
        im=Image.fromarray(np.transpose(arr,(1,2,0)))
        d=ImageDraw.Draw(im); d.rectangle([0,0,300,14],fill=(0,0,0)); d.text((3,2),i[:24]+" cov%.2f"%cov,fill=(255,255,0))
        tiles.append(im)
    except Exception as e:
        print("  read failed:",repr(e)[:200])
if tiles:
    cols=6; rows=(len(tiles)+cols-1)//cols
    sheet=Image.new("RGB",(300*cols,420*rows))
    for k,t in enumerate(tiles): sheet.paste(t,((k%cols)*300,(k//cols)*420))
    sheet.save("data/scene_previews.jpg",quality=85); print("saved",sheet.size)
