"""Where to start: one joined answer of what a new session gets for every start command and launch profile.

Stdlib only, Python 3.9+, no fleet imports. Read-only and pure: `build` joins what three readers already gave,

- the start commands in `$FLEET_HOME/profiles.json` (which login folder each uses, what it adds),
- fleet_profiles.read_config (the folders with their profile, what each profile adds and turns off),
- fleet_accounts.compare (what each login has installed and signed in),

so the page shows the result and never works out the rules itself. The rule: a session's tools are what the login
has, plus the plugin folders its start command adds, plus what the folder's profile adds, minus what the profile
turns off. A folder with no profile gets the launcher's default plugin folders and nothing is turned off.

The start commands live only in the machine's profiles.json, never in this repository:

    {"commands": [{"name": "@work", "dir": "~/.claude-work", "about": "The work login.", "adds": ["~/projects/kit"]}],
     "jobs": ["@work"], "job_profile": "job"}

`dir` is the login's config folder, `about` one plain sentence, `adds` the plugin folders the command adds in every
folder. `jobs` names the commands whose logins background jobs run on and `job_profile` the profile such a job
gets; a job takes nothing from a start command's `adds`. Two more optional keys:

    {"prefer": {"office": "@work"}, "hints": {"browser-a": "a browser with nothing signed in"}}

`prefer` names the start command to recommend for a profile's folders (work belongs on the work login), and
`hints` gives one plain line for a plugin, server or connector by its name, shown beside it.

A folder without a profile gets a suggestion (`suggest`) when the listed folders below it that have a profile all use one,
when the folders beside it whose name starts with the same word do, or when its name holds a profile's name.

One tool, one row: a plugin, a local MCP server and a claude.ai connector of the same name are forms of one tool
(`notes`, `claude.ai Notes`), and so is a longer name whose first word is that name (`notes-next`). Local servers
that share a first word and differ in the rest (`browser-a`, `browser-b`) are one tool whose forms count on their
own (`each`). Each form of a tool gets one word per start command and profile:

  on           the session has it
  off-profile  the profile turns it off
  not-added    only a profile or a start command adds it, and this one does not
  login-off    the login has it installed and switched off, or denies it in its own settings
  no-login     the login does not have it
  sign-in      the login has it and is not signed in
  down         it did not answer when the logins were read
  unknown      the login could not be read

A plugin folder in which the skills scan found no skill is not a tool: a profile that names it says so (`emptyDirs`).
"""
import os
import re

NONE = ""  # the key of "no profile" in the results
SHORT = {"dir": "plugin folder", "plugin": "the plugin", "server": "the local server", "connector": "through claude.ai"}


def _strings(v):
    return [x for x in v if isinstance(x, str) and x] if isinstance(v, list) else []


def commands_of(conf):
    """The start commands of profiles.json, each with name, dir, about and adds; a broken entry is left out."""
    out = []
    for c in conf.get("commands") if isinstance(conf.get("commands"), list) else []:
        if isinstance(c, dict) and isinstance(c.get("name"), str) and isinstance(c.get("dir"), str) \
                and c["name"] and c["dir"] and not any(o["name"] == c["name"] for o in out):
            out.append({"name": c["name"], "dir": c["dir"].rstrip("/") or "/",
                        "about": c["about"] if isinstance(c.get("about"), str) else "", "adds": _strings(c.get("adds"))})
    return out


def _words(name):
    return [w for w in re.split(r"[^a-z0-9]+", name.lower()) if w]


def _tilde(path, home):
    home = (home or "").rstrip("/")
    return "~" + path[len(home):] if home and (path == home or path.startswith(home + "/")) else path


