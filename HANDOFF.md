# Hakuba runs: handoff notes

A personal 3D map of the ten Hakuba Valley ski resorts. One static page (MapLibre GL JS 5.6.0 from cdnjs) plus its own tile and data
files, published as a private Claude artifact and as a public GitHub Pages site.

- Artifact: private; its slug, link and last known version are in `ARTIFACT.local.md`, which git ignores.
- Public copy: GitHub Pages, deployed from `site/` by `.github/workflows/pages.yml` on every push to `main`.

## Layout

- `scripts/index.src.html`: the page source. `python3 scripts/build_index.py` fills in the tile lists and writes `site/index.html`.
- `site/`: exactly what is published. Open it with `python3 -m http.server --directory site` (no build step).
- `scripts/`: the data pipeline and browser tests. `data/`: caches (not in the small zip; rebuilt by the scripts).

## What the page does

- Every control is an icon; its name is in `title` and for screen readers. The ground switch and the two slope buttons come first in the
  resort row and stay put while the resorts scroll. There is no top banner.
- Compass (`#spin`, above the toolbar): a thick disc built from CSS 3D slices, turned and tilted exactly as the map is. Drag it to turn and tilt,
  arrow keys do the same; a tap looks straight down with north up, a second tap tilts back. It stands on the card while drawing, and is
  hidden on phones while a card or the list is open.
- Ground switch: Snow (the aerial photo recoloured as fresh snow, "Powder day"), No snow (aerial photo, valley floor to the main ridge and all resorts), Elevation (altitude tint, hillshade, contours).
- Roads: OpenStreetMap, main roads (motorway to primary) yellow, the others cream, all with a dark edge; small ones only from close by.
  They lie under areas, lifts and runs. Tunnels are left out.
- Slope direction: a tint over any of the three, off by default. The hue is the way the ground faces (blue north, green east, orange south,
  violet west), fading out below 15 degrees. `slopes` works it out in the browser from the elevation tiles, over about 25 m; the key turns with
  the map, and tapping the ground then also reads the direction and the angle (`lean`).
- Slope angle: the same kind of tint in five steps, from 25 to over 45 degrees, measured over about 10 m. Only one of the two tints is on at a time.
  It is measured from the bare ground, without snow, and with coarser elevation outside the laser-scan tiles and from far away.
- My position (`#tHere`, under the zoom buttons): a purple dot from the phone's GPS, with a circle when it is off by more than 12 m. The map follows
  it until you drag; a second press goes back to it, a third turns it off. The position is never sent or stored.
- Offline: opened from the home screen (`navigator.standalone` or `display-mode: standalone`), the page saves all of `site/` on the phone (`keep`)
  and `sw.js` serves it from there. A normal browser tab saves nothing. See "Offline" below.
- Private layer (`#tTracks`): ski tracks outside the resorts, a test for the owner only. The tiles are encrypted (AES-GCM) in `site/extra/`, made by
  `node scripts/pack_layer.mjs <tiles> data/tracks/key.txt "<credit>"`. The source tiles, the scripts that made them and the code are in `data/tracks/`,
  which git ignores: never commit them, and never write the code or the link down in the repository. The page shows the button only on a device that opened a link
  ending in `#tracks=<code>`, or where that link was pasted after holding the slope angle button for a second (for the home screen app). Home screen
  apps save `extra/` only when they have the code. Over a slope tint the tracks turn black. To take the layer away, delete `site/extra/` and rebuild.
- Tap a resort run: dark card with altitudes, pitch, profile, Save run. Runs are drawn thin until selected.
- Add place: tap the map, a pin is saved at once and can be renamed or deleted in its card.
- Draw run: tap points along a line, Save run; altitudes and profile are read from the page's own elevation tiles.
- Draw area: tap around a zone (at least three points), Save area. It is shaded in the color of its category (`CATS`: want to ski, must do,
  powder day, done; none is purple), with size, top, bottom and drop in the card. Areas lie under the runs; the smallest is on top.
- Add photos: reads the GPS position, time and accuracy from the Exif block of JPEG, HEIC, PNG, WebP and TIFF-based files in the
  browser (`exifAt`, `tiff`, `heif`) and pins each photo there with a thumbnail. HEIC pictures that the browser cannot open are decoded
  tile by tile with WebCodecs (`heicPicture`); without an HEVC decoder the pin shows an icon. The same photo is never added twice.
- Saved: list of own areas, own runs, own places, own photos and favorite runs.
- Storage: localStorage first (`hakuba-runs.v1.favs|ops|mine|mops`), then the viewer's private store
  `data/users/<uid>` via `claude.use('db')`: one doc per item, `{kind:'fav',at}`, `{kind:'poi',name,lng,lat,ele,at}`,
  `{kind:'photo',name,lng,lat,ele,taken,acc,at,th}`, `{kind:'run',name,c:[lng,lat,lng,lat,...],at}` and
  `{kind:'area',name,c,cat,at}` (flat lists on purpose). Pending writes are queued in `ops`/`mops`.
  Pictures live in IndexedDB `hakuba-runs` (`th`: 132 px thumbnail, `im`: 1000 px copy); only the thumbnail (about 5 KB) goes to the private store.

