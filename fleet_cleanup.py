"""Login clean-ups for the Accounts view: hide a server in a profile, show it again, remove a server entry from a
login, put a removed entry back, and the clean-ups the page suggests.

Stdlib only, Python 3.9+. Every change is named by the page (a profile, a login, a server name) and checked here
against a fresh read; the page never sends a command, a path or a server's address.

  hide / show  adds or drops `{"serverName": <name>}` in the profile's settings file `deniedMcpServers`, then commits
               that file (and the .args, when it did not name the settings file yet) in the profile's repository and
               pushes, as a profile save does. `deniedMcpServers` is the rule that takes a server out of a session's
               list; a `permissions.deny` entry `mcp__<server>` only blocks its tools, and a server nobody signed in
               to still shows (checked with `claude -p --output-format stream-json`: its init event lists the server
               under the deny rule and drops it under `deniedMcpServers`).
  remove       `claude mcp remove <name> -s user` with CLAUDE_CONFIG_DIR set to the login, after the entry is copied
               into `$FLEET_HOME/removed-servers.json` (mode 600: an entry can hold a token), so it can come back.
  add back     puts the copied entry back into the login's `.claude.json` (a fresh read, refused when the name is
               there again; an atomic write that keeps the file's mode), then drops the copy.

The suggestions are derived, never written down: servers nobody signed in to in the login a profile prefers (minus
the profile's keep list in profiles.json `cleanup.keep`), server entries that failed in every login that lists them,
and entries that need a sign-in when another login has a server of the same name signed in.
"""
import json
import os
import re
import subprocess
import tempfile
import time
import uuid

import fleet_accounts as acc
import fleet_profiles as prof

REMOVED_FILE = "removed-servers.json"
NAME_MAX = 200
CLAUDE_TIMEOUT = 60
BAD = ("needs sign-in", "failed")


class CleanupError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status


def _name(v, what="server"):
    if not isinstance(v, str) or not v.strip() or len(v) > NAME_MAX or re.search(r"[\x00-\x1f\x7f]", v):
        raise CleanupError(400, "%s must be a name of up to %d characters" % (what, NAME_MAX))
    return v


def family(name):
    """A server's name without the connector prefix and anything but letters and digits, lower case: "claude.ai
    NoteBox" and "notebox" are one family."""
    n = name.strip().lower()
    if n.startswith("claude.ai "):
        n = n[len("claude.ai "):]
    return re.sub(r"[^a-z0-9]", "", n)


def _tilde(path, home):
    return "~" + path[len(home):] if home and (path == home or path.startswith(home.rstrip("/") + "/")) else path


# ---- what the page needs besides the comparison


def keep_of(conf):
    """{profile: {"names": [...], "why": text}} from profiles.json `cleanup.keep`."""
    c = conf.get("cleanup") if isinstance(conf.get("cleanup"), dict) else {}
    keep = c.get("keep") if isinstance(c.get("keep"), dict) else {}
    out = {}
    for p, v in keep.items():
        if isinstance(v, list):
            v = {"names": v}
        if isinstance(v, dict):
            names = [n for n in v.get("names") or [] if isinstance(n, str)]
            out[p] = {"names": names, "why": v.get("why") if isinstance(v.get("why"), str) else ""}
    return out


def extras(conf, profiles, home):
    """profiles: fleet_profiles.read_profiles. -> {"profiles": [{name, hidden, login, command}], "commands":
    {login: start command}, "keep": keep_of(conf)}. A profile's login is the one its preferred start command uses."""
    cmds = []
    for c in conf.get("commands") if isinstance(conf.get("commands"), list) else []:
        if isinstance(c, dict) and isinstance(c.get("name"), str) and isinstance(c.get("dir"), str):
            cmds.append((c["name"], _tilde(prof.untilde(c["dir"]), home)))
    prefer = conf.get("prefer") if isinstance(conf.get("prefer"), dict) else {}
    commands = {}
    for name, login in cmds:
        commands.setdefault(login, name)
    out = []
    for p in profiles:
        cmd = prefer.get(p["name"]) if isinstance(prefer.get(p["name"]), str) else ""
        login = next((l for n, l in cmds if n == cmd), "")
        out.append({"name": p["name"], "hidden": list(p.get("deniedServers") or []), "login": login,
                    "command": cmd if login else ""})
    return {"profiles": out, "commands": commands, "keep": keep_of(conf)}