def forms_of(profile_data, accounts, sources, commands, default_dirs):
    """Every form any login, profile or start command knows: plugin folders, plugins, MCP servers, connectors."""
    home = profile_data.get("home") or ""
    skills_by_path, skills_by_pid = {}, {}
    for src in sources or []:
        n = sum(1 for x in src.get("c") or [] if isinstance(x, dict) and x.get("k", "skill") == "skill")
        if src.get("path"):
            skills_by_path[src["path"]] = n
        if src.get("pid"):
            skills_by_pid[src["pid"]] = n
    forms = []
    labels = {t["id"]: t["label"] for t in profile_data.get("tools") or [] if t.get("kind") == "pluginDir"}
    dirs = list(default_dirs) + [d for p in profile_data.get("profiles") or [] for d in p.get("pluginDirs") or []] \
        + [d for c in commands for d in c["adds"]]
    for d in dirs:
        if not any(f["id"] == "dir:" + d for f in forms):
            n = skills_by_path.get(_tilde(d, home), skills_by_path.get(d, 0))
            forms.append({"id": "dir:" + d, "kind": "dir", "key": d, "name": labels.get(d) or os.path.basename(d.rstrip("/")),
                          "skills": n, "empty": bool(skills_by_path) and not n})
    for r in accounts.get("rows") or []:
        if r.get("group") == "plugin" and r.get("sub") != "builtin":
            forms.append({"id": "plugin:" + r["id"], "kind": "plugin", "key": r["id"], "name": r.get("label") or r["id"],
                          "cells": r.get("cells") or {}, "skills": skills_by_pid.get(r["id"], 0)})
        elif r.get("group") == "mcp":
            label = r.get("label") or r["id"]
            if label.startswith("claude_ai_"):  # a connector known only from a deny rule, by its key
                label = "claude.ai " + label[len("claude_ai_"):].replace("_", " ").strip()
            conn = label.startswith("claude.ai ")
            forms.append({"id": "mcp:" + r["id"], "kind": "connector" if conn else "server", "key": r["id"],
                          "name": label[len("claude.ai "):] if conn else label,
                          "cells": r.get("cells") or {}, "skills": 0})
    for p in profile_data.get("profiles") or []:
        for name in p.get("mcpServers") or []:
            key = re.sub(r"[^A-Za-z0-9_-]", "_", name.strip())
            if not any(f["id"] == "mcp:" + key for f in forms):
                forms.append({"id": "mcp:" + key, "kind": "server", "key": key, "name": name, "cells": {}, "skills": 0})
    return forms


def group(forms):
    """Tools: forms of one name joined, as the module text says. Plugin folders always stand alone."""
    exact = {}
    for f in forms:
        if f["kind"] != "dir":
            exact.setdefault("".join(_words(f["name"])), []).append(f)
    single = {k for k, fs in exact.items() if any(len(_words(f["name"])) == 1 for f in fs)}
    heads = {}
    for f in forms:
        w = _words(f["name"])
        if f["kind"] == "server" and len(w) > 1:
            heads.setdefault(w[0], []).append(f)
    tools, by_key = [], {}
    for f in forms:
        w = _words(f["name"])
        if f["kind"] == "dir" or not w:
            key = f["id"]
        elif len(w) > 1 and w[0] in single:
            key = w[0]
        elif f["kind"] == "server" and len(w) > 1 and len(heads[w[0]]) > 1:
            key = w[0]
        else:
            key = "".join(w)
        if key not in by_key:
            by_key[key] = {"id": key, "label": f["name"], "forms": [], "each": False}
            tools.append(by_key[key])
        by_key[key]["forms"].append(f)
    for t in tools:
        fs = t["forms"]
        if len(fs) > 1:
            plain = [f for f in fs if len(_words(f["name"])) == 1]
            named = next((f for f in plain if f["kind"] == "connector"), None) or (plain[0] if plain else None)
            variants = [f for f in fs if f["kind"] == "server" and len(_words(f["name"])) > 1]
            t["each"] = len(variants) > 1
            t["label"] = named["name"] if named else (_words(fs[0]["name"])[0] if t["each"] else fs[0]["name"])
            if t["label"] == t["label"].lower():
                t["label"] = t["label"][:1].upper() + t["label"][1:]
        for f in fs:
            w = _words(f["name"])
            rest = f["name"][len(w[0]):].strip(" -_") if len(fs) > 1 and len(w) > 1 else ""
            f["via"] = {"dir": "a plugin folder", "plugin": "the %s plugin" % f["name"],
                        "connector": "claude.ai" + (" (%s)" % f["name"] if rest else ""),
                        "server": "the local server %s" % f["name"]}[f["kind"]]
            f["variant"] = rest if t["each"] and f["kind"] == "server" else ""
    return tools