## Offline

- `build_index.py` writes `site/offline.json`: every file with a hash of its content and its size (169 MB in all), plus the two MapLibre files from
  cdnjs. Run it after changing anything in `site/`, or home screen apps will not notice the change (or will refuse a file that does not match its hash).
- Files are kept in the cache `hakuba-map` under `kept/<hash>`; `kept/active` says which copy of each path is in use, `kept/whole` that a first save was completed. On each launch with a signal the
  app compares lists, fetches only what changed, and switches when all of it is there; the new version shows from the next launch.
- Shared photos are not saved. Home screen apps on iPhone have their own storage: places and areas drawn in Safari do not show up in the app.
- The position button and the saving are tested by `scripts/t_offline.py` in Chrome only, not on a real iPhone.

## Shared photos

- Only photos can be shared. A photo stays on the device until its owner taps Share; then the 1000 px copy, the thumbnail, the name, the time
  and the exact position are public to anyone with the link. The original file is never sent.
- Hosting: a free Supabase project. `scripts/shared_photos.sql` sets up the table, the rules and the file bucket (run it once in the SQL
  editor, with "Allow anonymous sign-ins" on). Each browser gets an anonymous account; only that account may rename or delete its photos.
  Put your own account id in `private.admins` to be able to delete any photo.
- `data/share.json` holds `{"url":"https://<project>.supabase.co","key":"<publishable key>"}`, both public. `build_index.py` writes them into the
  page. Without the file the Share buttons are not shown and nothing is contacted. The Claude artifact never shares (its page may not reach other hosts).
- `scripts/t_share.py` tests the page against a stand-in server; `scripts/t_rules.py` tries the real project's rules with two throwaway
  accounts and removes what it made (needs `SSL_CERT_FILE=/etc/ssl/cert.pem` with python.org Python on a Mac).
- Free plan: 1 GB of pictures and 5 GB of traffic a month, and the project pauses after about a week without use. The map still loads then,
  without the shared photos; restore the project in the Supabase dashboard. At most 3,000 photos.

## Files in `site/` and the limits that shaped them

Artifact limits: 512 files per version; one publish call takes at most 256 paths (files + remove) and 64 MiB; the page may not
fetch other hosts (CSP), so every tile ships with the page. Tiles are 512 px WebP served through a custom `hkb://` protocol.

