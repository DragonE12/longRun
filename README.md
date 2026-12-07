# Longrun (prototype)

Plan a run by time or distance. Longrun finds loops and out-and-backs from your start point that pass drinking water and bathrooms (from OpenStreetMap), and shows elevation, turn-by-turn notes, photos and reviews for each route. One page, no installs, no build step.

## Run it
1. Put `index.html` and `server.py` in the same folder (or open the repo in a Codespace).
2. In the terminal: `python3 server.py`
3. Open http://localhost:8000 (in a Codespace: "Ports" tab, globe icon next to port 8000).

`server.py` is the fast way to run it: it spreads requests across the public map servers, never sends the same request twice at once, and saves answers in `.cache/` (shared by everyone using that server). You can also use `python3 -m http.server 8000`, open `index.html` directly, or host it as a static site; the page then calls the public servers itself, which works but is slower, and much slower when those servers are busy.

## Using it
- **Search** a city, park or trail. Suggestions appear as you type; results near the map you're looking at come first. Or press **Near me**.
- **Your run:** choose **Time** or **Distance**, set your pace (or tap Walk / Easy jog / Run), and pick **mi** or **km**. Settings are remembered in your browser.
- **Routes:** up to three different options, each a **loop**, an **out and back**, or (in parks too small for one long loop) **2 or 3 laps** of a shorter loop, each with a small drawing of its shape, time at your pace, water stops, bathrooms and climbing. Hover a card to preview it on the map; "Shuffle" finds new ones. The same place and settings always give the same routes.
- **Water and bathroom options:** a fountain counts when the route passes within about 35 m. If no route meets your options, the closest ones are shown with a note instead of nothing.
- **Start somewhere else:** click a trail and press "Start routes here", or click any empty spot on the map and press "Start here".
- **Route details:** an elevation chart (hover or use the arrow keys, and a dot follows along on the map), plus an "Along the way" list showing when you reach each trail, water stop, bathroom and turnaround.
- **Take it with you:** "Send to watch (GPX)" downloads the route with water and bathroom waypoints (works with Garmin, Coros, Strava, Apple Watch apps, etc.). "Share" copies a link that opens the exact same route.
- **Long runs:** the map loads the whole area your distance needs before the list is final ("Still loading trails" shows until then). Trails alone are often split by roads, so if a long run finds nothing or only laps, tick "Include streets" (under More options, or the button in the list). Streets are drawn as thin grey lines.
- **Map:** drag, scroll or pinch to zoom, or use the arrow keys and +/-. The layers button switches between Map, Satellite and Plain. Press `/` to jump to the search box.

## Why the map loads faster now
Testing the public Overpass servers showed that almost all of the wait is queueing on the server, not data: a 3 km × 3 km area takes the same 4–30 s as a 1 km one, and each answer is only 10–50 KB compressed. The old page sent three separate queries (trails, street map, trees for shade) for every 1 km cell, about 36 requests for one search, two at a time, so a new area could take minutes. Now:

- **About 4 requests instead of about 36.** Cells are about 3 km, and each cell is a single query that returns trails, water and bathrooms together.
- **Base map from a tile server.** The background map comes from Esri map images, which appear instantly, instead of being built from OpenStreetMap data.
- **Fastest server first.** Requests are spread across several public servers (each allows about 2 at a time per visitor), and the server that answers fastest is tried first.
- **Backup on slow answers.** If an answer takes more than 8 s, the same request is also sent to a second server and the first answer wins. Servers that fail are rested for a while.
- **Trimmed answers.** `server.py` keeps only the fields the page uses before caching (about 30% smaller).
- **Routes appear early.** Routes are computed as soon as the first area arrives.
- **Caching.** Results are saved in the browser (14 days) and in `.cache/` (with `server.py`), so a repeat visit loads in about 0.3 s.

Measured from a home connection: a new area in south San Jose showed trails in about 4 s and finished in about 9 s with `server.py`, or about 15 s without it. A reload took 0.35 s.

## Honest limits
- **No shade estimate.** Trees are mapped too unevenly in OpenStreetMap to estimate shade reliably, so the app doesn't guess.
- **Water and bathrooms** are only as complete as OSM. Fountains that are off in winter or broken will still show.
- **Routes** come from a randomized search plus a waypoint method for long loops. Gaps under 35 m between path ends (usually road crossings) are joined automatically, so check crossings when you run. Scoring weights are in `findRoutes()`.
- **Elevation** comes from the free Open-Meteo service, which charges each point against a limit per network (600 a minute, 10,000 a day). The page snaps points to its ~90 m grid so routes share them, remembers them in the browser, waits until loading finishes, and when the service refuses it fills in the climb by itself once the wait is over. It never guesses.
- **Photos and reviews** are stored in this browser only. Sharing them between people needs a backend (Supabase or Firebase are easy options).
- **Map tiles:** Esri (map and satellite) are free for light, non-commercial use.
- Overpass is a shared free service. Be gentle with reloads; caching does most of the work.

## Settings for server.py (optional environment variables)
- `LONGRUN_OVERPASS`: comma-separated list of Overpass servers to use
- `LONGRUN_SLOTS`: requests at once per server (default 2, the public limit)
- `LONGRUN_HEDGE`: seconds before also asking a second server (default 8)
