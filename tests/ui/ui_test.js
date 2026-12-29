// Tests the page (algo_rhythm/static/live.html: the host at /p/CODE/host, guests at /p/CODE, the big screen at /p/CODE/screen)
// against fake server data in a simulated browser. The checks below still say "/", "/guest", "/presenter" and "/songs";
// open() maps them onto the party routes and the /api paths, and records a host key header as {host: true}.
// Setup once:  npm install jsdom@22 (anywhere; Node 16+)      Run:  NODE_PATH=<that node_modules> node tests/ui/ui_test.js
// The real browser and the real server: tests/ui/player_browser.py.
const { JSDOM, VirtualConsole } = require("jsdom");
const fs = require("fs");
const STATIC = require("path").join(__dirname, "..", "..", "algo_rhythm", "static");
// jsdom does not fetch scripts here, so the visual engine (static/visuals.js) is inlined where the page loads it
const inline = (page, name) => {
  const tag = `<script src="/static/${name}"></script>`;
  if (!page.includes(tag)) throw new Error(`live.html no longer loads /static/${name}`);
  return page.replace(tag, () => `<script>${fs.readFileSync(require("path").join(STATIC, name), "utf8")}</script>`);
};
const html = inline(inline(inline(fs.readFileSync(require("path").join(STATIC, "live.html"), "utf8"), "visuals.js"), "player.js"), "cassette.js");
const CODE = "TESTAB", ROUTES = {"/": `/p/${CODE}/host`, "/guest": `/p/${CODE}`, "/presenter": `/p/${CODE}/screen`};
// the page's own URLs -> the ones these checks were written against
const plain = url => url.replace(new RegExp(`^/api/p/${CODE}`), "").replace(/^\/api/, "");

const entry = (name, extra = {}) => ({name, bpm: 97, key: "10B", energy: "low", mood: "bright/laid-back", kind: "blend", match: 0.72, request: false, status: "planned", ...extra});
const base = {api: 3, status: "playing", level: "low", levels: ["low","medium","high","max"], now: entry("Behti Hawa Sa Tha Woh - 3 Idiots"),
  position_s: 38.4, length_s: 70, mixing: null, next: [entry("Kabira Encore - YJHD", {status: "locked"}), entry("Tum Hi Ho", {request: true, kind: "echo", match: 0.31})],
  requests: [], history: ["Baarishein - Anuv Jain"], log: ["02:10:00  vibe set to low"]};
const wait = ms => new Promise(r => setTimeout(r, ms));

// Opens the page at `path` with a fake server. Collects script errors (jsdom's "not implemented" canvas notice is expected and ignored).
function open(path, fetchFn, setup) {
  const errors = [], vc = new VirtualConsole();
  vc.on("jsdomError", e => { if (!/Not implemented/.test(e.message)) errors.push(e.message); });
  const [route, query] = path.split("?");
  const dom = new JSDOM(html, {runScripts: "dangerously", pretendToBeVisual: true, url: "http://127.0.0.1:8765" + (ROUTES[route] || route) + (query ? "?" + query : ""), virtualConsole: vc,
    beforeParse(w) {
      w.fetch = (url, opt) => {
        if (opt && opt.method === "POST" && opt.body && opt.headers && opt.headers["X-Host-Key"]) {
          const b = JSON.parse(opt.body); b.host = true; opt = {...opt, body: JSON.stringify(b)};
        }
        // an answer that arrives after the check closed the window is dropped (the page is gone)
        const gone = () => new Promise(() => {});
        return Promise.resolve(fetchFn(plain(url), opt)).then(v => (w.document ? v : gone()), e => { if (!w.document) return gone(); throw e; });
      };
      w.navigator.sendBeacon = (url, blob) => { w.beacons = (w.beacons || 0) + 1; return true; };
      w.WebSocket = class { constructor() { this.readyState = 0; } send() {} close() {} };   // live updates: the checks feed /state instead
      w.localStorage.setItem(`algo-host-${CODE}`, "host-key-for-tests");                 // this browser started the party
      if (setup) setup(w);
    }});
  return {dom, errors, D: dom.window.document};
}

async function load(stateFn, {failState = false, path = "/"} = {}) {
  const {dom, errors, D} = open(path, async (url) => {
    if (url === "/songs") return {ok: true, json: async () => [{file: "a.mp3", name: "Tum Hi Ho - Aashiqui 2", mood: "moody/laid-back"}]};
    if (failState) throw new Error("network down");
    return {ok: true, json: async () => stateFn()};
  });
  await wait(300);
  const t = id => D.getElementById(id), txt = id => t(id) ? t(id).textContent.replace(/\s+/g, " ").trim() : null;
  const out = {levels: t("levels") ? [...t("levels").children].map(b => b.textContent + (b.classList.contains("on") ? "*" : "")) : [],
    transport: txt("transport"), now: txt("now"), sub: txt("nowsub"), info: txt("nowinfo"), status: txt("statusline"),
    next: t("journey") ? [...t("journey").children].map(c => c.textContent.replace(/\s+/g, " ")) : [],
    blend: txt("blend"), stale: !t("stale").hidden, conn: t("conn").hidden ? "" : t("conn").textContent, err: txt("err"),
    history: txt("history"), holding: txt("holding"), up: t("upnext") && !t("upnext").hidden ? txt("upnext") : "", meter: txt("meterlabel"),
    meterOn: t("meter") ? t("meter").querySelectorAll(".on").length : 0, htmlClass: D.documentElement.className,
    beat: D.documentElement.style.getPropertyValue("--beat"), tabs: !!D.querySelector("nav.tabs"), q: !!t("q"), talk: !!t("talk"),
    garden: t("garden") ? t("garden").getAttribute("aria-label") : null, errors};
  dom.window.dispatchEvent(new dom.window.Event("pagehide"));
  out.beacons = dom.window.beacons || 0;
  dom.window.close();
  return out;
}
let failures = 0;
const check = (name, cond, detail) => { if (!cond) { failures++; } console.log(`${cond ? "PASS" : "FAIL"}  ${name}${cond ? "" : "  -> " + JSON.stringify(detail)}`); };

