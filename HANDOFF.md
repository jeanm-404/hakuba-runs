# Hakuba runs: handoff notes

A personal 3D map of the ten Hakuba Valley ski resorts. One static page (MapLibre GL JS 5.6.0 from cdnjs) plus its own tile and data
files, published as a private Claude artifact.

- Artifact: private; its slug, link and last known version are in `ARTIFACT.local.md`, which git ignores.
- Public copy: GitHub Pages, deployed from `site/` by `.github/workflows/pages.yml` on every push to `main`.

## Layout

- `scripts/index.src.html`: the page source. `python3 scripts/build_index.py` fills in the tile lists and writes `site/index.html`.
- `site/`: exactly what is published. Open it with `python3 -m http.server --directory site` (no build step).
- `scripts/`: the data pipeline and browser tests. `data/`: caches (not in the small zip; rebuilt by the scripts).

## What the page does

- Ground switch: Snow (winter image), No snow (plain aerial photo), Elevation (altitude tint, hillshade, contours).
- Tap a resort run: dark card with altitudes, pitch, profile, Save run. Runs are drawn thin until selected.
- Add place: tap the map, a pin is saved at once and can be renamed or deleted in its card.
- Draw run: tap points along a line, Save run; altitudes and profile are read from the page's own elevation tiles.
- Saved: list of own runs, own places and favorite runs.
- Storage: localStorage first (`hakuba-runs.v1.favs|ops|mine|mops`), then the viewer's private store
  `data/users/<uid>` via `claude.use('db')`: one doc per item, `{kind:'fav',at}`, `{kind:'poi',name,lng,lat,ele,at}`,
  `{kind:'run',name,c:[lng,lat,lng,lat,...],at}` (flat list on purpose). Pending writes are queued in `ops`/`mops`.

## Files in `site/` and the limits that shaped them

Artifact limits: 512 files per version; one publish call takes at most 256 paths (files + remove) and 64 MiB; the page may not
fetch other hosts (CSP), so every tile ships with the page. Tiles are 512 px WebP served through a custom `hkb://` protocol.

- `img/10_*,11_*,12_*`: winter Sentinel-2 (19 Jan 2025), 30 m to 15 m. `img/a11_X_Y`: 2048 px sheet of sixteen z13 tiles.
- `img/14_x_y`: 3.8 m winter tile for each resort z14 tile. `img/a14_x_y`: sheet of its sixteen z16 tiles (z15 is the sheet at half size).
- `img/a15_x_y`: sheet of the z17 tiles (0.5 m) of one z15 tile, blank where a tile is not in the fine set.
- `raw/a14_*`, `raw/a15_*`: the same sheets for the untouched GSI aerial photo (z14 is the a14 sheet scaled down).
- `dem/`: lossless WebP terrarium tiles. z7-12 valley model (GSI 10 m), z13-14 laser scan (GSI DEM5A, 5 m) at the resorts.
- `runs.json`, `lifts.json` (OpenSkiMap, ODbL), `contours.json` (100 m), `contours_resorts.json` (10 m, laser scan).
- Which tiles exist is listed in `data/sets.json` (37 z14 tiles, 625 z17 tiles within 110 m of a run or lift) and inlined into the page.

## Rebuilding (Python 3 with numpy, opencv, pillow, requests, shapely, scikit-image, rasterio for Sentinel)

1. Base caches, only if `data/` is empty: `fetch_dem.py`, `fetch_ski.py`, `build_imagery.py` (writes `data/core_mosaic.png`),
   `extend_north.py`, `build_demtiles.py`, `build_data.py`.
2. `python3 scripts/sets.py` (tile sets), `python3 scripts/build_dem_all.py` (laser terrain, re-measures all runs),
   `SHIFT_DX=-8 SHIFT_DY=12 python3 scripts/build_img_all.py run 0 1` (winter fusion and aerial sheets, about 7 minutes),
   `python3 scripts/contours_all.py`, `python3 scripts/repack.py`, `python3 scripts/build_index.py`.
3. Test: `python3 scripts/t_all.py` (Playwright + Chrome with software WebGL; it reads `HTTPS_PROXY`, remove that locally).

The winter fusion (`build_img_all.py`): colour and darkness from the 10 m winter image, tree and edge positions from the 0.5 m
autumn aerial photo, fine relief from the laser scan lit from the winter sun position (azimuth 160.3, elevation 30.7), and
generated crown texture where the photo shows a stand only as shadow. The winter image is shifted by a fixed (-3.8 m, +5.7 m)
to sit on the aerial photo; per-tile estimates ranged from 0 to 14 m.

## Things to know before changing the page

- MapLibre 5.6.0: `easeTo` over terrain leaves the centre elevation stale, so camera moves are stepped with `jumpTo` (`fly()`),
  and `_elevationFreeze` is cleared on `moveend`. The map is never padded; `frame()` offsets the centre into the free screen area.
- The protocol returns `ImageBitmap`s cut from sheets (`cut()`), elevation tiles as ArrayBuffers; missing tiles throw and MapLibre
  falls back to the parent tile. Terrain source declares `tileSize:256` for 512 px tiles on purpose.
- Design tokens follow Konpo (lavender #f2f0f8 chrome, black cards, purple #9680ff only for what is the user's own).

## Not verified

- Touch gestures on a real phone (tests are a headless browser at 390x760 and 1280x800).
- Account sync of places and drawn runs (device storage is tested; the db path for favorites worked earlier).

## Ideas discussed, not built

Photo pins from the GPS coordinates in the user's own photos; buying a real 30-50 cm winter satellite scene; slope-angle and
sun-shade layers (as in Fall Line); fly-down and ride-the-lift camera (as in Yusei0003/ski); notes and a ski-day log per run.
