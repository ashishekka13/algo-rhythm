# algo-rhythm release notes

## How versions work

- `main` is what production runs. Every merge of `staging` into `main` is a release and gets the next version
  number: a git tag `vX.Y` on the merge commit, deployed to production (`TAG=<commit> deploy/gcp.sh server`).
- **Minor** (v1.1 → v1.2): a release of new features and fixes from `staging`.
  **Patch** (v1.1 → v1.1.1): an urgent fix to production on its own.
  **Major** (v1 → v2): a change that breaks something users or other systems rely on.
- New work goes on `staging` and runs on the staging service first. Its notes collect under **Unreleased** below;
  at the merge, that heading becomes the new version and date.

---

## Unreleased

### Changed: mixing
- Fewer repeats: a song that just played loses points that fade over about 75 songs (2 hours), not a small amount for 30 songs.
  On New Year's Eve 38 of 125 plays were repeats, some after 25 minutes. A request still plays.
- A song is left where its singer can stop between two lines. 22 of the 23 blends that cut a line that night had no such place,
  and the planner did not look. Over 34 simulated nights that falls from about 20% to 7% of joins. A preference, not a rule.

## v1.5.1 (2026-12-31)

- Woh Ladki Jo (Baadshah), new in the library, blends on the beat instead of always echoing out: a second reading of its beats
  gave the same tempo (`tempo_fixes.json`).

## v1.5 (2026-12-30)

### Changed: mixing
- A song is now left where a verse or chorus ends, not only where a line does. Of 51 rated blends, 2 of 13 were smooth when
  25 s or more of singing was still to come, 21 of 38 otherwise. In 624 simulated joins that falls from 9% to 2%, and from 40%
  to none for the opening song (which may play up to 30 s longer for it), with the best bit, the joins and the play times
  about as good as before. A preference, not a rule.
- In a blend the old singer stops at the end of a verse if there is one, and sings on when the new singer comes in late.
- With no place to stop between lines, the old singer stops just before a line of the new song, not at once: a room heard the
  new words as too low under the old song at full volume.
- 11 songs marked "tempo uncertain" mix on the beat again instead of always echoing out: a second reading of their beats gave
  the same tempo, and neither wanders off the beat (`tempo_fixes.json`).
- Each blend records how well the drums of its two songs match (`groove`), so the votes can show how much that matters.

## v1.4 (2026-12-29)

### Changed: mixing
- Echo-outs are no longer abrupt: the old song fades out over 12 beats and the new one rises over 8.
- Songs get more time, popular ones most; only votes make one shorter. How long is no fixed rule: Gemini scores how long a room wants each song to go on, and
  votes move it. "Rough" now also asks whether the song before ended too soon or went on too long, and typed notes count.
- **Fix:** a singer in the middle of a line when a blend starts is no longer cut off (or let in) there, but at the end
  of the line. This was behind most "singing got cut" votes.
- In a blend the new singer can come in later, so the old one is not cut off at the start of the mix. Votes decide:
  of the first 39 rated blends, 14 of 23 with a later singer were smooth, 5 of 16 with an early one.
- The party report leaves out "Did the AI hear what the room heard?" when Gemini reviewed no joins.
- One Party button. Every song on the Peak button was on Party too; Ask the DJ still takes "peak".

## v1.3.1 (2026-12-29)

### Fixed: big screen
- "Mixing into" sits beside the join code, no longer over the cassette, which stays bright through a mix.
- The logo is drawn, not a picture, so it stays sharp on a TV.
- No Still button on the big screen; the host's Still TV switch does it. A slow computer holds a still picture until the next song.

## v1.3 (2026-12-29)

### Cassette + Orbit
- New parties open with a beat-synced cassette on the big screen. Hosts can choose Live Reels, Orbit or the existing visuals.
- The host and guest pages use a black theme. The low-power host and guests skip the visual renderer and song image loads.
- Guest requests can include a short, opt-in memory. The host can approve or hide it. Only approved notes appear
  during the requested play. The cassette distinguishes guest, host and DJ picks.

### New: the big screen follows the song itself
- The visuals now move on the song's real beats, through the blends too. Until now the page only guessed them from the
  BPM. `algo_rhythm/pulse.py` reads the planned timeline and sends the next 12 s with each state; the mix is untouched.
- The lights glow brighter while someone sings, stage lights swing on the downbeat in the livelier worlds, and light
  gathers toward the centre in the 8 s before a new song takes over.
