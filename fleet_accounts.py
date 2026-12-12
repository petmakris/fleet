"""Accounts side by side: what each Claude config dir (account) of this computer has, so a difference shows at once.

Stdlib only, Python 3.9+, imports only fleet_skills. Read-only: it never writes a file or changes a setting.

One column per config dir, always. Two dirs whose settings.json is one file (a symlink) are still two logins: they
share plugin switches and skill modes, but each has its own `.claude.json`, MCP servers and claude.ai connectors, so
each gets its own column, marked with the dirs it shares its settings with (`shared`). Three groups of rows:

  plugin  every plugin any account has installed: on, off or not installed. From `claude plugin list --json` run with
          CLAUDE_CONFIG_DIR set to the account (documented: the config dir holds the installed plugins and settings).
  mcp     every MCP server any account lists, claude.ai connectors included: connected, needs sign-in, failed,
          denied or absent. From `claude mcp list` per account (documented; it checks each server's health, so it
          takes a few seconds), plus the account's settings.json `deniedMcpServers` and `permissions.deny`
          entries that name a whole server (`mcp__<server>`). Only a server's name and its status are kept: never
          its command, address, arguments, environment or headers.
  skill   every skill fleet_skills finds, with how it loads for each account (every session, name only, typed only,
          off), off when its plugin is off for that account.

A row `differs` when its accounts do not all say the same word.

A config dir whose `.claude.json` holds no `oauthAccount` has nobody signed in (a tool's own folder that happens to be
named like one, such as a quota monitor's): it gets no column, and a note names it. `entries` lists, per login, the
servers that are entries of the login's own `.claude.json` (user scope): only their names and whether the address is on
this computer (`local`), never the address itself. Those are the ones a clean-up may remove from a login.
"""
import json
import os
import re
import subprocess
import threading
from urllib.parse import urlsplit

import fleet_skills as sk

MCP_TIMEOUT = 90
PLUGIN_TIMEOUT = 30
MCP_LINE = re.compile(r"^(?P<name>[^:]+?): .* - (?P<mark>✔|!|✘|✗)\s*(?P<text>.*)$")
MODE_WORD = {"on": "every session", "name": "name only", "typed": "typed only", "off": "off"}


