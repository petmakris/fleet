"""fleet page: this computer's page, served on loopback (`fleet ui`; `fleet ui url` prints the sign-in link).

One page, two views (ui/index.html, app.js, app.css): Clusters and the live Sessions list. Routes, exactly:
  GET  /api/sessions          the live list (`fleet sessions --json` rows)
  GET  /api/clusters          fleet_watch.show(name) for every cluster
  POST /api/open              {id} or {cluster, member}      -> fleet_tab.open(target)
  POST /api/clusters/brief    {cluster, text}                -> one line to the manager (`fleet cluster brief`)
  POST /api/stop              {id}                           -> `fleet stop <id>`
  /, /login and the static files.
No route names another computer, and no body carries a command: a write names a session or a cluster member and
the server builds the call itself (argument lists, never a shell). The token, cookie, Host, Origin and
Sec-Fetch-Site guards are the ones the page always had. The page reads on open, on focus and after an action.

Data comes from core's modules: fleet (sessions_rows, stop_target), fleet_cluster (names, brief), fleet_watch (show), fleet_tab (open). With
FLEET_PAGE_FIXTURES=<folder> (tests and tools/fleet_ui_e2e.py) it reads sessions.json and clusters.json there and
records each write in writes.json instead of acting. Stdlib only.
"""
import hmac
import json
import os
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import fleet
from fleet import FleetError, fleet_home, log_line


UI_PORT = 8797
UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml",
         ".webp": "image/webp"}
PAGE_POSTS = ("/api/open", "/api/clusters/brief", "/api/stop")
FIXTURES_ENV = "FLEET_PAGE_FIXTURES"
NAME_MAX, TEXT_MAX = 80, 2000


def ui_settings(port=None, host=None):
    try:
        with open(os.path.join(fleet_home(), "ui.json")) as f:
            conf = json.load(f)
    except (OSError, ValueError):
        conf = {}
    conf = conf if isinstance(conf, dict) else {}
    return (port if port is not None else int(conf.get("port") or UI_PORT),
            host or conf.get("host") or "127.0.0.1")


LOOPBACK = ("127.0.0.1", "::1", "localhost")
POST_MAX = 65536
COOKIE = "fleet_ui"


def ui_conf():
    try:
        with open(os.path.join(fleet_home(), "ui.json")) as f:
            conf = json.load(f)
    except (OSError, ValueError):
        return {}
    return conf if isinstance(conf, dict) else {}


def shared_token():
    """The owner's one password for all their own services: the first line of ~/.config/shared-token
    (FLEET_SHARED_TOKEN_FILE moves it), or "" when there is none."""
    path = os.path.expanduser(os.environ.get("FLEET_SHARED_TOKEN_FILE") or "~/.config/shared-token")
    try:
        with open(path, encoding="utf-8") as f:
            return f.readline().strip()
    except (OSError, UnicodeDecodeError):
        return ""