- The song's artwork is clearly visible behind the text.
- When a requested song starts, the guest's name fills the screen for five seconds, then stays as the small tag.
- A big screen opened in the same browser as the host page follows its player directly. On another device it follows the
  server and can trail the sound slightly.

### New: guests choose how to join in
- The guest page shows every way to join in at once, with no tabs: request, react, rate, tap along and ask the DJ. One
  column on a phone, two on a laptop. While trivia is on, a note says so.
- **Tap along:** taps bloom in the big screen's visuals. They travel over the live connection and are added up
  every 2 s in one row per guest (`party_guests`), so a long night takes no more storage than a short one.
- **Wedding or sangeet**, picked on the start page: guests may join Ladkewale or Ladkiwale (the host can rename them under
  Party features), and the line between the two along the big screen's bottom edge moves with their taps, counted per person. No
  other party shows sides.
- **A card of the night** for every guest when the host ends the party: their taps, side, song and coins as a picture to
  share or save. It names no other guest. `GET /api/p/CODE/card`, only after the end.

### Changed: the host page
- **Party features** sit under Vibe, always in view: trivia, leaderboard, join QR, low power, visuals, the MC's location and
  a wedding's two sides. Coming up is in view too. **More** holds what played and the DJ's reasons.

### Fixed: songs that were always echoed out for an uncertain tempo
- 12 of the 27 flagged songs can blend again. Each was checked by ear and by a second beat tracker, and only songs where
  the two agree are in `tempo_fixes.json`: 6 had the right beats, 6 get new ones. The other 15 keep the echo-out.
- **Deploy:** run `python -m algo_rhythm.pipeline tempo` (a job) before the new server starts, with no party on: it analyses
  the 6 again. After any later run, restart the server: a running one keeps the beats it loaded.

### New: the DJ learns from the votes on its mixes
- Guests can rate the mixes too, not only the host. After "Rough" the page asks what felt off: the songs, the mix, or
  anything in their own words (Gemini sorts the words into the same reasons). Every part is optional.
- A mix called rough is made differently next time: another length (32 or 16 beats) and another part of the song. If the
  songs did not suit each other, that pair comes up less. A rough vote without a reason counts half to each.
- Kinds of joins that keep going rough (echo-outs, blends across a big tempo or key gap) are picked less. Votes from
  earlier parties count from the first day. A blend lasts 32 beats unless that same pair of songs was rated otherwise:
  rough votes on other pairs do not shorten it.
- The report shows how often the room tapped to the beat, at every party.

### Changed: guest page and big screen
- Guests: the rating comes before the request box, with songs to tap for those who do not want to type.
- Big screen: before the music the QR code fills the middle, with the site's address and the code to type; "Mixing into"
  names the song coming in; the text stands clear of the visuals; no DJ terms.

### Changed: vibe picker and host page
- Each vibe has its own icon, so Chill and Sad, and Romantic and Groove, are easy to tell apart.
- A tapped vibe shows it is switching until the server answers, and the page says a new vibe starts with the next songs.
- Phones: before the music starts the vibes come first and Play stays at the bottom of the screen.
- Fixed: Start over showed while it was not available; Play had square corners; a server error said the server could not
  be reached; the big screen cut off letters such as g and p.
- Easier to read and tap: brighter small text, a larger "Scan to request a song", 44 px header buttons on touch screens.

---

## v1.2 (2026-10-16)

Production: https://algo-rhythm.in (the commit tagged `v1.2`). Changes since v1.1:

### New: sign-up approval by email
- **A sign-up emails support** (support@algo-rhythm.in, forwarded by the Cloudflare Worker to everyone on its list)
  with the account's details and an **Approve** button. The button opens `/admin/approve`, which only shows the
  account (mail scanners open links); its own Approve button turns the account on. The link is signed for that one
  account and lasts 14 days. A failed email never fails a sign-up.
- **The approved user gets a "You're in" email** with a Start listening button, sent through Resend from
  no-reply@algo-rhythm.in (replies go to support@). Without the `resend-api-key` secret, no email is sent and
  nothing breaks.
- The sign-up dialog says "our team will approve it soon" instead of "24 hours"; the note under the password is gone.

### New: End session and the night's report
- **End session** (host header, top right; tap twice): the music stops for everyone, guests and the big screen see
  "That's a wrap", and the host lands on the report at `/p/CODE/report`. Nothing is deleted: the party, its plays,
  votes and reactions stay. Ending twice is harmless; an ended party can't be started again by Play or the player.