def server_key(name):
    """The id Claude Code gives a server in tool names (`mcp__<key>__tool`): every character outside letters,
    digits, `_` and `-` becomes `_`. A display name ("claude.ai Gmail") and a deny rule (`mcp__claude_ai_Gmail`)
    meet on this key."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", name.strip())


def _env(cfg_dir):
    env = dict(os.environ)
    env["CLAUDE_CONFIG_DIR"] = cfg_dir
    return env


def _run(ctx, args, cfg_dir, timeout):
    cwd = ctx.home if os.path.isdir(ctx.home) else None  # never a project folder, so no project .mcp.json is read
    return subprocess.run([ctx.claude_bin] + args, capture_output=True, text=True, timeout=timeout,
                          stdin=subprocess.DEVNULL, cwd=cwd, env=_env(cfg_dir))


def plugins_of(ctx, cfg_dir):
    """{plugin id: enabled} for one account, or None when `claude plugin list --json` cannot be read."""
    try:
        data = json.loads(_run(ctx, ["plugin", "list", "--json"], cfg_dir, PLUGIN_TIMEOUT).stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if not isinstance(data, list):
        return None
    out = {}
    for p in data:
        if isinstance(p, dict) and isinstance(p.get("id"), str):
            out[p["id"]] = out.get(p["id"], False) or p.get("enabled") is True
    return out


def parse_mcp_list(text):
    """{key: (display name, status)} from `claude mcp list` output. Status: connected, needs sign-in or failed.
    Everything between the name and the status (command, address) is dropped here, never kept."""
    out = {}
    for line in text.splitlines():
        m = MCP_LINE.match(line.strip())
        if not m:
            continue
        mark, words = m.group("mark"), m.group("text").lower()
        if mark == "✔":
            status = "connected"
        elif mark == "!" and "auth" in words:
            status = "needs sign-in"
        elif mark == "!":
            status = "warning"
        else:
            status = "failed"
        name = m.group("name").strip()
        out[server_key(name)] = (name, status)
    return out


def mcp_of(ctx, cfg_dir):
    """`claude mcp list` for one account, parsed; None when it cannot be run."""
    try:
        r = _run(ctx, ["mcp", "list"], cfg_dir, MCP_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    got = parse_mcp_list(r.stdout or "")
    return None if r.returncode != 0 and not got else got


def denied_of(settings_path):
    """{key: display name} of the servers an account's settings.json turns off as a whole."""
    try:
        with open(settings_path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    out = {}
    for e in data.get("deniedMcpServers") or []:
        if isinstance(e, dict) and isinstance(e.get("serverName"), str):
            out[server_key(e["serverName"])] = e["serverName"]
    perms = data.get("permissions") if isinstance(data.get("permissions"), dict) else {}
    for rule in perms.get("deny") or []:
        if isinstance(rule, str) and rule.startswith("mcp__") and "__" not in rule[5:] and "(" not in rule:
            out.setdefault(rule[5:], rule[5:])
    return out


def _row(group, rid, label, cells, sub=""):
    words = {c for c in cells.values()}
    return {"group": group, "id": rid, "label": label, "sub": sub, "cells": cells, "differs": len(words) > 1}


def build(cfgs, plugins, mcps, denied, sources):
    """The pure part: accounts, rows and notes from what was read. plugins/mcps: {account: dict or None}."""
    names = [c["name"] for c in cfgs]
    notes, rows = [], []
    for n in names:
        if plugins.get(n) is None:
            notes.append("%s: its plugins could not be read (claude plugin list --json failed)." % n)
        if mcps.get(n) is None:
            notes.append("%s: its MCP servers could not be read (claude mcp list failed)." % n)
    unknown = "unknown"

    pids = sorted({pid for n in names for pid in (plugins.get(n) or {})})
    for pid in pids:
        cells = {}
        for n in names:
            have = plugins.get(n)
            cells[n] = unknown if have is None else ("on" if have.get(pid) else "off") if pid in have else "not installed"
        name, _, market = pid.partition("@")
        rows.append(_row("plugin", pid, name, cells, market))

    keys = {}
    for n in names:
        for k, (label, _) in (mcps.get(n) or {}).items():
            keys.setdefault(k, label)
        for k, label in (denied.get(n) or {}).items():
            keys.setdefault(k, label)
    for k in sorted(keys, key=lambda x: keys[x].lower()):
        cells = {}
        for n in names:
            if k in (denied.get(n) or {}):
                cells[n] = "denied"
            elif mcps.get(n) is None:
                cells[n] = unknown
            else:
                cells[n] = mcps[n][k][1] if k in mcps[n] else "absent"
        rows.append(_row("mcp", k, keys[k], cells, "claude.ai connector" if keys[k].startswith("claude.ai ") else ""))

    of = {c["name"]: c.get("of") or c["name"] for c in cfgs}  # the name fleet_skills keys a column's skills by
    for src in sources:
        for s in src.get("c", []):
            cells = {}
            for n in names:
                on = (src.get("on") or {}).get(of[n], True)
                mode = (s.get("mode") or {}).get(of[n], "on")
                cells[n] = MODE_WORD.get(mode, mode) if on else "off"
            rows.append(_row("skill", "%s|%s" % (src.get("t", ""), s.get("t", "")), s.get("q") or s.get("t", ""), cells,
                             src.get("t", "")))
    if any(r["group"] == "mcp" for r in rows):
        notes.append("MCP status is what `claude mcp list` saw just now; a server that failed may only be down.")
    accounts = [{"name": c["name"], "shared": list(c.get("shared") or []), "bad": c.get("bad") or ""} for c in cfgs]
    return {"accounts": accounts, "rows": rows, "notes": notes,
            "differ": sum(1 for r in rows if r["differs"])}


def two_user_files(ctx):
    """A note when the default account has two user config files. Claude Code keeps an account's MCP servers in
    `.claude.json`: inside the config dir when CLAUDE_CONFIG_DIR names it, else in the home folder (documented). A
    session started with CLAUDE_CONFIG_DIR=~/.claude and one started without it then see different servers."""
    inner, outer = os.path.join(ctx.home, ".claude", ".claude.json"), os.path.join(ctx.home, ".claude.json")
    if os.path.isfile(inner) and os.path.isfile(outer):
        return ["~/.claude has two user config files: ~/.claude/.claude.json (read when CLAUDE_CONFIG_DIR names "
                "~/.claude, as this view does) and ~/.claude.json (read when CLAUDE_CONFIG_DIR is not set). Their MCP "
                "servers can differ, so a session's servers depend on how it was started."]
    return []


def _user_config(cfg_dir):
    try:
        with open(os.path.join(cfg_dir, ".claude.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def signed_in(cfg_dir):
    """False only when the dir's `.claude.json` can be read and holds no `oauthAccount`: nobody ever signed in there.
    A dir with no such file yet still counts as a login."""
    data = _user_config(cfg_dir)
    return data is None or isinstance(data.get("oauthAccount"), dict)


LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


def entries_of(cfg_dir):
    """{server name: {"local": bool}} for the servers in the login's own `.claude.json`. local: an http(s) address on
    this computer, a server that answers only while its app runs. Nothing else of the entry is kept."""
    data = _user_config(cfg_dir) or {}
    servers = data.get("mcpServers") if isinstance(data.get("mcpServers"), dict) else {}
    out = {}
    for name, conf in servers.items():
        url = conf.get("url") if isinstance(conf, dict) and isinstance(conf.get("url"), str) else ""
        try:
            host = urlsplit(url).hostname or ""
        except ValueError:
            host = ""
        out[name] = {"local": host in LOCAL_HOSTS}
    return out


def columns(ctx, cfgs):
    """One column per config dir: fleet_skills.config_dirs lists dirs that share a settings.json as one entry with
    the others in `shared`; each of those becomes a column of its own, `of` naming the entry its skills are keyed by
    and `shared` the other dirs it shares its settings with."""
    out = []
    for c in cfgs:
        group = [c["name"]] + list(c.get("shared") or [])
        for name in group:
            d = c["dir"] if name == c["name"] else os.path.join(ctx.home, name[2:]) if name.startswith("~/") else name
            out.append(dict(c, name=name, dir=d, of=c["name"], shared=[g for g in group if g != name]))
    return out


def compare(ctx, skills_env=None):
    """This computer's accounts side by side. skills_env: a fleet_skills.scan answer to reuse (one is made when
    absent). The per-account commands run at once, one thread each, so the wait is the slowest account's."""
    every = columns(ctx, sk.config_dirs(ctx))
    cfgs = [c for c in every if signed_in(c["dir"])]
    left_out = [c["name"] for c in every if c not in cfgs]
    env = skills_env if skills_env is not None else sk.scan(ctx)
    plugins, mcps, denied = {}, {}, {}
    lock = threading.Lock()

    def read(cfg):
        p, m = plugins_of(ctx, cfg["dir"]), mcp_of(ctx, cfg["dir"])
        with lock:
            plugins[cfg["name"]], mcps[cfg["name"]] = p, m

    threads = [threading.Thread(target=read, args=(c,), daemon=True) for c in cfgs]
    for t in threads:
        t.start()
    for t in threads:
        t.join(MCP_TIMEOUT + PLUGIN_TIMEOUT + 5)
    for c in cfgs:
        denied[c["name"]] = denied_of(c["settings"])
    out = build(cfgs, plugins, mcps, denied, env.get("sources") or [])
    out["notes"] += two_user_files(ctx)
    for n in left_out:
        out["notes"].append("%s is left out: nobody is signed in there, so it is not a login." % n)
    out["notLogins"] = left_out
    out["entries"] = {c["name"]: entries_of(c["dir"]) for c in cfgs}
    out["dirs"] = {c["name"]: c["dir"] for c in cfgs}
    out["home"] = ctx.home
    return out