(async () => {
  let o = await load(() => base);
  check("normal: shows the playing song title and film", o.now === "Behti Hawa Sa Tha Woh" && o.sub === "3 Idiots", [o.now, o.sub]);
  check("normal: info line uses energy word (not 0%)", /energy low/.test(o.info), o.info);
  check("normal: 5 vibe buttons, none lit when the level+mood pair is not a vibe", o.levels.join() === "chill,sad,romantic,groove,party", o.levels);
  check("normal: energy theme class and --beat from the BPM", /\be-low\b/.test(o.htmlClass) && o.beat === "0.619s" && !/loading/.test(o.htmlClass), [o.htmlClass, o.beat]);
  // this page never started its audio (as after a reload mid-party): the main button offers to play here, not Pause
  check("normal: on a host page that is not playing yet, the button says Play here", o.transport === "Play here", o.transport);
  check("normal: journey has 2 cards with a request and an echo-out tag", o.next.length === 2 && /request/.test(o.next[1]) && /echo-out/.test(o.next[1]) && /match 0.31/.test(o.next[1]), o.next);
  check("normal: locked song marked ready", /ready/.test(o.next[0]), o.next[0]);
  check("normal: blend bar counts down to the next song", /Behti Hawa.*Blend in ?0:31.*Kabira Encore/.test(o.blend), o.blend);
  check("normal: status line names what comes next", /Up next: Kabira Encore, as a blend/.test(o.status), o.status);
  check("normal: no banners, no script errors", !o.stale && o.conn === "" && o.err === "" && !o.errors.length, o);
  check("admin: view tabs, talk and request shown; garden has a label", o.tabs && o.talk && o.q && /decorative/.test(o.garden), o);
  check("admin: closing the tab no longer stops anything (no goodbye beacon)", o.beacons === 0, o.beacons);

  o = await load(() => ({...base, mixing: {from: "Behti Hawa Sa Tha Woh - 3 Idiots", to: "Kabira Encore - YJHD", kind: "blend", progress: 0.4}}));
  check("mixing: blend bar says blending now with both songs and 40%", /Behti Hawa.*Blending now ?40%.*Kabira Encore/.test(o.blend), o.blend);
  check("mixing: status line says blending", /Blending Behti Hawa Sa Tha Woh into Kabira Encore/.test(o.status), o.status);
  o = await load(() => ({...base, mixing: {from: "A - x", to: "B - y", kind: "echo", progress: 0.2}}));
  check("mixing: echo-out labelled honestly", /Echo-out now/.test(o.blend) && /Echoing out of A into B/.test(o.status), [o.blend, o.status]);

  o = await load(() => ({...base, status: "idle", now: null, next: [], position_s: 0, length_s: 0, history: [], log: []}));
  check("idle: Play button, Warming up, buttons still there", o.transport === "Play" && o.now === "Warming up…" && o.levels.length === 5, o);
  check("idle: status line tells you what to do", /press Play/.test(o.status), o.status);
  check("idle: queue explains itself", /after you press Play/.test(o.next.join()), o.next);

  o = await load(() => ({...base, status: "paused"}));
  check("paused: on a host page that is not playing yet, the button says Play here", o.transport === "Play here", o.transport);

  // new page, OLD server (no api field, no history)
  const old = {...base}; delete old.api; delete old.history;
  o = await load(() => old);
  check("old server: asks for a reload instead of half-drawing", o.stale, o);
  check("old server: vibe buttons still drawn", o.levels.length === 5, o.levels);
  check("old server: does NOT claim the connection was lost", o.conn === "", o.conn);

  // a missing field must not blank the other sections
  const partial = {...base}; delete partial.history;
  o = await load(() => partial);
  check("missing field: other sections still draw", o.now === "Behti Hawa Sa Tha Woh" && o.next.length === 2 && o.levels.length === 5, o);
  check("missing field: tells the user which part broke", /Display problem/.test(o.err), o.err);

  o = await load(() => base, {failState: true});
  check("network down: says reconnecting, buttons still there", /Cannot reach.*Reconnecting/.test(o.conn) && o.levels.length === 5, o);

  // guest and presenter: render from a fake /state, read-only parts only, never send the goodbye beacon
  o = await load(() => ({...base, level: "high", mood: "party", vibe: "party"}));
  check("vibe: 'party' lit, holding line names it with its energy", o.levels.join() === "chill,sad,romantic,groove,party*"
    && /Holding party \(high energy\)/.test(o.holding), [o.levels, o.holding]);
  o = await load(() => ({...base, status: "idle", now: null, next: [], level: "medium", mood: "auto", vibe: null}));
  check("idle, no vibe: says so", /No vibe picked yet/.test(o.holding), o.holding);
  {
    let answer; const idle = {...base, status: "idle", now: null, next: [], level: "medium", mood: "auto", vibe: null};
    const {dom, D} = open("/", async url => url === "/songs" ? {ok: true, json: async () => []}
      : url === "/vibe" ? new Promise(r => { answer = r; }) : {ok: true, json: async () => idle});
    await wait(300);
    const b = D.querySelector('.lvl[data-v="party"]');
    check("Start over is hidden while idle", D.getElementById("restart").classList.contains("reserve"));
    b.click(); await wait(20);
    check("vibe tap: busy until the server answers", b.getAttribute("aria-busy") === "true" && /Switching to party/.test(D.getElementById("holding").textContent), D.getElementById("holding").textContent);
    answer({ok: false, json: async () => { throw new SyntaxError("not JSON"); }}); await wait(20);
    check("vibe tap: a server crash is not called a lost connection, and the button is free again", b.getAttribute("aria-busy") === "false"
      && /hit a problem/.test(D.getElementById("err").textContent), D.getElementById("err").textContent);
    dom.window.close();
  }
  o = await load(() => ({...base, level: "max", mood: "romantic", vibe: null}));
  check("vibe: an odd pair from Ask the DJ lights nothing and is spelled out", !o.levels.some(x => x.endsWith("*"))
    && /Holding max energy, romantic mood/.test(o.holding), o.holding);
  o = await load(() => base, {path: "/guest"});
  check("guest: renders now playing and up next", o.now === "Behti Hawa Sa Tha Woh" && /Up next ?Kabira Encore in 0:31/.test(o.up), [o.now, o.up]);
  check("guest: has request search and Ask the DJ, no admin controls or view tabs", o.q && o.talk && !o.tabs && o.transport === null && o.levels.length === 0, o);
  check("guest: no script errors, no goodbye beacon", !o.errors.length && o.err === "" && o.beacons === 0, o);
  o = await load(() => base, {path: "/presenter"});
  check("presenter: renders the title and the up-next card; no status line, no energy meter, no BPM", o.now === "Behti Hawa Sa Tha Woh"
    && o.status === null && /Kabira Encore in 0:31/.test(o.up) && o.meter === null && !/BPM/.test(o.info), [o.now, o.status, o.up, o.meter, o.info]);
  check("presenter: read-only, no script errors, no goodbye beacon", !o.q && !o.tabs && o.transport === null && !o.errors.length && o.err === "" && o.beacons === 0, o);
  o = await load(() => ({...base, status: "idle", now: null, next: []}), {path: "/presenter"});
  check("presenter idle: says the party starts soon, no up next", o.now === "The party starts soon" && o.up === "", [o.now, o.up]);

  // guest feedback: hidden without the "feedback" key; votes post the guest id, show as pressed, can be changed
  const fbState = {...base, feedback: {song: {position: 5, up: 2, down: 1}, mix: {position: 5, up: 0, down: 0, open: true}}};
  {
    const g = open("/guest", async () => ({ok: true, json: async () => base}));
    await wait(300);
    check("guest feedback: hidden when the server sends no feedback", g.D.getElementById("fb").hidden && !g.errors.length, g.errors);
    g.dom.window.close();
  }
  {
    const fposts = [];
    let st = fbState;
    const g = open("/guest", async (url, opt) => {
      if (url === "/songs") return {ok: true, json: async () => []};
      if (opt && opt.method === "POST") { fposts.push({url, ...JSON.parse(opt.body)}); return {ok: true, json: async () => st}; }
      return {ok: true, json: async () => st};
    });
    await wait(300);
    const D2 = g.D, bs = [...D2.querySelectorAll(".fbb")], byText = t => bs.find(b => b.textContent.includes(t));
    check("guest feedback: the song and the last mix can be rated, none pressed", !D2.getElementById("fb").hidden && !D2.getElementById("fbmix").hidden
      && bs.length === 4 && bs.every(b => b.getAttribute("aria-pressed") === "false"), bs.map(b => b.textContent));
    byText("Loving it").click(); await wait(50);
    const id = fposts[0] && fposts[0].guest;
    check("guest feedback: Loving it posts song up with a guest id", fposts.length === 1 && fposts[0].url === "/feedback" && fposts[0].target === "song"
      && fposts[0].value === "up" && typeof id === "string" && id.length >= 8, fposts);
    check("guest feedback: pressed state and a quiet thanks", byText("Loving it").getAttribute("aria-pressed") === "true"
      && byText("Not for me").getAttribute("aria-pressed") === "false" && /Thanks/.test(D2.getElementById("fbthanks").textContent), D2.getElementById("fbthanks").textContent);
    byText("Not for me").click(); await wait(50);
    check("guest feedback: changing the vote keeps the same guest id", fposts[1] && fposts[1].value === "down" && fposts[1].guest === id
      && byText("Not for me").getAttribute("aria-pressed") === "true" && byText("Loving it").getAttribute("aria-pressed") === "false", fposts);
    check("guest feedback: a guest vote never claims to be the host", fposts.every(f => f.host === undefined), fposts);
    const why = () => D2.getElementById("fbwhy");
    byText("Smooth").click(); await wait(50);
    check("guest feedback: Smooth asks nothing more", why().hidden && fposts[2].target === "transition" && fposts[2].value === "up", fposts[2]);
    byText("Rough").click(); await wait(50);
    check("guest feedback: Rough asks what felt off, about the songs, the mix and the song before", !why().hidden && why().querySelectorAll("fieldset").length === 3
      && why().querySelectorAll("fieldset button").length === 8 && !!why().querySelector("input"), why().textContent);
    st = {...fbState, feedback: {song: {position: 5, up: 0, down: 0}, mix: {position: 5, open: false}}};
    await wait(1200);
    check("guest feedback: the question stays while they answer, after the mix can no longer be rated", !why().hidden && D2.getElementById("fbmix").hidden);
    why().querySelector('[data-r="songs"]').click(); why().querySelector('[data-r="long"]').click();
    why().querySelector("input").value = "gaana match nahi hua"; why().querySelector('[type="submit"]').click(); await wait(50);
    check("guest feedback: the reasons and their words go with the mix they rated", fposts[4] && fposts[4].url === "/feedback/why" && fposts[4].position === 5
      && fposts[4].reasons.join() === "songs,long" && fposts[4].note === "gaana match nahi hua" && fposts[4].guest === id && why().hidden, fposts[4]);
    st = {...fbState, feedback: {song: {position: 6, up: 0, down: 0}, mix: null}};
    await wait(1200);
    check("guest feedback: a new song starts unpressed", bs.filter(b => b.dataset.t === "song").every(b => b.getAttribute("aria-pressed") === "false") && !g.errors.length, g.errors);
    g.dom.window.close();
  }
  {
    const a = open("/", async (url) => ({ok: true, json: async () => (url === "/songs" ? [] : fbState)}));
    await wait(300);
    check("admin: nothing next to 'Behind the brains', the rating panel shows", !a.D.getElementById("fbtally")
      && a.D.getElementById("h-log").textContent === "Behind the brains" && !a.D.getElementById("fb").hidden, a.D.getElementById("h-log").textContent);
    a.dom.window.close();
  }

  // host feedback: thumbs on the join that just played (with its songs and type) and on the song, sent as the host
  {
    const hposts = [];
    let st = {...fbState, feedback: {song: {position: 5, up: 2, down: 1, name: "Kabira Encore - YJHD"},
      mix: {position: 5, up: 3, down: 0, open: true, from: "Behti Hawa Sa Tha Woh - 3 Idiots", to: "Kabira Encore - YJHD", kind: "cut"}}};
    const h = open("/", async (url, opt) => {
      if (opt && opt.method === "POST") { hposts.push({url, ...JSON.parse(opt.body)}); return {ok: true, json: async () => st}; }
      return {ok: true, json: async () => (url === "/songs" ? [] : st)};
    });
    await wait(300);
    const HD = h.D, t = id => HD.getElementById(id).textContent.replace(/\s+/g, " ").trim();
    check("host feedback: the last join is named with its type, with counts", !HD.getElementById("fb").hidden && !HD.getElementById("fbmix").hidden
      && t("ratemix") === "Behti Hawa Sa Tha Woh → Kabira Encore (cut)" && t("mixup") === "3" && t("ratesong") === "Kabira Encore" && t("songup") === "2", [t("ratemix"), t("mixup"), t("ratesong")]);
    HD.querySelector('.fbb[data-t="transition"][data-v="up"]').click(); await wait(50);
    HD.querySelector('.fbb[data-t="song"][data-v="down"]').click(); await wait(50);
    check("host feedback: thumbs post the join and the song as the host, and show pressed",
      hposts.length === 2 && hposts[0].url === "/feedback" && hposts[0].target === "transition" && hposts[0].value === "up" && hposts[0].host === true
      && hposts[1].target === "song" && hposts[1].value === "down" && hposts[1].host === true
      && HD.querySelector('.fbb[data-t="transition"][data-v="up"]').getAttribute("aria-pressed") === "true", hposts);
    st = {...st, feedback: {...st.feedback, mix: {...st.feedback.mix, open: false}}};
    await wait(1200);
    check("host feedback: once the join is over, only the song can be rated and the page says when the next join can be",
      HD.getElementById("fbmix").hidden && !HD.getElementById("ratewait").hidden && !h.errors.length, h.errors);
    h.dom.window.close();
  }

  // guest request flow: a name goes with the request; the page shows the live place in the queue, then cheers when it plays
  {
    const rposts = [];
    let st = base;
    const g = open("/guest", async (url, opt) => {
      if (url === "/songs") return {ok: true, json: async () => [{file: "t.mp3", name: "Tum Hi Ho", mood: "moody"}, {file: "z.mp3", name: "Zinda", mood: "party"}]};
      if (opt && opt.method === "POST") { rposts.push({url, ...JSON.parse(opt.body)}); return {ok: true, json: async () => st}; }
      return {ok: true, json: async () => st};
    });
    await wait(300);
    const GD = g.D, mineTxt = () => GD.getElementById("mine").textContent.replace(/\s+/g, " ");
    GD.getElementById("byname").value = "Priya";
    GD.getElementById("memory").value = "Keep private";
    check("request: songs to tap before anything is typed, none already queued", /Or tap one of these.*Zinda/.test(GD.getElementById("results").textContent), GD.getElementById("results").textContent);
    const q = GD.getElementById("q"); q.value = "tu"; q.dispatchEvent(new g.dom.window.Event("input"));
    GD.querySelector("#results button").click(); await wait(50);
    check("request: posts the file with the guest's name", rposts[0] && rposts[0].url === "/request" && rposts[0].file === "t.mp3" && rposts[0].name === "Priya", rposts);
    check("request: no memory sent without opt-in", !("memory" in rposts[0]) && !("share_memory" in rposts[0]));
    check("request: shows its live place in the queue", /#2.*Tum Hi Ho.*You're #2 in the queue/.test(mineTxt()), mineTxt());
    check("request: the name is kept for next time", JSON.parse(g.dom.window.localStorage.getItem("algo-name")) === "Priya");
    st = {...base, now: entry("Tum Hi Ho", {request: true, by: "Priya"}), next: [entry("Kabira Encore - YJHD")]};
    await wait(1200);
    check("request: when it plays the page cheers and credits the requester", /Now.*Your song is playing/.test(mineTxt())
      && GD.getElementById("bursts").children.length > 0 && GD.getElementById("nowby").textContent === "Requested by Priya" && !g.errors.length, [mineTxt(), g.errors]);
    st = {...base, next: []};
    await wait(1200);
    check("request: gone from the list once it has played", mineTxt() === "", mineTxt());
    g.dom.window.close();
  }

  // the guest's ways to join in, tapping along, and a wedding's two sides (never at any other party)
  {
    const posts = [], sent = [];
    let st = {...base, cheer: {names: null, members: null, taps: [0], share: null}};
    const serve = async (url, opt) => {
      if (opt && opt.method === "POST") { posts.push({url, ...JSON.parse(opt.body)}); return {ok: true, json: async () => st}; }
      return {ok: true, json: async () => (url === "/songs" ? [] : st)};
    };
    const live = w => { w.WebSocket = class { constructor() { this.readyState = 0; w.live = this; } send(m) { sent.push(JSON.parse(m)); } close() {} }; w.localStorage.setItem("algo-name", '"Asha"'); };
    const online = d => { const l = d.dom.window.live; l.readyState = 1; l.onmessage({data: JSON.stringify({type: "state", state: st})}); };
    const g = open("/guest", serve, live), t = id => g.D.getElementById(id);
    await wait(300);
    check("guest: every way to join in is in view, with no tabs", ["way-request", "way-react", "way-tap", "way-talk"].every(x => t(x) && !t(x).hidden) && !t("ways"));
    check("tap: no counting while the live connection is down", t("pad").disabled && t("padtext").textContent === "Connecting…");
    online(g);
    check("sides: a party that is not a wedding never mentions them", t("sidepick").hidden && !t("namedlg").hasAttribute("open") && t("padtext").textContent === "Tap to the beat", t("padtext").textContent);
    for (let i = 0; i < 3; i++) t("pad").dispatchEvent(new g.dom.window.Event("pointerdown"));
    await wait(1100);
    check("tap: taps are counted and go together over the live connection, not one request each", t("padnote").textContent === "3 taps" && sent.length === 1
      && sent[0].type === "tap" && sent[0].n === 3 && posts.length === 0, [sent, posts]);
    g.dom.window.live.readyState = 0;
    st = {...base, status: "paused", cheer: st.cheer};
    await wait(1100);
    check("tap: nothing to tap while the music is paused", t("pad").disabled && t("padtext").textContent === "Paused" && !g.errors.length, g.errors);
    g.dom.window.close();

    st = {...base, cheer: {names: ["Ladkewale", "Ladkiwale"], members: [3, 1], taps: [30, 30], share: .25}};
    const w1 = open("/guest", serve, live), w = id => w1.D.getElementById(id);
    await wait(300);
    check("sides: at a wedding a guest is asked once, by the sides' names", w("namedlg").hasAttribute("open") && !w("sidepick").hidden && /Ladkewale.*Ladkiwale/.test(w("sidepick").textContent));
    w1.D.querySelector('#sidepick [data-side="1"]').click();
    online(w1);
    w("nameform").dispatchEvent(new w1.dom.window.Event("submit", {cancelable: true}));
    await wait(50);
    check("sides: the pick is sent with the guest's id and name, and the tap button takes the side", posts[0] && posts[0].url === "/side" && posts[0].side === 1
      && posts[0].name === "Asha" && posts[0].guest.length >= 8 && w("padtext").textContent === "Tap for Ladkiwale" && w("pad").classList.contains("side1") && !w1.errors.length, [posts, w1.errors]);
    w1.dom.window.close();
    posts.length = 0;
    const w2 = open("/guest", serve, live), z = id => w2.D.getElementById(id);
    await wait(300);
    z("nameform").dispatchEvent(new w2.dom.window.Event("submit", {cancelable: true}));
    z("namedlg").removeAttribute("open");
    online(w2);
    await wait(1100);
    check("sides: a guest may pick neither, and is not asked again", !posts.length && !z("namedlg").hasAttribute("open") && z("padtext").textContent === "Tap to the beat", posts);
    w2.dom.window.close();
    const S = open("/presenter", serve);
    await wait(300);
    const tug = S.D.getElementById("tug");
    check("sides: the big screen's line follows the share", !tug.hidden && tug.querySelector(".a").style.flexBasis === "25%" && /Ladkewale3 guests1 guestLadkiwale/.test(tug.textContent), tug.textContent);
    st = base;
    await wait(1100);
    check("sides: gone without them (an older server sends none)", tug.hidden && !S.errors.length && S.D.getElementById("err").textContent === "", S.errors);
    S.dom.window.close();
    st = {...base, cheer: {names: null, members: null, taps: [0], share: null}};
    const H = open("/", serve);
    await wait(300);
    const plainHost = H.D.getElementById("sidesform").hidden;
    st = {...base, cheer: {names: ["Ladkewale", "Ladkiwale"], members: [0, 0], taps: [0, 0], share: .5}};
    await wait(1100);
    H.D.getElementById("sidea").value = "Kapoors";
    H.D.getElementById("sidesform").dispatchEvent(new H.dom.window.Event("submit", {cancelable: true}));
    await wait(50);
    const named = posts.find(x => x.url === "/sides");
    check("host: the families can be renamed at a wedding only; the party features are in view, not under More", plainHost && !H.D.getElementById("sidesform").hidden && named && named.names.join() === "Kapoors,Ladkiwale"
      && named.host && !!H.D.getElementById("triviaswitch") && !H.D.querySelector("#more [role=switch], #more #vis, #more #journey") && !H.D.getElementById("more").open && !H.errors.length, [plainHost, named, H.errors]);
    H.dom.window.close();
  }

  // live reactions: guests send one of five emoji; new ones (not the ones already there on load) rise on guest and presenter screens
  {
    const xposts = [];
    let st = {...base, reactions: [{id: 4, emoji: "🔥"}]};
    const g = open("/guest", async (url, opt) => {
      if (opt && opt.method === "POST") { xposts.push({url, ...JSON.parse(opt.body)}); st = {...st, reactions: [...st.reactions, {id: 5, emoji: "🎉"}]}; return {ok: true, json: async () => st}; }
      return {ok: true, json: async () => (url === "/songs" ? [] : st)};
    });
    await wait(300);
    const rb = [...g.D.querySelectorAll("#reacts button")], bursts = () => g.D.getElementById("bursts").children.length;
    check("reactions: five buttons, nothing rises for reactions sent before the page opened", rb.length === 5 && bursts() === 0, [rb.length, bursts()]);
    rb.find(b => b.textContent === "🎉").click(); await wait(50);
    st = {...st, trivia_on: true, trivia: {round: 7, phase: "asking", left_s: 15, question: "Which year?", options: ["2001", "2005", "2009", "2013"], answered: 0}};
    await wait(1500);
    const gopts = [...g.D.querySelectorAll("#gtopts button")];
    const shown = !g.D.getElementById("gtrivia").hidden && gopts.length === 4 && gopts.every(b => !b.disabled);
    gopts[2].click();
    await wait(300);
    const posted = xposts.find(x => x.url === "/answer");
    const locked = [...g.D.querySelectorAll("#gtopts button")].every(b => b.disabled) && g.D.getElementById("gtrivia").classList.contains("away")
      && !g.D.getElementById("gtoast").hidden && /Locked in C: 2009/.test(g.D.getElementById("gtres").textContent);
    check("guest: the coins chip beside Live shows once trivia is on", !g.D.getElementById("hcoins").hidden, g.D.getElementById("hcoins").outerHTML);
    check("guest: the phone runs light: no light garden, no animations (the big screen keeps them)",
      g.D.documentElement.classList.contains("lowpower") && !g.D.getElementById("lowpower"), g.D.documentElement.className);
    check("guest: trivia pop-up answers once with the guest id and round, closes, and a small card says it is locked in", shown && posted && posted.round === 7
      && posted.choice === 2 && posted.guest.length >= 8 && locked, [shown, posted, locked]);
    st = {...st, trivia: null};
    check("reactions: a tap posts /react with the guest id and the emoji rises", xposts[0] && xposts[0].url === "/react" && xposts[0].emoji === "🎉"
      && xposts[0].guest.length >= 8 && bursts() === 1, [xposts, bursts()]);
    g.dom.window.close();
    let ps = {...base, reactions: []};
    const P = open("/presenter", async () => ({ok: true, json: async () => ps}));
    await wait(300);
    ps = {...base, reactions: [{id: 9, emoji: "❤️"}, {id: 10, emoji: "🙌"}], now: entry("Tum Hi Ho", {request: true, by: "Priya"})};
    await wait(1500);
    check("presenter: guests' reactions rise on the big screen; the requester is credited", P.D.getElementById("bursts").children.length === 2
      && P.D.getElementById("nowby").textContent === "Requested by Priya" && !P.D.getElementById("nowby").hidden, P.D.getElementById("bursts").children.length);
    check("presenter: shows the QR guests scan to join, and the code", !P.D.getElementById("join").hidden
      && P.D.getElementById("joinqr").getAttribute("src") === `/qr/${CODE}.svg` && P.D.getElementById("joincodeshow").textContent === CODE
      && !P.errors.length, [P.D.getElementById("joinqr").getAttribute("src"), P.errors]);
    ps = {...ps, mixing: {from: "Tum Hi Ho", to: "Kabira Encore - YJHD", kind: "echo", progress: .3}};
    await wait(1500);
    check("presenter: during a mix it names the song coming in, without DJ words", /Mixing into\s*Kabira Encore\s*$/.test(P.D.getElementById("upnext").textContent), P.D.getElementById("upnext").textContent);
    ps = {...ps, mixing: null, screen: {qr: false}};
    await wait(1500);
    const qrHidden = P.D.getElementById("join").hidden;
    ps = {...ps, screen: {qr: true}};
    await wait(1500);
    check("presenter: the join QR hides and comes back when the host says so", qrHidden && !P.D.getElementById("join").hidden, qrHidden);
    const tq = {round: 3, phase: "asking", left_s: 12, question: "Who composed it?", options: ["W", "X", "Y", "Z"], answered: 4};
    ps = {...ps, trivia: tq};
    await wait(1500);
    const pt = P.D.getElementById("ptrivia"), optsAsk = [...P.D.querySelectorAll("#ptopts .opt")];
    const asking = !pt.hidden && P.D.getElementById("ptq").textContent === "Who composed it?" && optsAsk.length === 4
      && !optsAsk.some(o => o.classList.contains("right")) && /4 answered/.test(P.D.getElementById("ptcount").textContent);
    ps = {...ps, trivia: {...tq, phase: "reveal", answer: 2, fact: "Recorded in one night.", right: 3, board: [{name: "Priya", coins: 15}]}};
    await wait(1500);
    const optsRev = [...P.D.querySelectorAll("#ptopts .opt")];
    const revealed = optsRev[2].classList.contains("right") && /Recorded in one night/.test(P.D.getElementById("ptfact").textContent)
      && /Priya · 15 coins/.test(P.D.getElementById("ptboard").textContent) && /3 of 4 got it right/.test(P.D.getElementById("ptcount").textContent);
    ps = {...ps, trivia: null};
    await wait(1500);
    check("presenter: a trivia question (no answer shown), then the reveal with the fact and the leaderboard; gone after",
      asking && revealed && pt.hidden, [asking, revealed, pt.hidden]);
    check("presenter: never in the host's low-power mode, even when this browser chose it", !P.D.documentElement.classList.contains("lowpower")
      && !P.D.getElementById("lowpower"), P.D.documentElement.className);
    P.dom.window.close();
    const A2 = open("/", async (url) => ({ok: true, json: async () => (url === "/songs" ? [] : {...base, reactions: [{id: 1, emoji: "🔥"}], next: [entry("Tum Hi Ho", {request: true, by: "Priya"})]})}));
    await wait(1500);
    check("admin: no reaction bursts; a requested song is tagged with who asked", A2.D.getElementById("bursts").children.length === 0
      && /request by Priya/.test(A2.D.getElementById("journey").textContent), A2.D.getElementById("journey").textContent);
    A2.dom.window.close();
  }

  // why this song + levels + transport + start over (two taps, then one POST) + talk
  const explain = {why: "tempo gap 3%, keys 10B->10B (0 steps)", score: 2.5, terms: {mixability: 0.8}, energy: 0.3, target: 0.125, plays: 1, penalty: 1.5,
    window: {from_s: 0, to_s: 100, from_start: true, vocal_swap: true}, gemini: {energy: 1, confidence: 0.9, occasion: ["late night"], familiarity: 5},
    alts: [{name: "Other Song", behind: 0.2}]};
  const posts = [];
  const {dom, D} = open("/", async (url, opt) => {
    if (url === "/songs") return {ok: true, json: async () => []};
    if (opt && opt.method === "POST") {
      const b = JSON.parse(opt.body); posts.push({url, ...b});
      if (url === "/talk") return {ok: true, json: async () => ({...base, level: "high", talk: {reply: "Peak time!", done: ["level high"], source: "gemini"}})};
      return {ok: true, json: async () => ({...base, status: "idle", now: null, next: []})};
    }
    return {ok: true, json: async () => ({...base, next: [entry("Kabira Encore - YJHD", {explain})]})};
  });
  await wait(300);
  const why = D.getElementById("why"), det = why.querySelectorAll("details");
  check("why: one block for the next song plus how the DJ picks", det.length === 2 && det[0].open && !det[1].open, det.length);
  const txt = why.textContent;
  check("why: shows why, gemini, window, penalty, next best, match, rules", /Why:.*tempo gap/.test(txt) && /Gemini:.*late night/.test(txt) && /Plays:.*0:00 to 1:40/.test(txt)
    && /reduced by 1.5/.test(txt) && /Other Song/.test(txt) && /match 0.72/.test(txt) && /near 0.125/.test(txt), txt);
  const lv = [...D.getElementById("levels").children];
  lv[0].focus();
  lv[0].dispatchEvent(new dom.window.KeyboardEvent("keydown", {key: "ArrowRight", bubbles: true}));
  check("vibes: arrow key moves focus to the next vibe without posting", D.activeElement === lv[1] && posts.length === 0, posts);
  lv[4].click(); await wait(50);
  check("vibes: tapping party posts /vibe party", posts.length === 1 && posts[0].url === "/vibe" && posts[0].vibe === "party", posts);
  check("host: 'Jump to the mix', no Kaleidoscope, no 'Plays on this device'", D.getElementById("skip").textContent === "Jump to the mix" && !D.getElementById("kaleido")
    && !D.getElementById("where") && /guests?$/.test(D.getElementById("guestcount").textContent), D.getElementById("guestcount").textContent);
  posts.length = 0;
  const T = D.getElementById("talk"); T.value = "build it up";
  D.getElementById("talkform").dispatchEvent(new dom.window.Event("submit", {cancelable: true}));
  await wait(50);
  check("talk: sends the text and shows the reply", posts[0] && posts[0].url === "/talk" && posts[0].text === "build it up" && /Peak time!/.test(D.getElementById("talkreply").textContent), posts);
  check("talk: page takes the returned state", /\be-high\b/.test(D.documentElement.className), D.documentElement.className);
  posts.length = 0;
  D.getElementById("restart").click();
  check("restart: first tap only asks", posts.length === 0 && /again/.test(D.getElementById("restart").textContent), posts);
  D.getElementById("restart").click();
  await wait(100);
  check("restart: second tap sends one restart", posts.length === 1 && posts[0].action === "restart", posts);
  check("restart: page returns to Play", D.getElementById("transport").textContent === "Play");
  check("mic: hidden where the browser has no speech recognition", D.getElementById("talkmic").hidden);
  check("MC: switch hidden when the server sends no mc key", D.getElementById("mc").hidden);
  dom.window.close();

  // mic + AI MC switch: a fake SpeechRecognition, and a server that has an MC
  const recs = [], posts2 = [];
  const mcState = {...base, mc: {enabled: true, last_line: "Hands up", last_at_s: 300, next_eligible_s: 900}};
  const m = open("/", async (url, opt) => {
    if (url === "/songs") return {ok: true, json: async () => []};
    if (opt && opt.method === "POST") {
      const b = JSON.parse(opt.body); posts2.push({url, ...b});
      if (url === "/talk") return {ok: true, json: async () => ({...mcState, talk: {reply: "Okay!", done: ["level max"], source: "gemini"}})};
      return {ok: true, json: async () => ({...mcState, mc: {...mcState.mc, enabled: b.action !== "mc_off"}})};
    }
    return {ok: true, json: async () => mcState};
  }, w => { w.webkitSpeechRecognition = class { constructor() { recs.push(this); } start() { this.started = true; } stop() { this.stopped = true; if (this.onend) this.onend(); } }; });
  await wait(300);
  const MD = m.D, mic = MD.getElementById("talkmic"), W = m.dom.window;
  check("mic: shown when speech recognition exists", !mic.hidden);
  mic.click();
  check("mic: listening state (aria-pressed, label, en-IN)", recs.length === 1 && recs[0].started && recs[0].lang === "en-IN" && mic.getAttribute("aria-pressed") === "true" && mic.textContent === "Stop", recs[0]);
  const res = (t, fin) => { const r = [{transcript: t}]; r.isFinal = fin; return {results: [r]}; };
  recs[0].onresult(res("aur tez", false));
  check("mic: interim words show in the box, nothing sent yet", MD.getElementById("talk").value === "aur tez" && posts2.length === 0, posts2);
  recs[0].onresult(res("aur tez karo", true)); await wait(50);
  check("mic: final words are sent to /talk", posts2.length === 1 && posts2[0].url === "/talk" && posts2[0].text === "aur tez karo", posts2);
  check("mic: back to idle after the result", mic.getAttribute("aria-pressed") === "false" && mic.textContent === "Speak");
  mic.click(); recs[1].onerror({error: "not-allowed"});
  check("mic: permission denied in plain words", /permission was denied/.test(MD.getElementById("talkreply").textContent), MD.getElementById("talkreply").textContent);
  recs[1].stop();
  const sw = MD.getElementById("mc");
  check("MC: switch shown and on", !sw.hidden && sw.getAttribute("aria-checked") === "true" && /Hands up/.test(sw.title), sw.outerHTML);
  posts2.length = 0; sw.click(); await wait(50);
  check("MC: tapping it posts mc_off and the switch turns off", posts2[0] && posts2[0].action === "mc_off" && sw.getAttribute("aria-checked") === "false", posts2);
  m.dom.window.close();

  // song search: under 3 characters filters the list here; 3+ asks /search (debounced); a failed /search filters here
  const urls = [];
  let searchOk = true;
  const S = open("/guest", async (url) => {
    urls.push(url);
    if (url === "/songs") return {ok: true, json: async () => [{file: "a.mp3", name: "Tum Hi Ho - Aashiqui 2", mood: "moody/laid-back"}]};
    if (url.startsWith("/search")) {
      if (!searchOk) throw new Error("network down");
      if (url.includes("chikni")) return {ok: true, json: async () => [{file: "c.mp3", name: "Chicken Kuk-Doo-Koo", mood: "party", named: false}]};
      if (url.includes("zzzz")) return {ok: true, json: async () => []};
      return {ok: true, json: async () => [{file: "r.mp3", name: "Barso - Guzaarish", mood: "bright/laid-back"}]};
    }
    return {ok: true, json: async () => base};
  });
  await wait(300);
  const q = S.D.getElementById("q"), results = () => S.D.getElementById("results").textContent;
  const type = text => { q.value = text; q.dispatchEvent(new S.dom.window.Event("input")); };
  type("tu");
  check("search: 2 characters filter the list here at once", /Tum Hi Ho/.test(results()) && !urls.some(u => u.startsWith("/search")), [results(), urls]);
  type("rai"); type("rain song");
  await wait(100);
  check("search: 3+ characters wait for the debounce", !urls.some(u => u.startsWith("/search")), urls);
  await wait(300);
  const asked = urls.filter(u => u.startsWith("/search"));
  check("search: one /search call for the last text, its results shown", asked.length === 1 && asked[0] === "/search?q=rain%20song" && /Barso/.test(results()), [asked, results()]);
  check("search: real matches have no 'similar' label", !/Similar|No song called/.test(results()), results());
  type("chikni chameli"); await wait(400);
  check("search: only similar songs -> says the song is not in the library", /No song called "chikni chameli" in the library\. Similar songs:.*Chicken/.test(results()), results());
  type("zzzz"); await wait(400);
  check("search: nothing at all -> says so", /No song called "zzzz"/.test(results()), results());
  searchOk = false; type("tum h");
  await wait(400);
  check("search: a failed /search falls back to the name filter", /Tum Hi Ho/.test(results()) && !/Barso/.test(results()), results());
  check("search: no script errors", !S.errors.length, S.errors);
  S.dom.window.close();

  // song art: jsdom cannot decode images, so Image is a stub that "loads" on the next tick (a url with "bad" fails).
  // The canvas is unavailable in jsdom, so palette sampling falls back to the name palette; artColours is checked on its own.
  {
    const K = "/art/kesariya.jpg", C = "/art/kala.jpg";
    const artState = {...base, now: entry("Kesariya - Brahmastra", {art: K}), next: [entry("Kala Chashma - Baar Baar Dekho", {art: C})]};
    const asked = [];
    const stubs = (calmMotion) => w => {
      w.Image = class { set src(u) { this._s = u; asked.push(u); setTimeout(() => { const f = /bad/.test(u) ? this.onerror : this.onload; if (f) f(); }, 0); } get src() { return this._s; } };
      if (calmMotion) w.matchMedia = q => ({matches: /reduce/.test(q)});
    };
    let st = artState;
    const A = open("/", async (url) => ({ok: true, json: async () => (url === "/songs" ? [] : st)}), stubs(false));
    await wait(300);
    {
      const chip = A.D.getElementById("partycode"), inv = A.D.getElementById("invite");
      const closed = inv.hidden && !A.D.getElementById("inviteqr").getAttribute("src");
      chip.click();
      const shown = !inv.hidden && A.D.getElementById("inviteqr").getAttribute("src") === `/qr/${CODE}.svg`
        && A.D.getElementById("invitecode").textContent === CODE && chip.getAttribute("aria-expanded") === "true";
      A.D.body.click();
      check("host: the code chip opens the guests' QR and a click elsewhere closes it", /TESTAB/.test(chip.textContent) && closed && shown && inv.hidden,
        [chip.textContent, closed, shown, inv.hidden]);
    }
    {
      const H = A.D.documentElement, sw = A.D.getElementById("lowpower"), ls = A.dom.window.localStorage;
      const on = H.classList.contains("lowpower") && sw.getAttribute("aria-checked") === "true";
      sw.click();
      const off = !H.classList.contains("lowpower") && sw.getAttribute("aria-checked") === "false" && ls.getItem("algo-lowpower") === "false"
        && /Low power/.test(sw.textContent);
      sw.click();
      const back = H.classList.contains("lowpower") && ls.getItem("algo-lowpower") === "true";
      check("host: low power is on by default; the switch turns the visuals on and off and is remembered", on && off && back && !A.errors.length,
        [on, off, back, A.errors]);
    }
    {
      let hs = {...st, screen: {qr: true}, location: {text: "Bengaluru, India", say: "Bengaluru", source: "ip"}};
      const sent = [];
      const Q = open("/", async (url, opt) => {
        if (opt && opt.method === "POST") { const b = JSON.parse(opt.body); sent.push({url, ...b}); if (url === "/screen") hs = {...hs, screen: {qr: b.qr}}; }
        return {ok: true, json: async () => (url === "/songs" ? [] : hs)};
      }, stubs(false));
      await wait(300);
      const sw = Q.D.getElementById("qrswitch"), was = sw.getAttribute("aria-checked");
      sw.click();
      await wait(300);
      const off = sw.getAttribute("aria-checked");
      sw.click();
      await wait(300);
      check("host: the QR switch tells the server to hide, then show, the big screen's QR", was === "true" && off === "false"
        && sw.getAttribute("aria-checked") === "true" && sent.filter(x => x.url === "/screen").map(x => x.qr).join() === "false,true"
        && sent.every(x => x.url !== "/screen" || x.host) && !Q.errors.length, [was, off, sent, Q.errors]);
      const loc = Q.D.getElementById("mcloc"), hint = Q.D.getElementById("lochint").textContent;
      const shown = loc.value === "Bengaluru, India" && /greet the room as "Bengaluru"/.test(hint) && /guessed/.test(hint);
      loc.value = "Goa"; loc.dispatchEvent(new Q.dom.window.Event("input"));
      Q.D.getElementById("locform").dispatchEvent(new Q.dom.window.Event("submit", {cancelable: true}));
      await wait(300);
      const sentLoc = sent.filter(x => x.url === "/location");
      check("host: the MC location shows the guessed place and saves the host's own", shown && sentLoc.length === 1
        && sentLoc[0].text === "Goa" && sentLoc[0].host, [loc.value, hint, sentLoc]);
      Q.dom.window.close();
    }
    A.D.getElementById("lowpower").click();  // only opt-in hosts decode artwork
    await wait(100);
    const box = A.D.querySelector(".songart"), imgs = [...box.querySelectorAll("img")];
    const layer = u => imgs.find(i => i.getAttribute("src") === u), op = u => layer(u) ? Number(layer(u).style.opacity) : null;
    check("art: shown with the song's image at full strength, moving", !box.hidden && op(K) === 1 && box.classList.contains("moving"), [box.hidden, imgs.map(i => [i.getAttribute("src"), i.style.opacity]), box.className]);
    check("art: the next song's image is preloaded", asked.includes(C), asked);
    st = {...artState, mixing: {from: "Kesariya - Brahmastra", to: "Kala Chashma - Baar Baar Dekho", kind: "blend", progress: 0.25, from_art: K, to_art: C}};
    await wait(1100);
    check("art: mid-mix the incoming layer is smoothstep(0.25) = 0.156, outgoing stays 1, incoming on top",
      Math.abs(op(C) - 0.156) < 0.002 && op(K) === 1 && layer(C).style.zIndex === "1", [op(K), op(C)]);
    st = {...st, mixing: {...st.mixing, progress: 0.75}};
    await wait(1100);
    check("art: at progress 0.75 the incoming layer is 0.844", Math.abs(op(C) - 0.844) < 0.002, op(C));
    st = {...artState, now: entry("Kala Chashma - Baar Baar Dekho", {art: C}), next: []};
    await wait(1100);
    check("art: after the mix the incoming layer is the base", op(C) === 1 && op(K) === 0 && layer(C).style.zIndex === "1" && !box.hidden, [op(K), op(C)]);
    st = {...st, mixing: {from: "Kala Chashma - Baar Baar Dekho", to: "Tum Hi Ho", kind: "echo", progress: 0.5, from_art: C, to_art: null}};
    await wait(1100);
    check("art: mixing into a song with no art fades the art out", op(C) === 0.5 && !box.hidden, op(C));
    st = {...base, now: entry("Tum Hi Ho", {art: null})};
    await wait(1100);
    check("art: hidden when now.art is null", box.hidden && !box.classList.contains("moving"), box.className);
    st = {...base, now: entry("Broken - x", {art: "/art/bad.jpg"})};
    await wait(1100);
    check("art: an image that fails to load falls back quietly", box.hidden && !A.errors.length && A.D.getElementById("err").textContent === "", A.errors);
    A.dom.window.close();

    const R = open("/presenter", async (url) => ({ok: true, json: async () => artState}), stubs(true));
    await wait(300);
    const rb = R.D.querySelector(".songart");
    check("art: presenter shows it full screen; reduced motion drops the moving class", !rb.hidden && !rb.classList.contains("moving")
      && rb.querySelector("img").getAttribute("src") === K && !R.errors.length, [rb.hidden, rb.className, R.errors]);
    R.dom.window.close();

    const O = open("/guest", async (url) => ({ok: true, json: async () => (url === "/songs" ? [] : {...base, mixing: {from: "A - x", to: "B - y", kind: "blend", progress: 0.3}})}), stubs(false));
    await wait(300);
    check("art: old server without art fields renders as today, no script errors", O.D.querySelector(".songart").hidden
      && O.D.getElementById("now").textContent === "Behti Hawa Sa Tha Woh" && !O.errors.length && O.D.getElementById("err").textContent === "", O.errors);
    const px = [255, 40, 40, 255, 40, 255, 40, 255, 30, 30, 255, 255, 20, 20, 20, 255, 128, 128, 128, 255, 250, 45, 45, 255];
    const pal = O.dom.window.artColours(px), grey = O.dom.window.artColours([128, 128, 128, 255, 20, 20, 20, 255]);
    check("art: palette keeps distinct bright colours, skips dark, grey and near-duplicates; too few gives null",
      pal && pal.join(" ") === "30,30,255 255,40,40 40,255,40" && grey === null, [pal, grey]);
    O.dom.window.close();
  }

  // ---- visuals (static/visuals.js). The canvas is a stub that accepts any drawing call; animation frames never run on
  // their own here: G.step(time) is called by hand, and performance.now() returns the same fake time, so the clock is exact.
  {
    const fakeCtx = () => new Proxy({}, {set: (t, k, v) => { t[k] = v; return true; }, get: (t, k) => k in t ? t[k]
      : /^create(Radial|Linear)Gradient$/.test(k) ? () => ({addColorStop() {}}) : k === "getImageData" ? () => ({data: new Uint8ClampedArray(4)}) : () => {}});
    const vis = (path, stateFn, {calmMotion = false, stored = null} = {}) => {
      let T = 1000;
      const o = open(path, async (url) => ({ok: true, json: async () => (url === "/songs" ? [] : stateFn(T))}), w => {
        w.HTMLCanvasElement.prototype.getContext = function () { return this._c || (this._c = fakeCtx()); };
        w.rafs = 0; w.requestAnimationFrame = cb => { w.frame = cb; return ++w.rafs; }; w.cancelAnimationFrame = () => {};
        Object.defineProperty(w.performance, "now", {value: () => T, configurable: true});
        if (calmMotion) w.matchMedia = q => ({matches: /reduce/.test(q)});
        if (stored) w.localStorage.setItem("algo-visuals", JSON.stringify(stored));
      });
      const G = () => o.dom.window.eval("G");
      const run = ms => { for (let e = 0; e < ms; e += 16) { T += 16; G().step(T); } };
      return {...o, G, run, now: () => T};
    };
    const env = n => ({t0: 9, dt: 0.1, rms: Array(n).fill(0.5), bass: Array(n).fill(0.3), treble: Array(n).fill(0.4)});
    const P = s => ({server_s: s, bpm: 120, beats: [10, 10.5, 11, 11.5, 12], downbeats: [10, 12], drops: [{t: 11.2, kind: "drop"}], env: env(60)});

    {
      const state = {...base, visuals: {world: "cassette"}, now: entry("Song - Film", {track_number: 3}),
        pulse: P(10.2), screen: {qr: true, board: true}, leaderboard: [{name: "Nia", coins: 30}]};
      const tv = vis("/presenter", () => state);
      await wait(250);
      const get = id => tv.D.getElementById(id), win = tv.dom.window;
      check("deck: DJ credit, title, film, track, real QR and board",
        get("nowlabel").textContent === "DJ pick" && get("note").textContent === "Song"
        && get("tape").textContent === "FILM" && get("trackNo").textContent === "TRACK 03"
        && !get("join").hidden && !get("pboard").hidden && !tv.G() && win.rafs === 1, [tv.errors, win.rafs]);
      const guest = {...state, now: entry("Song - Film", {track_number: 4, request: true, by: "Ana", memory: "<b>Hi</b>"})};
      win.show(guest);
      check("deck: safely renders the approved note on that play only", get("tape").textContent === "ANA’S PICK"
        && !get("deckMemory").hidden && !get("deckMemory").querySelector("b") && win.rafs === 1);
      win.show({...guest, screen:{qr:true, board:true, solo:true, still:true}});
      check("solo TV: no guest details, invite or leaderboard", get("join").hidden && get("pboard").hidden
        && get("deckMemory").hidden && get("nowlabel").textContent === "Now playing" && get("tape").textContent === "FILM"
        && !get("still") && !get("err").textContent, [tv.errors,get("err").textContent]);
      win.show(guest);
      win.show({...guest, now: {...guest.now, memory: undefined}});
      check("deck: host hide removes the memory", get("deckMemory").hidden && !get("deckMemory").textContent);
      let lift = 0;
      const deck = win.eval("deck"), tapped = deck.tap;
      deck.tap = () => { lift++; tapped(); };
      for (const taps of [[0], [3]]) win.show({...state, cheer: {names: null, members: null, taps, share: null}});
      await wait(1900);
      check("deck: the room's taps reach the cassette", lift === 3 && !tv.errors.length, [lift, tv.errors]);
      win.show({...state, visuals:{world:"reels"}, now:entry("Host song", {request:true, pick:"host"})});
      check("deck: host picks", get("tape").textContent === "HOST PICK");
      win.show({...state, visuals:{world:"orbit"}});
      check("deck: orbit only, no tape", get("tapeBox").hidden && !get("deck").hidden);
      for (let i=1; i<=260; i++) win.frame(1000+i*40);
      const held = win.rafs;
      win.frame(11600);
      check("deck: sustained slow frames stop the motion", win.rafs === held, [held, win.rafs]);
      win.show({...state, visuals:{world:"orbit"}, now: entry("Another - Film", {track_number: 9})});
      check("deck: the next song tries motion again", win.rafs > held, [held, win.rafs]);
      win.show({...state, visuals:{world:"koi"}});
      check("deck: switch back to garden", get("deck").hidden && tv.G()?.stats.world === "koi" && !tv.errors.length, tv.errors);
      win.close();
      const quiet = vis("/presenter", () => state, {calmMotion:true});
      await wait(200);
      check("deck: reduced motion has no animation loop", !quiet.dom.window.rafs && !quiet.errors.length, quiet.errors);
      quiet.dom.window.close();
    }
    {
      const calls = [], data = {...base, visuals: {world:"cassette"}, reactions: []};
      const server = async (url, opt) => {
        if (opt?.method === "POST") calls.push({url, ...JSON.parse(opt.body)});
        return {ok:true, json:async () => url === "/songs" ? [{file:"x", name:"Test song", mood:"party"}] : data};
      };
      const user = open("/guest", server), host = open("/", server);
      await wait(300);
      const field = id => user.D.getElementById(id);
      field("memory").value = "Our train ride";
      field("shareMemory").checked = true;
      user.D.querySelector("#results button").click();
      await wait(100);
      check("guest: opt-in applies to one request only", calls.some(x => x.url === "/request" && x.share_memory && x.memory === "Our train ride")
        && !field("shareMemory").checked && !field("memory").value, calls);
      const note = {id:"one", by:"Ana", name:"Song", text:"<b>Text</b>", approved:false};
      host.dom.window.show({...data, memories:[note], reactions:[{id:1,emoji:"🔥"}]});
      const review = host.D.querySelector("#reviews button");
      review.click();
      await wait(100);
      check("host: moderates plain text with authenticated request", !host.D.querySelector("#reviews q b")
        && calls.some(x => x.url === "/memory" && x.id === "one" && x.approved && x.host), calls);
      host.dom.window.show({...data, reactions:[{id:1,emoji:"🔥"}]});
      check("host: reaction counts deduplicate and host and guest never mount either renderer", host.D.querySelector("#reactionCounts b").textContent === "1"
        && [host,user].every(o => o.dom.window.eval("!G && !deck") && !o.errors.length && !o.D.getElementById("err").textContent));
      host.dom.window.close(); user.dom.window.close();
    }
    // beats fire when the local clock crosses pulse.beats, once each; a reading slightly behind slows the clock, never reverses it
    const V = vis("/presenter", T => ({...base, pulse: P(9.8 + (T - 1000) / 1000)}));
    await wait(300);
    const g = V.G(), st = g.stats;
    V.run(150);
    check("pulse: no beat before the playhead reaches the first beat time", st.beats === 0 && st.mode === "pulse" && st.pos < 10, [st.beats, st.mode, st.pos]);
    V.run(112);
    check("pulse: the beat at 10.0 fires as the clock crosses it, as a downbeat", st.beats === 1 && st.downbeats === 1, [st.beats, st.downbeats, st.pos]);
    g.set({pulse: P(st.pos - 0.3)});                                // a new reading 0.3 s behind the local clock
    let prevPos = st.pos, back = false;
    for (let i = 0; i < 120 && st.pos < 11.3; i++) { V.run(16); back = back || st.pos < prevPos; prevPos = st.pos; }
    check("pulse: a reading behind the clock eases it, never backwards", !back && st.pos >= 11.3, [st.pos, back]);
    const same = g.pulse; g.set({pulse: same});                      // the same reading again (a redraw): not a new reading
    V.run(32);
    check("pulse: beats 10, 10.5 and 11 fired exactly once each", st.beats === 3 && st.downbeats === 1, [st.beats, st.downbeats]);
    check("pulse: the drop at 11.2 fires once and reaches the world's climax (koi for a low song)",
      st.events.filter(e => e === "drop").length === 1 && st.climax === "koi", [st.events, st.climax]);
    check("pulse: no script errors", !V.errors.length && V.D.getElementById("err").textContent === "", V.errors);
    g.set({pulse: {...P(st.pos), beats: [st.pos + 0.5, st.pos + 20], drops: [{t: st.pos + 4, kind: "drop"}], sung: [[st.pos, st.pos + 1.5]]}});
    V.run(1400);
    const sang = st.voice, gathering = st.build;
    V.run(2000);
    check("pulse: the light opens while someone sings and settles after; it gathers before a new song takes over",
      sang > 0.8 && st.voice < 0.25 && gathering > 0.3 && st.build > gathering && !V.errors.length, [sang, st.voice, gathering, st.build]);
    V.run(1000);
    check("pulse: the gathering ends when the new song is in", st.build === 0, st.build);
    g.set({pulse: {...P(st.pos), beats: [st.pos + 0.1], sung: null}});
    V.run(2600);
    const before = st.beats;
    V.run(2000);
    check("pulse: when the server goes quiet the beat goes on from the BPM", st.mode === "bpm" && st.beats > before, [st.mode, before, st.beats]);
    V.dom.window.close();

    // the big screen says whose request it is when the song starts, not when a screen opens halfway through it
    let ask = {...base, now: entry("A - x"), next: []};
    const Q = vis("/presenter", () => ask), shout = () => Q.D.getElementById("shout");
    await wait(300);
    const quiet = shout().hidden;
    ask = {...ask, now: entry("B - y", {by: "Priya"}), position_s: 2};
    await wait(1100);
    check("requests: the big screen shouts the name when a requested song starts", quiet && !shout().hidden && shout().textContent === "Priyaasked for this one", [quiet, shout().hidden, shout().textContent]);
    await wait(5100);
    check("requests: it goes after five seconds and the small tag stays", shout().hidden && Q.D.getElementById("nowby").textContent === "Requested by Priya" && !Q.errors.length, Q.errors);
    Q.dom.window.close();
    const Late = vis("/presenter", () => ({...base, now: entry("B - y", {by: "Priya"}), position_s: 40}));
    await wait(300);
    check("requests: no shout for a song already well under way", Late.D.getElementById("shout").hidden && !Late.D.getElementById("nowby").hidden, Late.errors);
    Late.dom.window.close();

    // the world follows the playing song's energy; a mix into a song of another energy migrates; an echo-out says so
    const low = entry("A - x", {energy: "low"}), max = entry("B - y", {energy: "max"}), mid = entry("C - z", {energy: "medium"});
    let ws = {...base, now: low, next: [max]};
    const Wv = vis("/presenter", () => ws);
    await wait(300);
    const s2 = Wv.G().stats;
    check("worlds: a low song shows the koi world", s2.world === "koi", s2.world);
    ws = {...base, now: low, next: [], mixing: {from: "A - x", to: "B - y", kind: "blend", progress: 0.3}};
    await wait(1100);
    check("worlds: mixing into a max song heads for Holi, with migrating motes", s2.world === "holi" && s2.mixKind === "blend" && s2.motes > 0, [s2.world, s2.mixKind, s2.motes]);
    Wv.run(500);
    ws = {...base, now: max, next: [mid]};
    await wait(1100);
    Wv.run(1200);
    check("worlds: after the mix the max song's world stays", s2.world === "holi" && s2.mixKind === null, [s2.world, s2.mixKind]);
    ws = {...base, now: max, next: [], mixing: {from: "B - y", to: "C - z", kind: "echo", progress: 0.2}};
    await wait(1100);
    check("worlds: an echo-out into a medium song heads for the lanterns as an echo", s2.world === "lanterns" && s2.mixKind === "echo", [s2.world, s2.mixKind]);
    ws = {...base, now: entry("D - w", {energy: undefined}), next: [], level: "high"};
    await wait(1100);
    Wv.run(1000);
    check("worlds: a song without an energy word follows the level (high: flowers)", s2.world === "flowers" && !Wv.errors.length, [s2.world, Wv.errors]);
    Wv.dom.window.close();

    // admin: the Visuals menu and the Kaleidoscope switch take effect, are kept in this browser, and ride on the Presenter link
    const A = vis("/", () => base);
    await wait(300);
    check("low-power host never starts the garden", !A.G() && !A.dom.window.rafs);
    A.D.getElementById("lowpower").click();
    const sel = A.D.getElementById("vis"), aG = A.G();
    check("admin visuals: Auto by default, world from the song, no Kaleidoscope switch", sel.value === "auto" && !A.D.getElementById("kaleido")
      && aG.stats.world === "koi" && aG.kaleido === false, [sel.value, aG.stats.world, aG.kaleido]);
    sel.value = "flowers"; sel.dispatchEvent(new A.dom.window.Event("change"));
    const saved = JSON.parse(A.dom.window.localStorage.getItem("algo-visuals")), link = A.D.querySelector('nav.tabs a[data-to="screen"]').getAttribute("href");
    check("admin visuals: Flowers applies at once, is stored, and the Presenter link carries it",
      aG.stats.world === "flowers" && saved.world === "flowers" && link === `/p/${CODE}/screen?world=flowers`, [aG.stats.world, saved, link]);
    A.dom.window.close();
    const U = vis("/presenter?world=lanterns&kaleido=1", () => base);
    await wait(300);
    check("presenter: ?world=lanterns&kaleido=1 picks the world and turns on the kaleidoscope", U.G().stats.world === "lanterns" && U.G().kaleido === true, [U.G().stats.world, U.G().kaleido]);
    U.dom.window.close();
    const Sv = vis("/presenter", () => base, {stored: {world: "holi", kaleido: false}});
    await wait(300);
    check("presenter: without URL params it follows this browser's choice", Sv.G().stats.world === "holi", Sv.G().stats.world);
    Sv.dom.window.close();
    const Gv = vis("/guest?world=holi&kaleido=1", () => base, {stored: {world: "flowers", kaleido: true}});
    await wait(300);
    check("guest (old server, no visuals in state): Auto, no kaleidoscope", !Gv.G() && Gv.dom.window.eval("vis.world === 'auto' && !vis.kaleido"), Gv.errors);
    Gv.dom.window.close();
    for (const path of ["/guest", "/presenter"]) {   // the admin's pick reaches every screen through /state
      const Sy = vis(path, () => ({...base, visuals: {world: "holi", kaleido: true}}), {stored: {world: "flowers", kaleido: false}});
      await wait(300);
      if (path === "/guest") check("guest receives settings without starting visuals", !Sy.G() && Sy.dom.window.eval("vis.world === 'holi' && vis.kaleido"), Sy.errors);
      else check(`${path.slice(1)}: follows the admin's visuals from the server (Holi + kaleidoscope)`, Sy.G().stats.world === "holi" && Sy.G().kaleido === true, [Sy.G().stats.world, Sy.G().kaleido]);
      Sy.dom.window.close();
    }

    // no pulse (older server) or pulse: null falls back to the BPM beat, without errors
    for (const [name, st0] of [["no pulse key", base], ["pulse null", {...base, pulse: null}], ["pulse without beats", {...base, pulse: {server_s: 3, beats: []}}]]) {
      const F = vis("/presenter", () => st0);
      await wait(300);
      F.run(2000);
      const fs = F.G().stats;
      check(`fallback (${name}): beats from the BPM (97 BPM: 3 in 2 s), no errors`, fs.mode === "bpm" && fs.beats >= 3 && fs.beats <= 4 && !F.errors.length
        && F.D.getElementById("err").textContent === "", [fs.mode, fs.beats, F.errors]);
      F.dom.window.close();
    }

    // reduced motion: no animation loop, only still frames, one per song, swapped with a slow fade
    let cs = base;
    const R = vis("/presenter", () => cs, {calmMotion: true});
    await wait(300);
    const rs = R.G().stats;
    check("reduced motion: no animation frames requested or drawn; one still frame", R.dom.window.rafs === 0 && rs.frames === 0 && rs.stills === 1, [R.dom.window.rafs, rs.frames, rs.stills]);
    await wait(1100);
    check("reduced motion: the same song again paints nothing new", rs.stills === 1, rs.stills);
    cs = {...base, now: entry("Malhari - Bajirao Mastani", {energy: "max"})};
    await wait(2600);
    check("reduced motion: a new song gets a new still after a slow fade, still no frames", rs.stills === 2 && rs.world === "holi" && rs.frames === 0 && R.dom.window.rafs === 0
      && /opacity 1.2s/.test(R.D.getElementById("garden").style.transition) && !R.errors.length, [rs.stills, rs.world, rs.frames, R.errors]);
    R.dom.window.close();

    // mood theme: the picked vibe first, else the picked mood, else the song's own mood; one m-* class on <html>, its colours and the visual's weather
    let ms = {...base, vibe: "romantic", mood: "romantic", level: "medium"};
    const Mv = vis("/presenter", () => ms);
    await wait(300);
    const H = Mv.D.documentElement, theme = () => [...H.classList].filter(c => c.startsWith("m-")).join(),
      acc = () => Mv.dom.window.getComputedStyle(H).getPropertyValue("--acc").trim().toUpperCase();
    const seen = [[theme(), acc(), Mv.G().mood]];
    for (const [st, want] of [[{vibe: "sad", mood: "sad", level: "low"}, "m-sad"], [{vibe: null, mood: "auto", level: "low", now: entry("X - y", {mood: "chill"})}, "m-chill"],
      [{vibe: null, mood: "party", level: "max"}, "m-peak"], [{vibe: null, mood: "auto", level: "high", now: entry("Z - y", {mood: "bright/driving"})}, "m-party"]]) {
      ms = {...base, ...st};
      await wait(1100);
      seen.push([theme(), acc(), Mv.G().mood, want]);
    }
    check("mood theme: romantic, sad, chill (song's mood), peak (party at max), party (unknown mood, high level), one class at a time",
      seen.map(x => x[0]).join() === "m-romantic,m-sad,m-chill,m-peak,m-party" && seen.every(x => x[0] === "m-" + x[2]), seen);
    check("mood theme: each mood sets its own accent colour", seen[0][1] === "#FF7AB6" && seen[1][1] === "#9DB0E8" && new Set(seen.map(x => x[1])).size === 5, seen.map(x => x[1]));
    check("mood theme: no script or display errors", !Mv.errors.length && Mv.D.getElementById("err").textContent === "", [Mv.errors, Mv.D.getElementById("err").textContent]);
    Mv.run(3000);
    check("mood theme: peak/party weather runs in the visual without errors", !Mv.errors.length && Mv.G().stats.frames > 100, [Mv.errors, Mv.G().stats.frames]);
    Mv.dom.window.close();
  }

  console.log(failures ? `\n${failures} FAILED` : "\nALL PASS");
  process.exit(failures ? 1 : 0);
})();