def ui_token():
    """The page's secret: `token` in $FLEET_HOME/ui.json when set, else the shared password (see
    shared_token), else one made on first use with secrets.token_urlsafe and written 0600 into ui.json,
    keeping its other keys (port, host, hosts)."""
    conf = ui_conf()
    tok = conf.get("token")
    if isinstance(tok, str) and len(tok) >= 20:
        return tok
    shared = shared_token()
    if shared:
        return shared
    conf["token"] = secrets.token_urlsafe(32)
    path = os.path.join(fleet.private_home(), "ui.json")
    tmp = "%s.%d.tmp" % (path, os.getpid())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(conf, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return conf["token"]


def sign_in_page(wrong):
    """The page's own sign-in form, shown at / until the browser holds the cookie. It posts the password
    to /login, which sets the same cookie the `fleet ui url` link does."""
    note = '<p class="bad">That password is not right.</p>' if wrong else ""
    return (SIGN_IN_HTML % note).encode()


SIGN_IN_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Fleet: sign in</title>
<style>
:root{--bg:#eef0f4;--card:#fff;--text:#1a1d2d;--dim:#5d6275;--line:#d5d8e0;--accent:#0c8299;--bad:#c2333a}
@media (prefers-color-scheme: dark){:root{--bg:#14161d;--card:#1f222c;--text:#e8eaf0;--dim:#a2a7b8;--line:#343846;--accent:#3cc3da;--bad:#ff8087}}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);
color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;padding:16px}
form{width:100%%;max-width:360px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:28px;
box-shadow:0 12px 32px rgba(0,0,0,.12)}h1{margin:0 0 4px;font-size:22px}p{margin:0 0 18px;color:var(--dim)}
label{display:block;font-weight:600;margin-bottom:6px}input{width:100%%;font:inherit;padding:10px 12px;border-radius:9px;
border:1px solid var(--line);background:var(--bg);color:var(--text)}input:focus{outline:none;border-color:var(--accent);
box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 30%%,transparent)}button{margin-top:16px;width:100%%;font:inherit;
font-weight:650;padding:10px;border:0;border-radius:9px;background:var(--accent);color:#fff;cursor:pointer}
.bad{color:var(--bad);font-weight:600;margin:12px 0 0}
</style></head><body>
<form method="post" action="/login"><h1>Fleet</h1><p>Sign in once in this browser; it stays signed in for a year.</p>
<label for="pw">Password</label><input id="pw" name="password" type="password" autocomplete="current-password" autofocus required>
%s<button type="submit">Sign in</button></form></body></html>"""


def cookie_value(header, name=COOKIE):
    for part in (header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == name:
            return v
    return ""


def request_token_ok(headers, token):
    """True when the request carries the page's token as a cookie or as `Authorization: Bearer`."""
    given = cookie_value(headers.get("Cookie"))
    auth = headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        given = auth[7:].strip()
    return bool(given) and hmac.compare_digest(given.encode(), token.encode())


def ui_url(port=None, host=None):
    """The link that opens the page signed in: /login?t=<token> sets the cookie and redirects to /. The https
    name is the first non-loopback entry of `hosts` in ui.json (a proxy's name); without one, the loopback
    address of the server."""
    tok = ui_token()
    conf = ui_conf()
    proxied = [h for h in (conf.get("hosts") or []) if isinstance(h, str) and h not in LOOPBACK]
    if proxied:
        return "https://%s/login?t=%s" % (proxied[0], tok)
    port, host = ui_settings(port, host)
    host = "127.0.0.1" if host in ("0.0.0.0", "") else host
    return "http://%s:%d/login?t=%s" % ("[%s]" % host if ":" in host else host, port, tok)


def ui_hosts():
    """Host names the page answers to: loopback names, plus any `hosts` in ui.json (a name a local reverse
    proxy forwards under)."""
    try:
        with open(os.path.join(fleet_home(), "ui.json")) as f:
            extra = json.load(f).get("hosts") or []
    except (OSError, ValueError, AttributeError):
        extra = []
    return set(LOOPBACK) | {h for h in extra if isinstance(h, str)}


def host_name(header):
    h = (header or "").strip().lower()
    if h.startswith("["):
        return h[1:h.find("]")] if "]" in h else ""
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def host_refusal(headers):
    """Why a request is refused for its Host (DNS rebinding makes a hostile page reach loopback under its own
    name), or None. Applies to every request, static files included."""
    host = headers.get("Host") or ""
    if host_name(host) not in ui_hosts():
        return "unknown Host %r; add it to \"hosts\" in ui.json if a proxy forwards under it" % host
    return None


def api_refusal(bound, headers, post):
    """Why the page API refuses this request, or None. The list shows what sessions are doing and the POSTs open
    tabs and stop sessions, so: the server must listen on loopback; the Host must be a name of this machine (DNS rebinding
    makes a hostile page reach loopback under its own name); a POST must come from this page (Origin equal to
    Host, Sec-Fetch-Site not cross-site) and be JSON, which a cross-origin form cannot send."""
    if bound not in ("127.0.0.1", "::1"):
        return "the page API is served only when fleet ui listens on loopback (it listens on %s)" % bound
    host = headers.get("Host") or ""
    why = host_refusal(headers)
    if why:
        return why
    if post:
        origin = headers.get("Origin") or ""
        if urlparse(origin).netloc != host or urlparse(origin).scheme not in ("http", "https"):
            return "a write must come from the fleet page itself (Origin %r)" % origin
        if headers.get("Sec-Fetch-Site") not in (None, "same-origin"):
            return "a write must come from the fleet page itself (Sec-Fetch-Site %s)" % headers.get("Sec-Fetch-Site")
        if not (headers.get("Content-Type") or "").lower().startswith("application/json"):
            return "a write must be application/json"
    return None



# ---------------------------------------------------------------- what the page reads and does

def _text(body, key, limit, required=True):
    v = body.get(key)
    if v is None and not required:
        return ""
    if not isinstance(v, str) or not v.strip() or len(v) > limit or "\x00" in v:
        raise FleetError("fleet: %r must be text of at most %d characters." % (key, limit))
    return v


class Backend:
    """The page's data and writes, from core's modules (imported when first used). Each method returns JSON-able
    data or raises FleetError, which the page shows."""

    def sessions(self):
        return {"rows": fleet.sessions_rows()}

    def clusters(self):
        import fleet_cluster
        import fleet_watch
        return {"clusters": [fleet_watch.show(n) for n in fleet_cluster.names()]}

    def open(self, target):
        import fleet_tab
        return fleet_tab.open(target)

    def brief(self, cluster, text):
        import fleet_cluster
        res = fleet_cluster.brief(cluster, text)
        if not res.get("sent"):
            raise FleetError(res.get("why") or "fleet: the line was not sent.")
        return {"sent": res.get("state") or "idle", "at": time.time()}

    def stop(self, sid):
        return fleet.stop_target(sid)


class FixtureBackend(Backend):
    """Reads sessions.json and clusters.json from a folder and records every write in writes.json."""

    def __init__(self, folder):
        self.folder = folder

    def _read(self, name):
        try:
            with open(os.path.join(self.folder, name), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            raise FleetError("fleet: no %s in the fixtures folder." % name)

    def _wrote(self, entry):
        path = os.path.join(self.folder, "writes.json")
        try:
            with open(path, encoding="utf-8") as f:
                items = json.load(f)
        except (OSError, ValueError):
            items = []
        items.append(entry)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(items, f)

    def sessions(self):
        rows = self._read("sessions.json")
        return {"rows": rows["rows"] if isinstance(rows, dict) else rows}

    def clusters(self):
        data = self._read("clusters.json")
        return {"clusters": data["clusters"] if isinstance(data, dict) else data}

    def open(self, target):
        self._wrote({"open": target})
        return {"ok": True, "message": "opened %s" % target}

    def brief(self, cluster, text):
        self._wrote({"brief": {"cluster": cluster, "text": text}})
        return {"sent": "idle", "at": time.time()}

    def stop(self, sid):
        self._wrote({"stop": sid})
        return {"output": "stopped %s" % sid}


def default_backend():
    folder = os.environ.get(FIXTURES_ENV)
    return FixtureBackend(folder) if folder else Backend()


def page_post(path, body, backend):
    """The page's writes -> (status, json). A request names a session by id, or a member by cluster and short name,
    or a cluster and a line of text. It never carries a command."""
    try:
        if path == "/api/open":
            if "id" in body:
                target = _text(body, "id", 16)
            else:
                target = "%s/%s" % (_text(body, "cluster", NAME_MAX), _text(body, "member", NAME_MAX))
            return 200, backend.open(target)
        if path == "/api/clusters/brief":
            return 200, backend.brief(_text(body, "cluster", NAME_MAX), _text(body, "text", TEXT_MAX))
        if path == "/api/stop":
            return 200, backend.stop(_text(body, "id", 16))
        return 404, {"error": "not found"}
    except FleetError as e:
        return 400, {"error": str(e).splitlines()[0] if str(e) else "failed"}


def make_handler(backend, token):
    writes = PAGE_POSTS
    api = {"/api/sessions": backend.sessions, "/api/clusters": backend.clusters}  # loopback only, like the writes

    class Handler(BaseHTTPRequestHandler):
        server_version = "fleet-page"
        timeout = 30  # a client that connects and says nothing must not hold a thread and a socket forever

        def log_message(self, *a):
            pass

        def send_body(self, code, ctype, data, extra=()):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def send_json(self, code, data):
            self.send_body(code, "application/json", json.dumps(data).encode())

        def refuse(self, post, strict=True):
            """403 for a request the page must not answer (Host, and for the API and writes the loopback and
            Origin rules); 401 without the token. True when it answered."""
            why = api_refusal(self.server.server_address[0], self.headers, post) if strict \
                else host_refusal(self.headers)
            if why:
                self.send_json(403, {"error": why})
                return True
            if not request_token_ok(self.headers, token):
                if urlparse(self.path).path == "/":
                    self.send_body(401, "text/html; charset=utf-8", sign_in_page(False))
                    return True
                self.send_json(401, {"error": "not signed in: run `fleet ui url` on the machine that serves "
                                              "this page and open the link it prints"})
                return True
            return False

        def login(self, given=None):
            why = host_refusal(self.headers)
            if why:
                return self.send_json(403, {"error": why})
            form = given is not None
            if not form:
                given = (parse_qs(urlparse(self.path).query).get("t") or [""])[0]
            if not given or not hmac.compare_digest(given.encode(), token.encode()):
                if form:
                    time.sleep(1)  # a password typed from memory is short: make guessing slow
                    return self.send_body(401, "text/html; charset=utf-8", sign_in_page(True))
                return self.send_json(401, {"error": "wrong or missing token: run `fleet ui url` for a fresh link"})
            cookie = "%s=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000" % (COOKIE, token)
            if (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() == "https":
                cookie += "; Secure"  # only ever added, never trusted to loosen anything
            self.send_body(303, "text/plain", b"signed in", [("Location", "/"), ("Set-Cookie", cookie)])

        def do_POST(self):
            self.handle_post()

        def handle_post(self):
            path = urlparse(self.path).path
            if path == "/login":
                n = int(self.headers.get("Content-Length") or 0)
                fields = parse_qs(self.rfile.read(min(n, 4096)).decode("utf-8", "replace"))
                return self.login((fields.get("password") or [""])[0])
            if path not in writes:
                return self.send_json(404, {"error": "not found"})
            if self.refuse(True):
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > POST_MAX:
                    raise ValueError("too large")
                body = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("not an object")
            except ValueError as e:
                return self.send_json(400, {"error": "bad request: %s" % e})
            try:
                code, data = page_post(path, body, backend)
            except Exception as e:
                code, data = 500, {"error": str(e)}
            self.send_json(code, data)

        def do_GET(self):
            self.handle_get()

        def handle_get(self):
            path = urlparse(self.path).path
            if path == "/login":
                return self.login()
            if self.refuse(False, strict=path.startswith("/api/")):
                return
            if path in api:
                try:
                    data = api[path]()
                except FleetError as e:
                    return self.send_json(502, {"error": str(e).splitlines()[0] if str(e) else "failed"})
                except Exception as e:  # a broken read is shown, never fatal
                    log_line("page: %s failed: %s" % (path, e))
                    return self.send_json(500, {"error": str(e)})
                return self.send_json(200, data)
            if path.startswith("/api/"):
                return self.send_json(404, {"error": "not found"})
            name = "index.html" if path == "/" else path.lstrip("/")
            full = os.path.realpath(os.path.join(UI_DIR, name))
            ext = os.path.splitext(full)[1]
            if os.path.dirname(full) != os.path.realpath(UI_DIR) or ext not in TYPES or not os.path.isfile(full):
                return self.send_body(404, "text/plain", b"not found")
            with open(full, "rb") as f:
                self.send_body(200, TYPES[ext], f.read())

        do_HEAD = do_GET

    return Handler


def make_server(port=None, host=None, backend=None):
    port, host = ui_settings(port, host)
    token = ui_token()
    srv = ThreadingHTTPServer((host, port), make_handler(backend or default_backend(), token))
    srv.daemon_threads = True
    srv.fleet_token = token
    return srv


def serve(port=None, host=None):
    try:
        srv = make_server(port, host)
    except OSError as e:
        raise FleetError("fleet: cannot listen on %s:%s (%s)." % (host or ui_settings()[1], port or ui_settings()[0], e))
    print("fleet page on http://%s:%d/ (sign in with the link `fleet ui url` prints)" % srv.server_address[:2], flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def verb(what, port=None, host=None):
    """`fleet ui`: serve, or print the sign-in link (`url`)."""
    if what == "url":
        print(ui_url(port, host))
    else:
        serve(port, host)
