# Longrun (prototype)

Plan a run by time or distance. Longrun finds loops and out-and-backs from your start point that pass drinking water and bathrooms (from OpenStreetMap), and shows elevation, turn-by-turn notes, photos and reviews for each route. One page, no installs, no build step.

## Run it
`index.html` is the whole app and works on any static host (GitHub Pages, Netlify, …) or locally:

1. In the terminal: `python3 server.py` (or `python3 -m http.server 8000`)
2. Open http://localhost:8000 (in a Codespace: "Ports" tab, globe icon next to port 8000).

`server.py` is optional. It caches place search and the Overpass backup (see below); the map data itself comes straight from a tile CDN either way, so a static host is just as fast.

## Using it
- **Search** a city, park or trail. Suggestions appear as you type; results near the map you're looking at come first. Click the empty box for your last five places. Coordinates, a Google Maps link or a Longrun link pasted there work too. Or press **Near me**.
- **Your run:** choose **Time** or **Distance**, drag the slider or press − and +, and pick **mi** or **km**. Your pace is one line; “Change” opens it (type it, or tap Walk / Easy jog / Steady / Fast), and it stays open next time if you leave it open. Settings are remembered in your browser.
- **Routes:** up to three different options, each a **loop**, an **out and back**, or (in parks too small for one long loop) **2 or 3 laps** of a shorter loop, each with a small drawing of its shape, distance, time at your pace, its main trails, and its water stops, bathrooms and climb in words (or “No water” and “No bathroom”), plus what sets it apart from the others (like “Most water stops”). On a phone, the arrow in the bottom bar goes through the routes on the map. On a bigger screen, click the chosen card again for its details. Hover a card to preview it on the map; "Shuffle" finds new ones. The same place and settings give the same routes (on a slow phone, a very long run may show fewer extra options so the page doesn't freeze).
- **Compare:** shows the routes side by side (time, distance, climb, water stops, longest stretch without water, bathrooms, and share on trails when streets are included). A word marks the best value when the difference is real, and tapping a route at the top chooses it. Flat or hilly is only marked as better if you asked for it under Prioritize.
- **Water and bathroom options:** a fountain counts when the route passes within about 35 m. Out-and-backs also try turning around right at a fountain near the halfway point, so you get water at the far end. If no route meets your options, the closest ones are shown with a note instead of nothing.
- **Start somewhere else:** click a trail and press "Start routes here", or click any empty spot on the map and press "Start here".
- **Route details:** an elevation chart (hover or use the arrow keys, and a dot follows along on the map), plus an "Along the way" list with left and right turns, showing when you reach each trail, water stop, bathroom and turnaround, and how far the next water is. A line above the chart shows the distance from the start to the first water, between stops, and from the last one to the finish; the longest of these is the Dry stretch. Drops on the elevation chart mark water.
- **Run with your phone:** on a phone or tablet, "Start this run" follows you on the map with the next turn (spoken too), distance left, time and pace, and tells you your time for each mile or kilometer. Until you reach the start, the map keeps you and the start in view with a dotted line between them. Each turn is said twice (about 250 ft ahead, then at the turn) and stays on the screen until you've taken it. It also shows how far the next water and bathroom are, and says so when you leave the route, go the wrong way round, forget to resume, or the GPS signal is too weak for turns. "End run" asks first and can take you back to the start the shortest way along the paths; after ending, "Continue this run" undoes a mistake. Finished runs are listed under **Your runs**, in this browser only unless a signed-in person turns on "Keep my past runs in my account" (stored as one `~runs` row in `routes`). Right after a run you can download its track as GPX for Strava; the track and the mile times aren't kept after the page closes. If the phone closes the page in the middle of a run, opening Longrun again within 3 hours offers to continue it (`lr:cur` and `lr:tr` in the browser's storage, removed when the run ends).
- **Hills:** "Prioritize" can put the flattest or hilliest routes first. "Run it the other way" flips a loop.
- **First visit:** a short card says what Longrun does, with “Use my location” and “Search a place”. The map opens on a park in the biggest city of the visitor's time zone (`ZONE` in `index.html`) as an example, and on a phone it is a little shorter while the card shows. "Start this run" and the weather appear once you’ve picked a place or closed the card. Closing it is remembered in the browser (`lr:seen`).
- **Search engines and link previews:** the description, canonical address and preview picture (`share.png`) are in the page's `<head>`; `robots.txt` and `sitemap.xml` point to the Cloudflare address. Change all of them if the address changes.
- **Weather and daylight:** the plan shows the weather and sunset at the start and when you'd be back if you left now, and warns you if you'd finish in the dark, get rained on, or run in extreme heat or cold.
- **Install it:** open the site on your phone and choose "Add to Home Screen". It opens without a signal and can still plan routes in areas you've looked at in the last 14 days (the background map needs a signal). On a slow connection a repeat visit opens the saved page right away, and a new version shows up on the next visit.
- **Take it with you:** "Send to watch" downloads the route as a GPX file with water and bathroom waypoints (works with Garmin, Coros, Strava, Apple Watch apps, etc.). On an iPhone it opens the share sheet, so the file can go straight into the watch app. "Share" copies a link that opens the exact same route.
- **Settings:** the gear in the header (or your picture, once signed in). Anyone can set units, map style, a usual run that every visit starts with, and what the voice says on a run, see whether location is allowed, and clear saved trails or everything kept in the browser. Appearance, background color, text size, stronger contrast and less motion need sign-in; until then they follow the device.
- **Saved routes:** "Save" on a route keeps it under **Saved routes** in the side panel; tapping it later reopens the exact same route with the same settings. Swipe a saved route or a past run to the left to remove it. Saved routes live in this browser (no account), like photos and reviews. A saved route is a plan and keeps the start point and full path; a past run keeps only the date, distance, time and route name. The page says so under each list, and says beside Share that anyone with the link can see the route and where it starts. "Open them on another device" makes one link holding all of them; opening it on your phone adds them there.
- **Long runs:** the map loads the whole area your distance needs (up to about 6 km around the start) before showing any routes, so the list doesn't change after it appears. Long loops are planned to hop from fountain to fountain spread around the whole loop (and past a bathroom if you ask for one), not just near the start. Trails alone are often split by roads, so if a long run finds nothing or only laps, tick "Include streets" (under More options, or the button in the list). Streets, including main roads, are drawn as thin grey lines.
- **Reloading:** the route on screen, its start and the place on the page come back after a reload, a trip to the privacy page, or a phone closing the tab (kept in the tab only, for up to 12 hours).
- **Can't reach the map servers?** Loading stops after 45 seconds with nothing new (20 if half the map is already here). The page then says what's missing and offers "Try again" or "Retry missing areas"; it also tries by itself when the signal is back. A shared or saved route whose map pieces are missing opens after the retry.
- **Nothing found?** The list suggests the biggest named trails around where you searched.
- **Map:** drag, scroll, pinch or double-tap to zoom, or use the arrow keys and +/-. Tap a fountain or bathroom to see whether it's on your route and when you get there, and to report a problem (“Report” in Along the way does the same). The report opens OpenStreetMap's note page at that spot, and you write and send the note there. “Don’t count it” leaves a stop out of routes on this device for 90 days (`lr:off` in the browser's storage): it stays on the map crossed out, and the route details list what you've marked, with “Count it again”. Shared links don't carry these marks. Paths too short or cut off to run on are drawn faintly. Trails load by themselves while you move the map (pieces just ahead of where you're heading are fetched early and drawn right away; they're joined into the route network once the map rests); your start and routes stay put until you tap a new trail. The layers button switches between Map (a quiet gray map, dark in dark mode, so trails stand out), Topo (hills and parks), Satellite and Plain. Map tiles load a little finer on retina screens so they stay sharp, and zoomed in past street level the Map style switches to a grayed street map so it never goes blurry. Press `/` to jump to the search box.
- **Reading the map:** the route is orange with a dark edge; arrows show the way, and a line down the middle means you run that part in both directions. Filled drops and WC signs are on your route; small hollow ones are only nearby. Water is always round and bathrooms square, so they don't depend on color. Trail names appear as you zoom in.

## Where the map data comes from
Trails, water and bathrooms come from OpenStreetMap, through **OpenFreeMap's vector tiles** (free, no key, no rate limits). The page reads them directly (zoom 14, about 2 km per tile, about 100 KB each) and rebuilds a routable path network:

- Lines cut at tile edges are joined again, and junctions the tiles simplified away are restored.
- Trail names come from the tiles' name layer (paths only take path names, so a sidewalk never borrows its street's name and passes for a trail).
- Sidewalks aren't tagged in the tiles, so an unnamed footway running alongside a road (within 15–36 m of its centre line, depending on the road) is treated as a sidewalk and left out, and leftover scraps under 150 m are dropped. Unnamed pieces that are still under a quarter mile after short gaps are joined (sidewalk and crosswalk bits) are left off the map too.
- A tile that sends nothing for 10 seconds counts as failed, and after three failures in a row the page uses only the backup for 30 seconds.
- Tiles are saved in the browser for 14 days, and "Include streets" uses the same tiles (no new download).

Why: the public **Overpass** servers the page used before were overloaded (late 2026, testing from a browser): every one of them timed out, returned errors, or only accepted whitelisted users, so a new area took 1–5 minutes or failed. Measured with no `server.py`: Green Lake in Seattle went from 81 s to 1.7 s, and a 20 km street run in south San Jose from 123 s to under 1 s.

Overpass is still the **backup**: if the tile server can't be reached, each missing tile is asked from Overpass instead (slow, but it works). `server.py` helps there: it spreads requests across Overpass servers, starts a second one when an answer is slow, and caches answers in `.cache/`.

## Honest limits
- **No shade estimate.** Trees are mapped too unevenly in OpenStreetMap to estimate shade reliably, so the app doesn't guess.
- **Water and bathrooms** are only as complete as OSM. Fountains that are off in winter or broken still show until someone updates OpenStreetMap or you mark them on your device. Where few are mapped (central Philadelphia has under 20 within reach), a 15-mile route can still have a 7-mile stretch without water.
- **Sidewalk detection** is a rule of thumb (see above): an unnamed path right next to a road can be dropped, and a sidewalk far from its road can stay.
- **Routes** come from a randomized search plus two waypoint methods for long loops (one through trail ends, one hopping between fountains). Loops prefer fresh paths on the way back, and dead ends and tiny circles are cut out; a detour to a fountain is only kept when you ask for water or a bathroom, and a loop with a dead end is only offered when there aren't three clean options. Only the map area the run needs is searched, so looking around the map doesn't change the routes. If nothing fits at an automatically chosen start, the closest bigger trail network is used. Gaps under 35 m between path ends (usually road crossings) are joined automatically, so check crossings when you run. Scoring weights are in `findRoutes()`.
- **Elevation** comes from the open [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) on AWS (no key, no request limit), read in the browser. Open-Meteo is the backup where a tile can't be read; it allows each network about 10,000 points a day. Heights are read every 0.05 mile whatever the length, and rises under 8 ft aren't counted as climbing. Outside the US the heights include some building and tree noise, so climbs there can read high.
- **Run mode only gives directions while the screen is on.** Phones stop sharing location with websites when they lock, so the page asks the phone to keep the screen on. After a lock it finds your place on the route again and counts the distance along the route, expecting you kept your pace. Distance is measured along the route, not between raw GPS points, and small steps back are ignored, so weak GPS adds very little. Where paths run a few steps apart (Boston Common) and the signal is weak, a run can still come out about 5% short. For a run with the phone locked in a pocket, send the route to a watch or a GPS app.
- **Reviews and photos** on a named trail are public once `supabase/reviews.sql` has been run (see Accounts). Without sign-in set up, saved routes stay in this browser.
- **Map tiles:** Esri (map, topo and satellite) are free for light, non-commercial use. OpenFreeMap asks for attribution, which is shown on the map.
- Overpass is a shared free service, used only as a backup. Be gentle with reloads; caching does most of the work.

## Settings for server.py (optional environment variables)
- `LONGRUN_OVERPASS`: comma-separated list of Overpass servers to use
- `LONGRUN_SLOTS`: requests at once per server (default 2, the public limit)
- `LONGRUN_HEDGE`: seconds before also asking a second server (default 8)

## Accounts (sign in with Google, Apple or email)

Sign-in is off until it's set up, and until then the site works as before. Once it's on, people must sign in to use **Send to watch** and **Save**. They can also sign in any time from the header, and their saved routes then sync to every device. Clicking their picture in the header opens **Settings**: username, picture (their Google one by default), light or dark, background color, text size, contrast, motion, units, map style, voice, usual run, and downloading or deleting their data. A change made without a signal is sent the next time the account can be reached. These are kept in the same `routes` table, in one row per person.

1. Create a free project at [supabase.com](https://supabase.com). Copy the Project URL (**Connect**) and the publishable key (**Project Settings → API Keys**; never the secret key) into `const AUTH={url:'',key:''}` in `index.html`.
2. In **Authentication → URL Configuration**, set the Site URL to your site's address, and add it under Redirect URLs.
3. In **Authentication → Providers**, turn on Google (needs an OAuth client from Google Cloud Console: list each site address under Authorized JavaScript origins, and put its client ID in `const GOOGLE` in `index.html`) and Apple (needs an Apple Developer account). Email sign-in links work with no setup. The Google and Apple buttons appear by themselves once each is turned on.
4. In the **SQL editor**, run:

```sql
create table routes (
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  h text not null, data jsonb not null, created_at timestamptz default now(),
  primary key (user_id, h));
alter table routes enable row level security;
create policy "own routes" on routes for all using (auth.uid() = user_id) with check (auth.uid() = user_id);
```

### Public trail reviews and photos

1. Paste all of `supabase/reviews.sql` into the **SQL Editor** and run it (safe to run again).
2. Make yourself an admin (sign in to the app once first), using the email you sign in with:

```sql
insert into trail_admins select id from auth.users where email = 'you@example.com' on conflict do nothing;
```

Anyone can read posts; signed-in people can post. Reviews show right away, and one is hidden once three people report it. Photos wait until an admin approves them in **Settings → Posts to check**; a dot on your picture means something is waiting. Limits per person per day: 10 reviews, 10 photos, 30 reports.

**Email alerts (optional).** `supabase/alerts.sql` emails you when photos are waiting or a post was hidden after reports: one summary, checked every 15 minutes. It sends through [Resend](https://resend.com) (free; without your own domain it can only email the address of your Resend account). In Supabase **Integrations → Vault**, add the secrets `resend_key` and `alert_email`, then run the file in the SQL Editor. To stop the alerts, run `select cron.unschedule('trail-alerts');`.