- `img/10_*,11_*,12_*`: winter Sentinel-2 (19 Jan 2025), 30 m to 15 m, recoloured to match. `img/a11_X_Y`: 2048 px sheet of sixteen z13 tiles.
  The satellite tiles before recolouring are in `data/winter_src/`; that folder is the input of `build_winter_look.py`, so keep it.
  So is `data/tree_heights/` (Meta's tree heights for the 37 resort tiles, 8 MB).
- `img/a13_x_y`: 1.9 m winter sheet of the sixteen z15 tiles of one z13 tile (z14 and z13 are the same sheet scaled down), for the 30 z13
  tiles from the valley floor to the main ridge (Kashimayari to Shirouma, round to the north of Cortina) and all resorts.
- `img/a14_x_y`: sheet of the sixteen z16 tiles (1 m) of one resort z14 tile.
- `img/a15_x_y`: sheet of the z17 tiles (0.5 m) of one z15 tile, blank where a tile is not in the fine set.
- `raw/a13_*`, `raw/a14_*`, `raw/a15_*`: the same sheets for the GSI aerial photo; `a13` fades out over 300 m outside the area.
  `raw/a10_x_y`: the same photo for zooms 10 to 12. GSI stitched it from an autumn and several summer flights; the summer ones are
  colour-matched to the autumn one (`build_area.py match`), so high ground looks more autumnal than it was photographed.
- `dem/`: lossless WebP terrarium tiles. z7-12 valley model (GSI 10 m), z13 laser scan (GSI DEM5A, 5 m) for the same 30 tiles, z14 at the resorts.
- `roads.json` (OpenStreetMap, ODbL; `fetch_roads.py` then `build_roads.py`, needs shapely): three lists of lines, by class, each line a first
  point in 1e-5 degrees and then steps. Main roads cover the whole map, small ones only the valley floor and the resorts.
- `runs.json`, `lifts.json` (OpenSkiMap, ODbL), `contours.json` (100 m), `contours_resorts.json` (10 m, laser scan).
- Which tiles exist is listed in `data/sets.json` (30 z13 tiles, 37 z14 tiles, 625 z17 tiles within 110 m of a run or lift) and inlined into the page.

## Rebuilding (Python 3 with numpy, opencv, pillow, requests, shapely, scikit-image, rasterio for Sentinel)

1. Base caches, only if `data/` is empty: `fetch_dem.py`, `fetch_ski.py`, `build_imagery.py` (writes `data/core_mosaic.png`),
   `extend_north.py`, `build_demtiles.py`, `build_data.py`.
2. `python3 scripts/sets.py` and `python3 scripts/build_area.py sets` (tile sets), `python3 scripts/build_dem_all.py` (laser terrain, re-measures all runs),
   `SHIFT_DX=-8 SHIFT_DY=12 python3 scripts/build_img_all.py run 0 1` (winter fusion and aerial sheets, about 7 minutes),
   `python3 scripts/contours_all.py`, `python3 scripts/repack.py`, then `python3 scripts/build_area.py fetch`, `match` and `img`
   (the mountain side, about 3 minutes; it needs the a14 sheets), `python3 scripts/build_winter_look.py refresh`,
   `python3 scripts/build_index.py`. `data/raw_src` keeps the untouched
   resort sheets that `img` recolours: delete it after `build_img_all.py` has written new ones.
   To change only the winter look: edit the colours at the top of `build_winter_look.py` and run it without `refresh`
   (a few minutes; needs opencv, scikit-learn and joblib). `refresh` is only right straight after a full rebuild: it takes the satellite
   tiles from `site/img`, which are already recoloured at any other time.
   After adding a resort tile: run `build_winter_look.py`, then `fetch_tree_heights.py` (half a minute; needs rasterio), then
   `build_winter_look.py` again. Until then that tile is split without heights.
3. Test: `python3 scripts/t_all.py` (Playwright + Chrome, three browsers side by side; name parts to run only those). On a Mac it uses the
   graphics chip, `SOFT_GL=1` forces software WebGL; `HTTPS_PROXY` is used only if set.

The Snow view (`build_winter_look.py`): edges, tree crowns and cast shadows are the aerial photo's own, from the colour-matched sheets in
`site/raw`. The 10 m winter image says where snow lies and how dark each forest is; the laser scan shades the open snow. A small classifier,
trained on the two images at 1.9 m and at 1 m, separates open ground from trees (0.78 and 0.80 right on tiles it had not seen, against 10 m
labels). At the resorts Meta's 1.2 m tree heights (2026, CC BY 4.0, credited on the map) vote as well: something tall counts for more than
nothing tall, because a shadow can hide trees from the height model. The heights sit up to 20 px from our photo, differently from place to
place, so `fetch_tree_heights.py` fits the move (`shift.json`). Against the split without them, on all 37 tiles: ski runs shown as snow 0.83 to
0.86, lift lines 0.64 to 0.69, tall forest wrongly shown as snow 4.2% to 0.9%, clear snow in the satellite image kept 0.989 to 0.984.
Tried and dropped: shading the snow from the terrain, and a 0.5 m relief map (too little to see). The photo's flights were shot at different hours, so shadows are faded out across the joins found by `build_area.py match`
(`data/match.npz`, kept in git for this). The mountain side fades into the recoloured satellite image where the photo sheets fade out.
It is a look, not a record: snow on the crowns is painted on lit crown tops, and shadows are from the day of the photo.
Run it last: `build_area.py img` and `build_img_all.py` write the older look into the same files.

The older fusion, still made by `build_img_all.py` and `build_area.py` and then replaced by the step above: colour and darkness from the 10 m winter image, tree and edge positions from the 0.5 m
autumn aerial photo, fine relief from the laser scan lit from the winter sun position (azimuth 160.3, elevation 30.7), and
generated crown texture where the photo shows a stand only as shadow. The winter image is shifted by a fixed (-3.8 m, +5.7 m)
to sit on the aerial photo; per-tile estimates ranged from 0 to 14 m.

## Things to know before changing the page

- MapLibre 5.6.0: `easeTo` over terrain leaves the centre elevation stale, so camera moves are stepped with `jumpTo` (`fly()`),
  and `_elevationFreeze` is cleared on `moveend`. A changed feature state alone does not redraw what lies on the terrain in this version, so `fs`/`fsm` call `redrape`. The map is never padded; `frame()` offsets the centre into the free screen area.
- The protocol returns `ImageBitmap`s cut from sheets (`cut()`), elevation tiles as ArrayBuffers; missing tiles throw and MapLibre
  falls back to the parent tile. Terrain source declares `tileSize:256` for 512 px tiles on purpose.
- Design tokens follow Konpo (lavender #f2f0f8 chrome, black cards, purple #9680ff only for what is the user's own).

## Not verified

- Touch gestures on a real phone (tests are a headless browser at 390x760 and 1280x800).
- Photo pins with photos from a real camera or phone picker (tests use generated files with known positions, including an HEIC made by macOS).
  Phone pickers can strip the location before the page sees the file.
- Photo pins through the account store; and the artifact has not been republished with photo pins or the ridge imagery.
- Account sync of places and drawn runs (device storage is tested; the db path for favorites worked earlier).

## Ideas discussed, not built

Grouping photo pins that overlap; 1 m imagery along the ridge (needs a leaner file layout: 482 of 512 files are used); buying a real 30-50 cm winter satellite scene; slope-angle and
sun-shade layers (as in Fall Line); fly-down and ride-the-lift camera (as in Yusei0003/ski); notes and a ski-day log per run.