- **The report** (`algo_rhythm/report.py`, `static/report.html`): the night at a glance; a short write-up by Gemini;
  the energy of each song against the vibe, with the reactions on the same clock below; how every join was made;
  the night song by song (and as a table); joins the planner was sure of that the room voted down; how Gemini's
  scores of the joins compare with the room's votes (a 2x2 split, with a note when there are too few to say); the
  most-liked songs; the trivia leaderboard; and what the next party starts from (liked, turned down, by mood, joins
  to avoid, requests we couldn't play). Save as PDF, Copy link, Start another party.
- **Code counts every number; Gemini only writes prose over them,** and is told never to invent a number, song, time
  or name, nor to say the music sounded good. If Gemini is unavailable, the report shows the figures and says the
  write-up isn't available. Reloading the report makes no second Gemini call (the AI cache answers it).
- **Who can see it:** the host's browser (its party key), or the host's account signed in on another device. The key is
  never put in the address.
- `python -m tools.seed_report` seeds a finished demo party (`DEMO23`) for working on the page.

### Start page
- The logo sits top left with **"Your AI DJ"** as a small tagline under it; the rest stays centred.
- The welcome animation plays only when a page first opens, no longer on the host's first Play or a guest's Join.

### Host
- **Guest count in the header:** how many guests are connected right now ("3 guests"). Two tabs of one guest count
  once. Each server keeps the count in memory from its open connections; a small `party_presence` row per server
  adds them up when production runs several servers.
- **Leaderboard switch:** shows the trivia leaderboard on the big screen, on the right side. On screens under 900 px
  it stays hidden so it doesn't cover the music.
- **Ratings redesigned** as two cards: "This song" (👍 Love it / 👎 Not now) and "The last mix" (✨ Smooth / 🌀 Rough).
- "System log" is now **"Behind the brains"**, without the vote tally next to it.
- "Skip to transition" is now **"Jump to the mix"**.
- Removed: "Plays on this device" and the **Kaleidoscope** visual.

### When the host disconnects
- **The host's page loses its connection:** after 8 s the music pauses on the host's device and a dialog blocks the
  page ("Connection lost"). When the connection is back, the dialog closes and the music plays on from where it paused.
- **Guests and the big screen:** as soon as no host page is connected (or the host's player stops reporting for 20 s),
  the song's clock stops and, after 4 s (so a host reloading the page doesn't flash it), a dialog blocks the page:
  "The host is offline". It closes by itself when the host is back. Escape doesn't close it.
- The server slows its live updates for a party without its host to every 5 s, then every 30 s after 5 minutes, so an
  abandoned party costs almost nothing.

### Guests
- **Name and coins at the top:** tap the name to change it; the coins chip sits next to it. The request form no longer
  asks for a name.
- **Trivia is a small popup** at the bottom instead of a full-screen sheet. It closes as soon as you answer, and a
  small card shows your pick ("Locked in B: 2023"), then the result and the "Did you know?" fact.

### Big screen
- Only the song's name and film: no BPM, key, energy or mood. Removed "Up next" at the top, the energy meter, and
  the "Mixing now" text.
- With the leaderboard on, the trivia card moves left to make room for it.

---

## v1.1 (2026-10-16)

Production: https://algo-rhythm.in (the commit tagged `v1.1`). Changes since v1.0:

### New: logo and welcome animation
- **The logo:** "alg", a **rose record** for the o, a **teal beat line** for the hyphen, "rhythm" (rose `#e8679a`,
  teal `#2dd4bf`, on `#0e0e10`). It's in every page header (start page, host, guests, big screen).
- **Icons:** a favicon, the iPhone home-screen icon, Android icons (including a maskable one), and a web app manifest,
  so "Add to Home Screen" shows the logo and name. The logo's font is a 4 KB subset of Bricolage Grotesque (free
  licence), served by the app itself.
- **A welcome animation when the app opens,** about 1.6 s, once per browser session:
  - the record spins in, the beat line draws across, and "rhythm" lands on the downbeat;
  - a tap skips it, Reduce Motion gets a still fade, and the page loads underneath meanwhile.
- **A "ta-dum" with the reveal,** made in the browser with no audio file: a soft "ta" as the record lands, then a deep
  "DUM" with a warm chord and a reverb tail as "rhythm" lands. Browsers allow sound only after a tap, so:
  - on the host's **first Play** of a party, the reveal and the "ta-dum" play through the party's speakers, then the
    music starts;
  - when a guest taps **Join the party**, the reveal plays on their phone with a softer "ta-dum";
  - when a page first opens, the reveal makes a sound only where the browser already allows it.