def suggestions(folders, profile_names):
    """{path: {"profile", "why"}} for folders without a profile, as the module text says. Folders inside a hidden
    folder get none: they follow the folder above once that one moves."""
    out = {}
    with_profile = [f for f in folders if f["source"].get("profile") in profile_names]
    for f in folders:
        if f["source"]["kind"] != "none" or "/." in f["path"]:
            continue
        base = os.path.basename(f["path"])
        words = _words(base)
        below = [g["source"]["profile"] for g in with_profile if g["path"].startswith(f["path"] + "/")]
        beside = [g for g in with_profile if os.path.dirname(g["path"]) == os.path.dirname(f["path"])
                  and words and _words(os.path.basename(g["path"]))[:1] == words[:1]]
        pick = None
        # Only when they all agree: a folder above folders of two profiles (the home folder) belongs to neither.
        for votes, why in ((below, "every folder below it with a profile uses it"),
                           ([g["source"]["profile"] for g in beside],
                            "%s beside it uses it" % (beside[0]["display"] if beside else ""))):
            if votes and len(set(votes)) == 1:
                pick = {"profile": votes[0], "why": why}
                break
        if not pick:
            named = [n for n in profile_names if n in words]
            if len(named) == 1:
                pick = {"profile": named[0], "why": "its name holds the profile's name"}
        if pick:
            out[f["path"]] = pick
    return out


def _server_keys(names):
    return {re.sub(r"[^A-Za-z0-9_-]", "_", n.strip()) for n in names}


def word(form, login, profile, adds, default_dirs):
    """The one word for a form: login is the config folder's name in the accounts answer, profile a profile dict or
    None for a folder with no profile, adds the plugin folders the start command adds."""
    kind, key = form["kind"], form["key"]
    if kind == "dir":
        dirs = profile.get("pluginDirs") or [] if profile else default_dirs
        return "on" if key in dirs or key in adds else "not-added"
    cell = (form.get("cells") or {}).get(login, "absent" if kind != "plugin" else "not installed")
    if kind == "plugin":
        if cell == "unknown":
            return "unknown"
        if cell == "not installed":
            return "no-login"
        if profile and key in (profile.get("disabledPlugins") or []):
            return "off-profile"
        if profile and key in (profile.get("enabledPlugins") or []):
            return "on"
        return "on" if cell == "on" else "login-off"
    if profile and key in _server_keys(profile.get("mcpServers") or []):
        return "on"
    if not form.get("cells"):
        return "not-added"  # a server only a profile's --mcp-config brings
    if cell == "absent":
        return "no-login"
    if cell == "denied":
        return "login-off"
    if cell == "unknown":
        return "unknown"
    if profile:
        denied = {d[5:] for d in profile.get("denied") or [] if d.startswith("mcp__")}
        if key in denied or key in _server_keys(profile.get("deniedServers") or []) \
                or (kind == "connector" and profile.get("claudeAiOff")):
            return "off-profile"
    if cell == "needs sign-in":
        return "sign-in"
    if cell in ("failed", "warning"):
        return "down"
    return "on" if cell == "connected" else "unknown"


