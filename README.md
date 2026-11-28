# Longrun (prototype)

Pick how long you will be out and how you will move. It finds loops from a start point that pass drinking water and toilets (from OpenStreetMap), estimates shade from mapped trees, and shows elevation, photos and reviews for each loop. One file, no installs, no build step.

## Run it in a Codespace (recommended: server.py)
1. Put `index.html` and `server.py` in the same folder of your repo and open it in a Codespace.
2. In the terminal: `python3 server.py`
3. Open the "Ports" tab and click the globe icon next to port 8000 (a normal browser tab, not the editor preview).

`server.py` retries three public map servers, sends a proper User-Agent, and saves results in `.cache/`, so a repeat search is instant and ad blockers or browser limits can't get in the way. You can still use `python3 -m http.server 8000` or double-click `index.html`; the page then talks to the public servers directly, which is less reliable.

It must be served (step 2) or opened in a browser with internet access. The page calls two free public services directly from your browser:
- Nominatim (place and trail search)
- Overpass API (OpenStreetMap): paths, `amenity=drinking_water`, `amenity=toilets`, `natural=tree`
- Open-Meteo Elevation API: elevation along the route

If either is unreachable, it falls back to a made-up demo park or sample elevation and says so on the page.

## Using it
- Type a city or a trail name (or press Near me). Place lookup uses OpenStreetMap's Nominatim service. If you enter a trail, a card checks whether it fits your time: out-and-back time, turnaround point, shade and amenities.
- Slide the time and type your own pace (min:sec per mile), or tap Walk / Easy jog / Run.
- The map is yours to move: drag to pan, scroll or pinch to zoom, double-click to zoom in, or use + / - and the fit button. Hover or click any trail to see how long it takes at your pace and whether it fits your time, then press "Plan loops from here".
- After panning or zooming, press "Search this area" to load trails there. Areas wider than about 8 km are refused to keep it fast.
- Trails only by default; tick "Include streets" for neighborhoods without trails (slower).
- With no search yet, it opens near the Highway 85 / US 101 interchange in south San Jose (approximate).
- Trail names are matched against OSM path names within about 1.8 km of the result, so very long trails are only checked for the part near that point.

## Honest limits
- **Shade** is a proxy: share of the path within about 15 m of a tree mapped in OSM. Mapping coverage varies a lot by neighborhood.
- **Water and toilets** are only as complete as OSM. Fountains that are off in winter or broken will still show.
- **Loops** come from a randomized search over a simplified path graph and can include street segments. Scoring weights are in `findRoutes()`.
- **Photos and reviews** are stored in the browser's localStorage only. To share them between people you need a backend (Supabase or Firebase are easy options).
- Overpass is a shared free service. Be gentle with reloads, and cache results if you grow.

## How loading works (and why it is fast now)
The map is split into small cells of about 1 km. Each cell is a small request (paths and amenities first, then the street map, then trees for shade), fetched three at a time, nearest to the center first. Trails appear as soon as the first cell arrives, and everything is cached (in `.cache/` when you use `server.py`), so a repeat search is instant. If a cell fails it is retried once on another public server; anything still missing is listed under the search bar with a "Retry missing areas" button that only re-fetches those cells. Public Overpass servers are free and sometimes busy, which is why `server.py` is the recommended way to run it.

The street map is drawn by the page itself from OpenStreetMap data (roads, parks, water, street names), so there is no tile server or API key. The map button cycles Streets, Satellite (Esri imagery tiles, free for light use) and Plain. If Satellite shows errors, switch back to Streets.

## If the public map servers keep timing out
The free Overpass servers allow only about 2 requests at a time per visitor, and they are often overloaded. `server.py` keeps to 2 at once, never asks for the same cell twice at the same time (even if you reload the page), tries six public servers starting with the one that last worked, and saves every answer. If the terminal still shows many "mirror failed ... timed out" lines, the servers are overloaded or are limiting shared cloud IP addresses like Codespaces. Things that help: wait a few minutes (results already fetched are kept), or run `python3 server.py` on your own computer, whose home internet address is usually treated better than a cloud machine's.

## Speed and safety features
- **Pan to load:** drag or zoom past the loaded area and the next few cells load by themselves. Bigger jumps show a "Search this area" button; if the view is too big it says "Zoom in to load trails".
- **Instant repeats:** every cell is saved in the browser (IndexedDB, 14 days) as well as in `.cache/` when you use `server.py`. In my test a reload went from about 0.9 s to 0.35 s with no server requests.
- **Prefetch:** after a load finishes with no failures, the ring of cells around the view is fetched quietly so the next pan is instant.
- **Less to download:** responses are gzip-compressed, and the street-map data is only fetched when the map style is Streets.
- **Limits that prevent crashes:** at most 25 cells per search, 60 cells kept in the graph (the farthest are dropped), 2 requests at a time, and no code paths that choke on very large data sets.
