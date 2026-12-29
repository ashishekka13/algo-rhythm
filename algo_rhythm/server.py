"""algo-rhythm web server: stateless. The host's browser plays and mixes the music; this serves the pages, the
library's audio, the plan (which song next, and the recipe for each join) and a party's shared state, which lives in
the database (DATABASE_URL: Cloud SQL in production, SQLite on a laptop).

    python -m algo_rhythm.server [LIBRARY]       http://127.0.0.1:8765 (PORT, HOST); Cloud Run runs the same

Pages: /  (start a party or join one), /p/CODE/host (the host: plays the music), /p/CODE (guests: requests, votes,
reactions), /p/CODE/screen (the big screen). API under /api (see /docs); live updates on the WebSocket /ws/p/CODE.
The host's actions carry its key (header X-Host-Key; ?key= on the WebSocket), returned once when the party is made.
"""
import argparse
import asyncio
import hmac
import html
import json
import logging
import os
import re
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from algo_rhythm import (accounts, config, hub, library, live, live_plan, notify, party, places, report, repository,
                         storage)

log = logging.getLogger("algo_rhythm.server")
MAX_BODY = 4096
STATIC = Path(__file__).parent / "static"
CODE = re.compile(r"[A-Z2-9]{4,12}")


class JsonLogs(logging.Formatter):
    """One JSON object per line, so a log collector (Cloud Logging, Loki) can index the fields."""

    def format(self, r):
        out = {"t": self.formatTime(r, "%Y-%m-%dT%H:%M:%S"), "severity": r.levelname, "logger": r.name, "message": r.getMessage()}
        if r.exc_info:
            out["exc"] = self.formatException(r.exc_info)
        return json.dumps(out)


def setup_logging(level="INFO"):
    h = logging.StreamHandler()
    h.setFormatter(JsonLogs())
    logging.basicConfig(level=level, handlers=[h], force=True)


def signed_url(rel):
    """A short-lived URL for a file in the bucket, so the browser downloads audio straight from Cloud Storage. None
    when these credentials cannot sign (a user login on a laptop): the server then sends the file itself."""
    try:
        import datetime
        import google.auth
        import google.auth.transport.requests
        from google.oauth2 import service_account
        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        if not creds.valid:
            creds.refresh(google.auth.transport.requests.Request())
        # a key file signs by itself; Cloud Run's account signs through IAM (roles/iam.serviceAccountTokenCreator on
        # itself); a user login cannot sign at all (AttributeError: no service account email)
        kw = {} if isinstance(creds, service_account.Credentials) else {
            "service_account_email": creds.service_account_email, "access_token": creds.token}
        return storage._blob(rel).generate_signed_url(version="v4", expiration=datetime.timedelta(hours=2), method="GET", **kw)
    except Exception as e:
        log.warning("cannot sign a URL (%s): the server sends the file itself", type(e).__name__)
        return None


def from_edge(request):
    """True when the request came through the Cloudflare Worker in front of the domain (deploy/cloudflare/worker.js):
    it carries EDGE_SECRET, which the Worker and the service share. Only then are its forwarded headers believed."""
    secret = os.environ.get("EDGE_SECRET", "")
    return bool(secret) and hmac.compare_digest(request.headers.get("x-edge-secret", ""), secret)


def public_host(request):
    """The address the visitor typed (algo-rhythm.in through the Worker, else the run.app one)."""
    host = request.headers.get("x-forwarded-host") if from_edge(request) else None
    return host or request.headers.get("host", request.url.netloc)