def build(conf, profile_data, accounts, sources=None):
    """The joined answer the page shows. conf: profiles.json as a dict; profile_data: fleet_profiles.read_config;
    accounts: fleet_accounts.compare; sources: fleet_skills.scan's sources, for the skill counts."""
    home = profile_data.get("home") or ""
    commands = commands_of(conf)
    default_dirs = _strings(conf.get("default_dirs"))
    profiles = profile_data.get("profiles") or []
    job_profile = conf.get("job_profile") if isinstance(conf.get("job_profile"), str) else ""
    if not any(p["name"] == job_profile for p in profiles):
        job_profile = ""
    jobs = [n for n in _strings(conf.get("jobs")) if any(c["name"] == n for c in commands)] if job_profile else []
    prefer = conf.get("prefer") if isinstance(conf.get("prefer"), dict) else {}
    hints = conf.get("hints") if isinstance(conf.get("hints"), dict) else {}
    suggest = suggestions(profile_data.get("folders") or [], [p["name"] for p in profiles if p["name"] != job_profile])
    logins = [a["name"] for a in accounts.get("accounts") or []]
    forms = forms_of(profile_data, accounts, sources, commands, default_dirs)
    empty = {f["key"]: f["name"] for f in forms if f.get("empty")}  # plugin folders where no skill was found
    tools = group([f for f in forms if not f.get("empty")])

    results, reachable = {}, set()
    for c in commands:
        login = _tilde(c["dir"], home)
        per = results.setdefault(c["name"], {})
        for p in [None] + profiles:
            name = p["name"] if p else NONE
            is_job = bool(p) and name == job_profile
            if is_job and c["name"] not in jobs:
                continue
            adds = [] if is_job else c["adds"]
            cell = per.setdefault(name, {})
            for t in tools:
                words = {f["id"]: word(f, login, p, adds, default_dirs) for f in t["forms"]}
                on = [fid for fid, w in words.items() if w == "on"]
                cell[t["id"]] = {"on": bool(on), "forms": words}
                if on:
                    reachable.add(t["id"])
                    reachable.update(on)

    def names(form_ids):
        """The tools these forms belong to; a tool only partly named says which of its forms."""
        out = []
        for t in tools:
            hit = [f for f in t["forms"] if f["id"] in form_ids]
            if not hit:
                continue
            part = ""
            if len(hit) < len(t["forms"]):
                part = " (%s)" % ", ".join(f["variant"] or SHORT[f["kind"]] for f in hit)
            if t["label"] + part not in out:
                out.append(t["label"] + part)
        return out

    folders = profile_data.get("folders") or []
    shown_profiles = []
    for p in profiles:
        adds = {"dir:" + d for d in p.get("pluginDirs") or [] if d not in default_dirs} \
            | {"mcp:" + k for k in _server_keys(p.get("mcpServers") or [])} \
            | {"plugin:" + k for k in p.get("enabledPlugins") or []}
        off = {"plugin:" + k for k in p.get("disabledPlugins") or []} \
            | {"mcp:" + d[5:] for d in p.get("denied") or [] if d.startswith("mcp__")} \
            | {"mcp:" + k for k in _server_keys(p.get("deniedServers") or [])}
        pref = prefer.get(p["name"])
        shown_profiles.append({"name": p["name"], "repo": p.get("repo", ""), "job": p["name"] == job_profile,
                               "prefer": pref if any(c["name"] == pref for c in commands) else "",
                               "adds": names(adds), "turnsOff": names(off),
                               "emptyDirs": [empty[d] for d in p.get("pluginDirs") or [] if d in empty],
                               "claudeAiOff": bool(p.get("claudeAiOff")),
                               "folders": sum(1 for f in folders if f["source"].get("profile") == p["name"])})
    return {
        "configured": bool(profile_data.get("configured")), "home": home,
        "hasCommands": bool(commands),
        "commands": [{"name": c["name"], "dir": _tilde(c["dir"], home), "about": c["about"], "job": c["name"] in jobs,
                      "adds": names({"dir:" + d for d in c["adds"]}), "known": _tilde(c["dir"], home) in logins}
                     for c in commands],
        "noCommand": [n for n in logins if not any(_tilde(c["dir"], home) == n for c in commands)],
        "jobProfile": job_profile,
        "profiles": shown_profiles,
        "folders": [{"path": f["path"], "display": f["display"], "sessions": f["sessions"], "kind": f["source"]["kind"],
                     "profile": f["source"].get("profile") or NONE, "from": f["source"].get("from"),
                     "suggest": suggest.get(f["path"])} for f in folders],
        "tools": [{"id": t["id"], "label": t["label"], "each": t["each"], "reachable": t["id"] in reachable,
                   "forms": [{"id": f["id"], "kind": f["kind"], "name": f["name"], "via": f["via"], "variant": f["variant"],
                              "skills": f["skills"], "reachable": f["id"] in reachable,
                              "hint": hints[f["name"]] if isinstance(hints.get(f["name"]), str) else ""}
                             for f in t["forms"]]}
                  for t in tools],
        "results": results,
        "notes": list(accounts.get("notes") or []),
        "toolsError": profile_data.get("toolsError"),
    }