### New: staging environment
- A separate Cloud Run service, `algorythm-web-staging`, deployed from the `staging` branch.
- Its own database, `algorhythm_web_staging`: a copy of production's song library and host accounts, without
  production's parties. Refresh it with `STAGE=staging deploy/gcp.sh staging-db`.
- `deploy/gcp.sh` takes `STAGE=staging` for the server and CORS. Bucket CORS updates now add to the allowed
  origins instead of replacing them. The analysis jobs stay production-only.

### Host page performance
- **Low-power mode, on by default:** the host page no longer runs the light-garden animation, blurred background,
  glass blur or other animations. Main-thread CPU while playing dropped from 72% to 2–5% of a core.
- A **Low power** switch in the header turns the visuals back on; each browser remembers the choice. The big screen
  keeps its full visuals.
- **Guest phones run light too, always:** no light-garden animation, blurred background, glass blur or moving art.
  The page's CPU in Chromium at phone size dropped from 76% to 1% of a core, and the jitter is gone. The busy spinner
  and the listening dot still animate.

### Song selection: nights no longer start alike
- **The opening song varies:** a weighted pick among the good openers (within 0.25 of the best), not always the
  same one.
- **Near-ties for the next song vary too;** a clearly better transition still always wins.
- **A new party knows its host's last 7 days** and holds back songs played recently.
- On the real library: 40 new parties opened with 8 different songs. One host's 5 parties in a row repeated only
  2 songs out of 25, and transitions stayed as smooth (average match 0.66, against 0.60 before).

### Big screen
- **QR on big screen** switch on the host page shows or hides the join QR code and party code on the big screen,
  live (within about 0.1 s). Only the host can change it.

### Guest and host fixes
- **Talk to the DJ responds on phones:**
  - Send shows a spinner and "Sending", and extra taps don't send the message twice.
  - Speak shows when it's listening.
  - Every button visibly reacts to a tap.
- **No more long waits when Gemini is busy:** the server answers within 8 s, using the simple keyword rules if
  needed. The reply says why ("the AI is busy / took too long / is unavailable"), and the message stays in the box
  to send again.
- **Play/Pause stays in one place:** it no longer changes size or moves when music starts, pauses or resumes.
- **Guests are asked their name** when they join. It shows with their song requests; returning guests aren't asked
  again.
- **Reloading the host page mid-party works:** no more "Could not load audio … decodeAudioData" error. The main
  button says **Play here** and resumes from where the party is.

### AI MC
- **Knows where the party is:**
  - The host's city and country are guessed from their connection (free DB-IP City Lite database; the IP itself
    isn't kept).
  - Well-known cities are named ("What's up Bengaluru"), otherwise the country.
  - The host can change it in **MC location** on the host page.
- **Fresh lines written for the moment** by Gemini: place, energy and mood, a rising vibe, and unlike recent lines.
  Each line is checked: no song names, no other places, no names in general lines, nothing rude, at most 10 words.
- **Line library with reuse:**
  - Every spoken line is kept (`mc_lines`) with how it may be reused: anywhere, only at that place, or (dedications)
    only in its own party.
  - A party never hears a line twice, and a host doesn't hear the same line again within 7 days (`mc_plays`).
  - About a third of lines are new, the rest are reused recordings: less cost and waiting, and the MC keeps talking
    when Gemini is busy.
- **Dedications:**
  - "Dedicate it to Ishan" in Talk to the DJ (guests too) becomes a short MC line, said by name over that song's
    start.
  - If the song starts with singing and there's no gap, the MC says "That one was for Ishan!" at the next
    transition.
- **Fix:** one failed speech request no longer silences the MC until the next deploy; the voice is tried again
  after 5 minutes.

### New: song trivia
- **One multiple-choice question per song on the big screen; guests answer on their phones for coins.** The host
  turns it on with the **Trivia** switch (off by default).
- **The round:**
  - the question opens 30 s into the song and takes answers for 20 s;
  - a 10 s reveal shows the right option, how many got it, a "Did you know?" fact and the top-5 leaderboard;
  - it follows the playhead, so pausing pauses the round;
  - songs whose part is too short get no round.
- **Questions:** about 1 in 4 from our own song data (who sings it, the year), 3 in 4 lesser-known facts from
  Gemini, written ahead of time by the `trivia` job. No AI runs during a party. Gemini's questions are checked and
  dropped if Gemini isn't sure, if the answer is on screen, or if the question gives it away.
- **Blind re-check of every Gemini fact:** Gemini answers the question again without seeing the answer, 3 times with
  the options in a new order each time. The fact is kept only if it's right every time and never flagged as
  ambiguous. This catches wrong and ambiguous questions; in a first sample, about a quarter were one or the other.
  `--refresh` writes and checks the facts again for every song.