def approve_html(user, err, token):
    """The page the signup email's Approve button opens: the account's details and one button (or why it cannot)."""
    esc = html.escape
    if user:
        when = user["created_at"].strftime("%d %b %Y, %H:%M UTC")
        rows = "".join(f"<dt>{k}</dt><dd>{esc(str(v))}</dd>" for k, v in
                       [("Username", user["username"]), ("Email", user["email"]), ("Signed up", when),
                        ("Account id", user["id"])])
        state = ('<p class="ok">Already approved. They can sign in and host.</p>' if user["active"] else
                 '<button id="go">Approve account</button><p id="msg" role="status"></p>')
        main = f"<h1>Approve {esc(user['username'])}?</h1><dl>{rows}</dl>{state}"
    else:
        main = f"<h1>Can't approve</h1><p class=\"err\">{esc(err)}</p>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Approve account · algo-rhythm</title>
<style>
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0e0e10;color:#f5f5f7;
  font:16px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;padding:16px;box-sizing:border-box}}
main{{width:100%;max-width:440px;background:#18181b;border:1px solid #27272a;border-radius:16px;padding:28px}}
h1{{font-size:22px;margin:0 0 16px}} dl{{display:grid;grid-template-columns:auto 1fr;gap:8px 16px;margin:0 0 24px}}
dt{{color:#a1a1aa}} dd{{margin:0;font-weight:600;word-break:break-all}}
button{{width:100%;background:#e8679a;color:#fff;border:0;border-radius:999px;font:700 16px/1 inherit;padding:14px;cursor:pointer}}
button:disabled{{opacity:.6;cursor:default}} .ok{{color:#2dd4bf;font-weight:600}} .err{{color:#fca5a5}}
#msg{{min-height:1.5em;text-align:center}}
</style></head><body><main>{main}</main>
<script>
const b = document.getElementById("go"), m = document.getElementById("msg");
if (b) b.onclick = async () => {{
  b.disabled = true; b.textContent = "Approving…"; m.textContent = ""; m.className = "";
  try {{
    const r = await fetch("/api/admin/approve", {{method: "POST", headers: {{"Content-Type": "application/json"}},
                                                  body: JSON.stringify({{t: {json.dumps(token).replace('<', chr(92) + 'u003c')}}})}});
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || "Could not approve");
    b.remove(); m.className = "ok";
    m.textContent = j.already ? "Already approved." : `Approved. ${{j.username}} can sign in and host now.`;
  }} catch (e) {{ b.disabled = false; b.textContent = "Approve account"; m.className = "err"; m.textContent = e.message; }}
}};
</script></body></html>"""


def create_app():
    app = FastAPI(title="algo-rhythm", docs_url="/docs", redoc_url=None)

    @app.on_event("startup")
    async def warm():
        await run_in_threadpool(library.get)  # the first request should not wait for the library
        app.state.listener = asyncio.create_task(hub.listen())  # other instances' party updates (PostgreSQL only)

    page_html = (STATIC / "live.html").read_bytes()
    report_html = (STATIC / "report.html").read_bytes()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method == "POST":
            # Non-simple content type: a page on another site cannot send this without a preflight we refuse.
            if request.headers.get("content-type", "").split(";")[0] != "application/json":
                return JSONResponse({"error": "send application/json"}, 415)
            if not 0 < int(request.headers.get("content-length") or 0) <= MAX_BODY:
                return JSONResponse({"error": "bad body size"}, 400)
        return await call_next(request)

    async def body(request):
        try:
            data = json.loads(await request.body())
        except ValueError:
            raise ValueError("body is not JSON")
        if not isinstance(data, dict):
            raise ValueError("body must be a JSON object")
        return data

    def check(code):
        if not CODE.fullmatch(code):
            raise party.NotFound("no such party")

    async def host_of(request, code):
        check(code)
        if not await run_in_threadpool(party.is_host, code, request.headers.get("x-host-key")):
            raise PermissionError("only the host can do that")

    async def answer(code, fn, host=False):
        """Run fn, tell every screen, and return the view (the host's, with its player's part, to the host). Both off
        the event loop: they wait on the database, and a wait there must never stall the other screens' sockets."""
        await run_in_threadpool(fn)
        hub.publish(code)
        return JSONResponse(await run_in_threadpool(party.view, code, host), headers={"Cache-Control": "no-store"})

    async def is_host(request, code):
        return await run_in_threadpool(party.is_host, code, request.headers.get("x-host-key"))

    @app.exception_handler(ValueError)
    async def bad_input(request, e):
        return JSONResponse({"error": str(e)}, 400)

    @app.exception_handler(KeyError)
    async def missing(request, e):
        return JSONResponse({"error": f"missing {e}"}, 400)

    @app.exception_handler(PermissionError)
    async def forbidden(request, e):
        return JSONResponse({"error": str(e)}, 403)

    @app.exception_handler(party.NotFound)
    async def not_found(request, e):
        return JSONResponse({"error": str(e)}, 404)

    @app.exception_handler(party.RateLimited)
    async def limited(request, e):
        return JSONResponse({"error": str(e)}, 429)

    @app.exception_handler(party.Conflict)
    async def conflict(request, e):
        return JSONResponse({"error": str(e)}, 409)

    # ---- pages
    def page():
        return HTMLResponse(page_html, headers={"Cache-Control": "no-store"})

    @app.get("/")
    def landing():
        return page()

    @app.get("/login")
    def login_page():  # the start page, opened at its sign-in form
        return page()

    @app.get("/p/{code}")
    def guest(code: str):
        return page()

    @app.get("/p/{code}/host")
    def host_page(code: str):
        return page()

    @app.get("/p/{code}/screen")
    def screen(code: str):
        return page()

    @app.get("/p/{code}/report")
    def report_page(code: str):  # the shell only: the figures come from the API, for the host
        return HTMLResponse(report_html, headers={"Cache-Control": "no-store"})

    @app.get("/qr/{code}.svg")
    def qr(code: str, request: Request):
        """A QR code of the party's guest page, for the big screen and the host to show: scan it to join."""
        if not re.fullmatch(r"[A-Za-z0-9]{1,12}", code):
            return JSONResponse({"error": "not found"}, 404)
        import io
        import segno
        scheme = request.headers.get("x-forwarded-proto") or request.url.scheme  # Cloud Run ends TLS in front
        buf = io.BytesIO()
        segno.make(f"{scheme}://{public_host(request)}/p/{code.upper()}", error="m").save(
            buf, kind="svg", scale=8, border=2, dark="#09090B", light="#FFFFFF", xmldecl=False, svgns=True)
        return Response(buf.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=3600"})

    BRAND = {"wordmark.png": "image/png", "icon.svg": "image/svg+xml", "favicon-32.png": "image/png", "apple-touch-icon.png": "image/png",
             "icon-192.png": "image/png", "icon-512.png": "image/png", "icon-maskable-512.png": "image/png",
             "brand.woff2": "font/woff2", "manifest.webmanifest": "application/manifest+json"}

    @app.get("/static/{name}")
    def static(name: str):
        if name in ("visuals.js", "player.js", "cassette.js"):
            return Response((STATIC / name).read_bytes(), media_type="text/javascript", headers={"Cache-Control": "no-store"})
        if name in BRAND:  # the logo's files: they change only with a release
            return Response((STATIC / name).read_bytes(), media_type=BRAND[name], headers={"Cache-Control": "public, max-age=86400"})
        return JSONResponse({"error": "not found"}, 404)

    @app.get("/favicon.ico")
    def favicon():
        return Response((STATIC / "favicon-32.png").read_bytes(), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/health")
    @app.get("/healthz")  # Cloud Run's front end answers /healthz itself: use /health there
    def healthz():
        lib = library.get()
        return {"ok": True, "songs": len(lib.songs)}

    # ---- the library
    @app.get("/api/songs")
    def songs():
        return [{"file": s["file"], "name": s["name"], "mood": s["mood"]} for s in library.get().songs]

    @app.get("/api/search")
    def search_songs(q: str = ""):
        from algo_rhythm import search
        songs = library.get().songs
        named = set(search.name_hits(q, songs))  # the rest are only similar in meaning: the page says so
        return [{"file": songs[i]["file"], "name": songs[i]["name"], "mood": songs[i]["mood"], "named": i in named}
                for i in search.find(q, songs)]

    @app.get("/media/{rel:path}")
    def media_file(rel: str):
        """A song, a vocal stem, an asset or a song's art: from the bucket (a signed URL) or from the library folder."""
        if not library.allowed_media(rel) and not re.fullmatch(r"art/[0-9a-f]{16}\.jpg", rel):
            return JSONResponse({"error": "no such file"}, 404)
        cache = {"Cache-Control": "public, max-age=86400"}
        url = config.settings().storage_url
        if url and url.startswith("gs://"):
            signed = signed_url(rel)
            if signed:
                return RedirectResponse(signed, 302, headers={"Cache-Control": "private, max-age=3000"})
        path = storage.local_path(rel, library.get().root)
        if not Path(path).exists():
            return JSONResponse({"error": "no such file"}, 404)
        kind = "image/jpeg" if rel.endswith(".jpg") else "audio/mpeg"
        return FileResponse(path, media_type=kind, headers=cache)

    @app.get("/art/{name}")
    def art_image(name: str):
        if not re.fullmatch(r"[0-9a-f]{16}\.jpg", name) or name not in library.get().art.values():
            return JSONResponse({"error": "no such image"}, 404)
        return media_file(f"art/{name}")

    # ---- host accounts: hosting needs one, joining does not
    def client_ip(request):
        # Through the domain the caller is Cloudflare's Worker: the visitor's address is the one it passes on
        if from_edge(request) and request.headers.get("x-client-ip"):
            return request.headers["x-client-ip"][:64]
        # Cloud Run appends the caller's address to X-Forwarded-For: the last entry is the one a client cannot forge
        fwd = request.headers.get("x-forwarded-for", "")
        return (fwd.split(",")[-1].strip() if fwd else (request.client.host if request.client else "?"))[:64]

    async def signed_in(request):
        return await run_in_threadpool(accounts.user_for, request.cookies.get(accounts.COOKIE))

    @app.get("/api/auth/me")
    async def me(request: Request):
        return JSONResponse({"user": await signed_in(request)}, headers={"Cache-Control": "no-store"})

    @app.post("/api/auth/register")
    async def register(request: Request):
        data = await body(request)
        try:
            name = await run_in_threadpool(accounts.register, data.get("username"), data.get("email"),
                                           data.get("password"), client_ip(request))
        except accounts.AuthError as e:
            return JSONResponse({"error": str(e)}, 400)
        except accounts.Limited as e:
            return JSONResponse({"error": str(e)}, 429)
        log.info("account %s signed up (waiting for approval)", name)
        # support gets an email with an Approve link, after the answer is sent: a slow email never holds up a signup
        return JSONResponse({"ok": True, "username": name, "active": False}, 201,
                            background=BackgroundTask(notify.new_signup, name, client_ip(request), public_host(request)))

    @app.post("/api/auth/login")
    async def login(request: Request):
        data = await body(request)
        try:
            token, name = await run_in_threadpool(accounts.login, data.get("username"), data.get("password"),
                                                  client_ip(request))
        except accounts.AuthError as e:
            return JSONResponse({"error": str(e)}, 401)
        except accounts.Limited as e:
            return JSONResponse({"error": str(e)}, 429)
        resp = JSONResponse({"user": {"username": name}})
        https = (request.headers.get("x-forwarded-proto") or request.url.scheme) == "https"
        resp.set_cookie(accounts.COOKIE, token, max_age=accounts.SESSION_DAYS * 86400, httponly=True, samesite="lax",
                        secure=https, path="/")
        return resp

    # ---- approving a signup from support's email (algo_rhythm.notify). The emailed link only shows this page: mail
    # scanners open links, so nothing changes until a person presses Approve, which POSTs the same signed token.
    @app.get("/admin/approve")
    async def approve_page(t: str = ""):
        try:
            user, err = await run_in_threadpool(accounts.check_approval, t), None
        except accounts.AuthError as e:
            user, err = None, str(e)
        return HTMLResponse(approve_html(user, err, t), headers={
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"})

    @app.post("/api/admin/approve")
    async def approve_account(request: Request):
        data = await body(request)
        try:
            user, now = await run_in_threadpool(accounts.approve, data.get("t"))
        except accounts.AuthError as e:
            return JSONResponse({"error": str(e)}, 400)
        if not now:
            return JSONResponse({"ok": True, "username": user["username"], "already": True})
        log.info("account %s approved from the signup email", user["username"])
        # the user hears about it by email, with a link to the site they signed up on (this one)
        return JSONResponse({"ok": True, "username": user["username"], "already": False},
                            background=BackgroundTask(notify.account_approved, user["username"], public_host(request)))

    @app.post("/api/auth/logout")
    async def logout(request: Request):
        await run_in_threadpool(accounts.logout, request.cookies.get(accounts.COOKIE))
        resp = JSONResponse({"user": None})
        resp.delete_cookie(accounts.COOKIE, path="/")
        return resp

    # ---- parties
    @app.post("/api/parties")
    async def create_party(request: Request):
        data = await body(request)
        user = await signed_in(request)
        if not user:
            return JSONResponse({"error": "Sign in to host a party.", "login": True}, 401)
        where = await run_in_threadpool(places.lookup, client_ip(request))  # city and country only; the IP is not kept
        code, key = await run_in_threadpool(party.create, data.get("level", "medium"), user["id"], where,
                                             data.get("sides"))
        log.info("party %s created by %s", code, user["username"])
        return {"code": code, "host_key": key, "host": f"/p/{code}/host", "guest": f"/p/{code}", "screen": f"/p/{code}/screen"}

    @app.get("/api/p/{code}/state")
    def state(code: str, request: Request):
        check(code)
        host = party.is_host(code, request.headers.get("x-host-key"))
        return JSONResponse(party.view(code, host=host), headers={"Cache-Control": "no-store"})

    @app.post("/api/p/{code}/sync")
    async def sync(code: str, request: Request):
        """The host's player says where the music is (the WebSocket does the same without a request)."""
        await host_of(request, code)
        data = await body(request)
        await run_in_threadpool(party.sync, code, data.get("playhead"), data.get("status"))
        return JSONResponse(await run_in_threadpool(party.view, code, True), headers={"Cache-Control": "no-store"})

    @app.post("/api/p/{code}/advance")
    async def advance(code: str, request: Request):
        """Make the next join ready (seconds of work). swap: true = put a fitting request in place of the next song."""
        await host_of(request, code)
        data = await body(request)
        done = await run_in_threadpool(party.advance, code, data.get("swap") is True)
        hub.publish(code)
        view = await run_in_threadpool(party.view, code, True)
        return JSONResponse({**view, "advance": done}, headers={"Cache-Control": "no-store"})

    @app.post("/api/p/{code}/transport")
    async def transport(code: str, request: Request):
        await host_of(request, code)
        data = await body(request)
        await run_in_threadpool(party.transport, code, data["action"])
        hub.publish(code)
        return JSONResponse(await run_in_threadpool(party.view, code, True), headers={"Cache-Control": "no-store"})

    async def report_host(request, code):
        """The report is the host's: the party's key (X-Host-Key, from the browser that hosted it), or the signed-in
        account that started the party (so the host can open it on another device without a key in the address)."""
        check(code)
        if await is_host(request, code):
            return
        user = await signed_in(request)
        if user and await run_in_threadpool(party.owner_of, code) == user["id"]:
            return
        if not await run_in_threadpool(party.exists, code):
            raise party.NotFound("no such party")
        raise PermissionError("only the host can see the report")

    @app.post("/api/p/{code}/end")
    async def end(code: str, request: Request):
        """End the night (asks twice on the page): the music stops for everyone; the report comes back."""
        await report_host(request, code)
        pid = await run_in_threadpool(party.end, code)
        hub.publish(code)
        return JSONResponse(await run_in_threadpool(report.build, pid, True), headers={"Cache-Control": "no-store"})

    @app.get("/api/p/{code}/report")
    async def party_report(code: str, request: Request):
        await report_host(request, code)
        pid = await run_in_threadpool(report.party_id_for, code)
        return JSONResponse(await run_in_threadpool(report.build, pid, True), headers={"Cache-Control": "no-store"})

    @app.post("/api/p/{code}/vibe")
    async def vibe(code: str, request: Request):
        await host_of(request, code)
        data = await body(request)
        if "vibe" in data:
            return await answer(code, lambda: party.act(code, lambda s, st: s.set_vibe(data["vibe"])), host=True)
        return await answer(code, lambda: party.act(code, lambda s, st: s.set_level(data["level"])), host=True)

    @app.post("/api/p/{code}/mood")
    async def mood(code: str, request: Request):
        await host_of(request, code)
        data = await body(request)
        return await answer(code, lambda: party.act(code, lambda s, st: s.set_mood(data["mood"])), host=True)

    @app.post("/api/p/{code}/visuals")
    async def visuals(code: str, request: Request):
        await host_of(request, code)
        data = await body(request)
        return await answer(code, lambda: party.set_visuals(code, data.get("world"), data.get("kaleido")), host=True)

    @app.post("/api/p/{code}/location")
    async def location(code: str, request: Request):
        await host_of(request, code)
        data = await body(request)
        return await answer(code, lambda: party.set_location(code, data.get("text", "")), host=True)

    @app.post("/api/p/{code}/trivia")
    async def trivia_switch(code: str, request: Request):
        await host_of(request, code)
        data = await body(request)
        return await answer(code, lambda: party.set_trivia(code, data.get("on")), host=True)

    @app.post("/api/p/{code}/sides")
    async def sides(code: str, request: Request):
        await host_of(request, code)
        data = await body(request)
        return await answer(code, lambda: party.set_sides(code, data["names"]), host=True)

    @app.post("/api/p/{code}/side")
    async def side(code: str, request: Request):
        check(code)
        data = await body(request)
        return await answer(code, lambda: party.join_side(code, data.get("guest"), data.get("name"), data.get("side")))

    @app.get("/api/p/{code}/card")
    async def card(code: str, guest: str = ""):
        """A guest's own card of the night, once it has ended (the report stays the host's)."""
        check(code)
        pid, st = await run_in_threadpool(party.read, code)
        if st["status"] != "ended":
            raise party.Conflict("the party is still on")
        return JSONResponse(await run_in_threadpool(report.card, pid, guest), headers={"Cache-Control": "no-store"})

    @app.post("/api/p/{code}/answer")
    async def trivia_answer(code: str, request: Request):
        check(code)
        data = await body(request)
        # no push to every screen per answer (a burst of them redrew every phone mid-tap): "N answered" comes with the
        # screens' regular refresh, once a second
        return await run_in_threadpool(party.trivia_answer, code, data.get("guest"), data.get("name"), data.get("round"),
                                       data.get("choice"))

    @app.get("/api/p/{code}/coins")
    async def trivia_coins(code: str, guest: str = ""):
        check(code)
        return JSONResponse(await run_in_threadpool(party.trivia_me, code, guest), headers={"Cache-Control": "no-store"})

    @app.post("/api/p/{code}/screen")
    async def screen_options(code: str, request: Request):
        await host_of(request, code)
        data = await body(request)
        return await answer(code, lambda: party.set_screen(
            code, data.get("qr"), data.get("board"), data.get("solo"), data.get("still")), host=True)

    @app.post("/api/p/{code}/memory")
    async def review_memory(code: str, request: Request):
        await host_of(request, code)
        data = await body(request)
        return await answer(code, lambda: party.review_memory(code, data.get("id"), data.get("approved")), host=True)

    @app.post("/api/p/{code}/request")
    async def request_song(code: str, request: Request):
        check(code)
        data = await body(request)
        host = await is_host(request, code)
        return await answer(code, lambda: party.request(
            code, data["file"], data.get("name"), host=host,
            memory=data.get("memory"), share_memory=data.get("share_memory")), host=host)

    @app.post("/api/p/{code}/feedback")
    async def feedback(code: str, request: Request):
        check(code)
        data = await body(request)
        host = await is_host(request, code)
        return await answer(code, lambda: party.vote(code, data.get("guest"), data.get("target"), data.get("value")), host=host)

    @app.post("/api/p/{code}/feedback/why")
    async def feedback_why(code: str, request: Request):
        check(code)
        data = await body(request)
        host = await is_host(request, code)
        return await answer(code, lambda: party.explain(code, data.get("guest"), data.get("position"), data.get("reasons"),
                                                        data.get("note")), host=host)

    @app.post("/api/p/{code}/react")
    async def react(code: str, request: Request):
        check(code)
        data = await body(request)
        return await answer(code, lambda: party.react(code, data.get("guest"), data.get("emoji")))

    @app.post("/api/p/{code}/talk")
    async def talk(code: str, request: Request):
        check(code)
        data = await body(request)
        host = await is_host(request, code)
        said = await run_in_threadpool(party.talk, code, data.get("text"), not host, data.get("name"))
        hub.publish(code)
        return {**await run_in_threadpool(party.view, code, host), "talk": said}

    @app.websocket("/ws/p/{code}")
    async def ws(websocket: WebSocket, code: str):
        if not CODE.fullmatch(code):
            await websocket.close(code=4404)
            return
        key = websocket.query_params.get("key")
        host = bool(key) and await run_in_threadpool(party.is_host, code, key)
        guest = websocket.query_params.get("g") if websocket.query_params.get("role") == "guest" else None
        await hub.serve(websocket, code, host, guest if guest and party.live_guest_id(guest) else None)

    return app


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cfg = config.settings()
    ap.add_argument("library", type=Path, nargs="?", default=cfg.library_dir,
                    help="local library folder (default LIBRARY_DIR); imported into the database if that is empty")
    ap.add_argument("--host", default=cfg.host)
    ap.add_argument("--port", type=int, default=cfg.port)
    ap.add_argument("--log-level", default=cfg.log_level)
    args = ap.parse_args(argv)
    setup_logging(args.log_level)
    if not cfg.database_url:
        sys.exit("set DATABASE_URL (Cloud SQL, or sqlite:///path.db on a laptop)")
    if args.library and not cfg.storage_url:
        _import_if_empty(Path(args.library).resolve())
    library.get()  # load the library before the first request
    log.info("ready on http://%s:%s", args.host, args.port)
    uvicorn.run(create_app(), host=args.host, port=args.port, log_config=None, ws_ping_interval=20, ws_ping_timeout=20)
    return 0


def _import_if_empty(lib_dir):
    """A laptop with a tagged library folder and an empty database: import it once (algo_rhythm.importer)."""
    from sqlalchemy import func, select
    from algo_rhythm import db, importer
    with repository.session() as s:
        n = s.scalar(select(func.count()).select_from(db.Song))
    if not n and (lib_dir / "tags").is_dir():
        log.info("empty database: importing %s", lib_dir)
        importer.main([str(lib_dir)])


def asgi():
    """For `uvicorn --factory algo_rhythm.server:asgi`."""
    setup_logging(config.settings().log_level)
    return create_app()


if __name__ == "__main__":
    sys.exit(main())