def _removed_path(fleet_home):
    return os.path.join(fleet_home, REMOVED_FILE)


def _read_removed(fleet_home):
    try:
        with open(_removed_path(fleet_home), encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return []
    return [r for r in v if isinstance(r, dict) and isinstance(r.get("id"), str)] if isinstance(v, list) else []


def _write_removed(fleet_home, items):
    os.makedirs(fleet_home, exist_ok=True)
    path = _removed_path(fleet_home)
    fd, tmp = tempfile.mkstemp(dir=fleet_home, prefix=".removed-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(items, f, indent=2)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def removed(fleet_home):
    """The entries Fleet removed and keeps a copy of, as the page sees them: id, login, name, at. Never the entry."""
    return [{"id": r["id"], "login": r.get("login", ""), "name": r.get("name", ""), "at": r.get("at", 0)}
            for r in _read_removed(fleet_home)]


# ---- suggestions (pure)


def suggest(data):
    """The clean-ups worth offering, from the accounts answer with extras, entries and removed. Each has a kind
    (hide-many, remove-many, sign-in), what it acts on, and a why built from the data, never from a name in code."""
    logins = [a["name"] for a in data.get("accounts") or []]
    rows = [r for r in data.get("rows") or [] if r.get("group") == "mcp"]
    entries = data.get("entries") or {}
    commands = data.get("commands") or {}
    keep = data.get("keep") or {}
    signins = []
    for r in rows:
        for l in logins:
            if r["cells"].get(l) != "needs sign-in" or r["label"] not in (entries.get(l) or {}):
                continue
            ok = [(o, x["label"]) for x in rows for o in logins
                  if o != l and x["cells"].get(o) == "connected" and family(x["label"]) == family(r["label"])]
            if ok:
                other, label = ok[0]
                signins.append({"kind": "sign-in", "id": "sign-in|%s|%s" % (r["label"], l), "server": r["label"],
                            "login": l, "command": commands.get(l, ""),
                            "title": "%s is listed for %s, but nobody signed in" % (r["label"], commands.get(l, l)),
                            "text": "So it gives no tools there.",
                            "why": "%s has %s signed in, so %s can have the same tools." % (
                                commands.get(other, other), label, commands.get(l, l))})
    signable = {(x["server"], x["login"]) for x in signins}
    out = []
    for p in data.get("profiles") or []:
        login = p.get("login")
        if login not in logins:
            continue
        hidden = set(p.get("hidden") or [])
        kept = keep.get(p["name"]) or {"names": [], "why": ""}
        items = []
        for r in rows:
            if r["cells"].get(login) != "needs sign-in" or r["label"] in hidden or (r["label"], login) in signable:
                continue
            if (entries.get(login) or {}).get(r["label"], {}).get("local"):
                continue
            items.append({"name": r["label"], "keep": r["label"] in kept["names"]})
        if items:
            n = sum(1 for i in items if not i["keep"])
            out.append({"kind": "hide-many", "id": "hide|" + p["name"], "profile": p["name"], "login": login,
                        "command": p.get("command") or "", "items": items, "keepWhy": kept["why"],
                        "title": "%d %s in sessions of profile %s %s a sign-in nobody did" % (
                            len(items), "server" if len(items) == 1 else "servers", p["name"],
                            "needs" if len(items) == 1 else "need"),
                        "text": "Each one says “needs sign-in” and gives no tools. Hiding writes it into profile "
                                "%s's off list; the login keeps it." % p["name"],
                        "why": "%s, so the list is easy to read.%s" % (
                            "1 row that never gives a tool goes" if n == 1 else "%d rows that never give a tool go" % n,
                            " The unticked ones stay: %s." % kept["why"] if kept["why"] and n < len(items) else "")})
    for r in rows:
        have = [l for l in logins if r["label"] in (entries.get(l) or {})]
        local = any((entries.get(l) or {}).get(r["label"], {}).get("local") for l in have)
        if have and not local and all(r["cells"].get(l) == "failed" for l in have):
            out.append({"kind": "remove-many", "id": "remove|" + r["label"], "server": r["label"], "logins": have,
                        "title": "%s does not answer for any login that lists it" % r["label"],
                        "text": "It failed in %s." % ", ".join(commands.get(l, l) for l in have),
                        "why": "It gives no tools, only an error line in %d %s. Fleet keeps a copy, so Add back puts "
                               "it back." % (len(have), "login" if len(have) == 1 else "logins")})
    return out + signins


# ---- writes


def _logins(ctx):
    import fleet_skills as sk
    return {c["name"]: c["dir"] for c in acc.columns(ctx, sk.config_dirs(ctx)) if acc.signed_in(c["dir"])}


def _user_json_path(cfg_dir):
    p = os.path.join(cfg_dir, ".claude.json")
    return os.path.realpath(p)


def _read_user_json(cfg_dir):
    path = _user_json_path(cfg_dir)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise CleanupError(409, "%s/.claude.json cannot be read: %s" % (cfg_dir, e))
    if not isinstance(data, dict):
        raise CleanupError(409, "%s/.claude.json is not a JSON object" % cfg_dir)
    return path, data


def _write_keep_mode(path, text):
    mode = os.stat(path).st_mode & 0o777
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".fleet-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _run_claude(ctx, args, cfg_dir):
    env = dict(os.environ, CLAUDE_CONFIG_DIR=cfg_dir)
    cwd = ctx.home if os.path.isdir(ctx.home) else None  # never a project folder
    return subprocess.run([ctx.claude_bin] + args, capture_output=True, text=True, timeout=CLAUDE_TIMEOUT,
                          stdin=subprocess.DEVNULL, cwd=cwd, env=env)


def remove_entry(ctx, fleet_home, login, server):
    logins = _logins(ctx)
    if login not in logins:
        raise CleanupError(400, "no login %s on this computer" % login)
    d = logins[login]
    _, data = _read_user_json(d)
    servers = data.get("mcpServers") if isinstance(data.get("mcpServers"), dict) else {}
    if server not in servers:
        raise CleanupError(409, "%s is not an entry of %s any more; press Refresh" % (server, login))
    rec = {"id": uuid.uuid4().hex[:12], "login": login, "name": server, "at": int(time.time()), "entry": servers[server]}
    items = _read_removed(fleet_home)
    _write_removed(fleet_home, items + [rec])
    try:
        r = _run_claude(ctx, ["mcp", "remove", server, "-s", "user"], d)
        _, after = _read_user_json(d)
        gone = server not in (after.get("mcpServers") or {})
    except (OSError, subprocess.SubprocessError, CleanupError) as e:
        _write_removed(fleet_home, items)
        raise CleanupError(409, "%s was not removed from %s: %s" % (server, login, e))
    if r.returncode != 0 or not gone:
        _write_removed(fleet_home, items)
        raise CleanupError(409, "%s was not removed from %s: %s" % (
            server, login, (r.stderr or r.stdout or "exit %d" % r.returncode).strip()[-300:]))
    return {"kind": "remove", "login": login, "server": server, "id": rec["id"]}


def add_back(ctx, fleet_home, rid):
    items = _read_removed(fleet_home)
    rec = next((r for r in items if r["id"] == rid), None)
    if rec is None:
        raise CleanupError(409, "Fleet keeps no removed entry %s any more; press Refresh" % rid)
    logins = _logins(ctx)
    if rec.get("login") not in logins:
        raise CleanupError(409, "the login %s is not on this computer any more" % rec.get("login"))
    d = logins[rec["login"]]
    path, data = _read_user_json(d)
    servers = data.get("mcpServers") if isinstance(data.get("mcpServers"), dict) else {}
    if rec["name"] in servers:
        raise CleanupError(409, "%s already has an entry %s; nothing was added" % (rec["login"], rec["name"]))
    data["mcpServers"] = dict(servers, **{rec["name"]: rec.get("entry")})
    _write_keep_mode(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    _, after = _read_user_json(d)
    if rec["name"] not in (after.get("mcpServers") or {}):
        raise CleanupError(409, "%s did not come back in %s" % (rec["name"], rec["login"]))
    _write_removed(fleet_home, [r for r in items if r["id"] != rid])
    return {"kind": "addback", "login": rec["login"], "server": rec["name"]}


def set_hidden(cfg, name, hide, show):
    """Add `hide` and drop `show` (server names) in the profile's `deniedMcpServers`, write, commit and push."""
    if not prof._profile_exists(cfg, name):
        raise CleanupError(404, "no profile named %s" % name)
    args_path, json_path = prof.profile_files(cfg, name)
    pdir, repo = cfg.profile_home(name)
    try:
        prof._assert_can_commit(repo)
    except prof.ProfileError as e:
        raise CleanupError(e.status, str(e))
    with open(args_path) as f:
        args_text = f.read()
    args = prof.parse_args(args_text)
    settings_path = "%s/%s.json" % (prof.tilde(pdir), name)
    if args["settings"] != settings_path and not prof.standard_args(args_text):
        raise CleanupError(409, "%s names no settings file and holds more than Fleet edits; add the line "
                                "--settings %s by hand" % (prof.tilde(args_path), settings_path))
    js = {}
    if os.path.exists(json_path):
        try:
            with open(json_path) as f:
                js = json.load(f)
        except ValueError:
            js = None
        if not isinstance(js, dict):
            raise CleanupError(409, "%s is not a JSON object; fix it by hand" % prof.tilde(json_path))
    old = js.get("deniedMcpServers") if isinstance(js.get("deniedMcpServers"), list) else []
    new = [e for e in old if not (isinstance(e, dict) and e.get("serverName") in show)]
    have = {e.get("serverName") for e in new if isinstance(e, dict)}
    for s in hide:
        if s not in have:
            new.append({"serverName": s})
            have.add(s)
    nxt = dict(js)
    if new:
        nxt["deniedMcpServers"] = new
    else:
        nxt.pop("deniedMcpServers", None)
    if nxt != js or not os.path.exists(json_path):
        prof.write_atomic(json_path, json.dumps(nxt, indent=2, ensure_ascii=False) + "\n")
    if args["settings"] != settings_path:
        prof.write_atomic(args_path, prof.format_args(dict(args, settings=settings_path)))
    parts = []
    if hide:
        parts.append("hides " + ", ".join(hide))
    if show:
        parts.append("shows " + ", ".join(show) + " again")
    message = "profiles: %s %s" % (name, "; ".join(parts))
    paths = [os.path.relpath(args_path, repo), os.path.relpath(json_path, repo)]
    try:
        res = prof.commit_files(repo, paths, message)
    except prof.ProfileError as e:
        raise CleanupError(e.status, str(e))
    return dict(res, kind="profile", profile=name, hide=list(hide), show=list(show))


def save(ctx, cfg, fleet_home, body):
    """Apply the page's staged changes: [{kind: hide|show, profile, server} | {kind: remove, login, server} |
    {kind: addback, id}]. Profile changes go in one commit per profile. -> {"done": [...], "errors": [...]}; each change
    stands alone, so one refused change leaves the others done."""
    changes = body.get("changes")
    if not isinstance(changes, list) or not changes or len(changes) > 200:
        raise CleanupError(400, "changes must be a list of 1 to 200 changes")
    per_profile, rest = {}, []
    for c in changes:
        if not isinstance(c, dict):
            raise CleanupError(400, "each change must be an object")
        k = c.get("kind")
        if k in ("hide", "show"):
            p = _name(c.get("profile"), "profile")
            hs = per_profile.setdefault(p, ([], []))
            hs[0 if k == "hide" else 1].append(_name(c.get("server")))
        elif k == "remove":
            rest.append(("remove", _name(c.get("login"), "login"), _name(c.get("server"))))
        elif k == "addback":
            rest.append(("addback", _name(c.get("id"), "id"), None))
        else:
            raise CleanupError(400, "unknown change kind %r" % k)
    done, errors = [], []
    for p, (hide, show) in per_profile.items():
        try:
            done.append(set_hidden(cfg, p, hide, show))
        except CleanupError as e:
            errors.append("profile %s: %s" % (p, e))
    for kind, a, b in rest:
        try:
            done.append(remove_entry(ctx, fleet_home, a, b) if kind == "remove" else add_back(ctx, fleet_home, a))
        except CleanupError as e:
            errors.append(str(e))
    return {"done": done, "errors": errors}