- **Scoring on the server:**
  - 10 coins for a right answer, +5 within the first 5 s;
  - one answer per guest per question, and late answers are refused;
  - the right option never reaches a screen before the reveal, and a guest's coins don't show right or wrong until
    then;
  - coins are per party, shown on each guest's phone: in the question sheet, and as a coin chip beside **Live** at the
    top of the page (it appears once the host turns trivia on).
- **Smooth on phones:**
  - the question is a sheet that slides up over the page, so nothing underneath moves;
  - its buttons are made once per question, so a tap can't land on a replaced button;
  - the countdown runs on the phone and goes down a second at a time;
  - answers no longer push an update to every screen;
  - a refused answer stays locked, with the reason shown.
- New tables `song_trivia` and `trivia_answers`; a `trivia` job (production, plus a staging copy); endpoints
  `POST /api/p/CODE/trivia` (host switch), `POST /api/p/CODE/answer` and `GET /api/p/CODE/coins`.

### Performance and capacity
- **No more slow memory growth:**
  - Files the server makes (transition clips, MC voices, overlap audio) are deleted locally once uploaded.
  - Songs fetched from the bucket are kept up to 1 GB, least recently used out first. On Cloud Run the disk is the
    instance's memory, so a long night used to fill it until the instance crashed.
- **Faster transitions:**
  - A blend's stretches (2, or 6 with a vocal swap) run side by side.
  - When the planned part of a song fails its checks, the other parts are tried side by side, and the first that
    passes in order still wins. The audio is bit-identical to before.
  - Locally the 5-transition test set took 13.9 s instead of 19.1 s.
- **Production server:** gen2 runtime, 4 vCPU, 250 open connections per instance (was 40), two transitions prepared
  at once. Measured on 4 vCPU: median 7.2 s per transition, 90th percentile 18.6 s, worst 42 s (was 12.7, 43 and 71 s).
  Staging stays small: one instance, 2 vCPU.
- **Fewer database calls:** the host's and guests' live views are built from one read per second per party. The
  connection pool is sized for a database that production and staging share.
- **Ready for more than one instance:** a change on one instance reaches screens on another at once through
  PostgreSQL `LISTEN/NOTIFY` (0.02 s in the two-process test). The instance limit stays at 1 until the database tier
  is raised (`db-f1-micro` allows 25 connections, about 22 already in use).

### New: algo-rhythm.in
- **The app has its own address:** https://algo-rhythm.in (production) and https://staging.algo-rhythm.in (staging).
  `www.algo-rhythm.in` redirects to the root. The `run.app` addresses still work.
- Cloud Run has no custom domains in `asia-south1`, so a Cloudflare Worker (`deploy/cloudflare/worker.js`, set up by
  `deploy/cloudflare.sh`) forwards each request to the service, WebSockets included. GoDaddy is the registrar;
  Cloudflare runs DNS.
- The server believes the Worker's visitor address and public host only when they come with `EDGE_SECRET`, a secret
  the Worker and both services share. So sign-in rate limits see real visitors, and QR codes show `algo-rhythm.in`.
- Both addresses are allowed in the bucket's CORS, so audio loads from either.

### Under the hood
- New tables `mc_lines` and `mc_plays`.
- New endpoints: `POST /api/p/CODE/location` and `POST /api/p/CODE/screen`. `/talk` takes the guest's `name`.
- Gemini prompt versions `talk-v4` (dedications) and `mc-line-v1`.
- New tests: `test_variety`, `test_mc_lines`, `test_instances`, `test_trivia`, plus additions to `test_bugs`, `test_web`, `test_mc` and the jsdom
  and Chromium UI tests.

---

## v1.0 (2026-10-15)

The first release of the web app (production revision `algo-rhythm-web-00011`, commit `f731797`):
- A stateless server on Cloud Run with Cloud SQL. The host's browser plays and mixes, and each transition is
  rendered by the server with pitch-preserving stretching.
- Live updates over WebSockets, a QR code to join, and host accounts (sign-in to host; new accounts wait for
  approval).
- Gemini through a service account, Cloud Run jobs for analysis, song details and art.
- The Bugs.md fixes:
  - faster, lighter transition renders (window-only reads, window cache, two renders at a time, `grid_slip` only
    when needed);
  - per-song vibe ranks;
  - Gemini answers matched by row number;
  - an absolute floor for vocal activity and for voice gates.
