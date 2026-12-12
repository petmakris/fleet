#!/usr/bin/env python3
"""fleet: the Claude Code sessions of this computer, clusters of them with a manager, and stepping into one.

- `fleet sessions`: the live list, what `claude agents --json` returns (run once per account folder in use).
- `fleet cluster ...`: start, add to, list, show, brief and end a cluster (fleet_cluster.py, fleet_watch.py).
- `fleet open TARGET`: a Ghostty tab running `claude attach <exact id>` (fleet_tab.py).
- `fleet stop TARGET`, `fleet tail TARGET`, and `fleet ui`, the local page (fleet_page.py).
- `fleet profile ls|show|set`: which launch profile each folder's new sessions get (fleet_profiles.py).
- `fleet doctor` and `fleet install`: is this computer ready, and make it so (fleet_doctor.py).

It knows no other computer. The design is docs/fleet.md. Stdlib only, Python 3.9+. State: $FLEET_HOME
(default ~/.claude/fleet), made 0700.
Run `fleet --help`.
"""
import argparse
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import uuid

# ---------------------------------------------------------------- paths


def fleet_home():
    return os.environ.get("FLEET_HOME") or os.path.join(os.path.expanduser("~"), ".claude", "fleet")


class FleetError(Exception):
    """A refusal with one line for stderr. `code` 1 is refused, 2 is bad arguments."""

    def __init__(self, msg, code=1):
        Exception.__init__(self, msg)
        self.code = code


def private_file(path):
    """When `path` exists and is readable by others, make it 0600."""
    try:
        if os.stat(path).st_mode & 0o077:
            os.chmod(path, 0o600)
    except OSError:
        pass


def private_home():
    """$FLEET_HOME, created 0700 (a looser existing one is tightened, and so are its files): it holds the page's
    token and the clusters' records."""
    home = fleet_home()
    os.makedirs(home, mode=0o700, exist_ok=True)
    try:
        if os.stat(home).st_mode & 0o077:
            os.chmod(home, 0o700)
    except OSError:
        pass
    for name in ("ui.json", "hooks.log"):
        private_file(os.path.join(home, name))
    return home


def env_float(name, default):
    try:
        return float(os.environ.get(name) or default)
    except ValueError:
        return default


def log_line(text):
    """One line appended to $FLEET_HOME/hooks.log (created 0600). Never raises."""
    try:
        path = os.path.join(private_home(), "hooks.log")
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
        private_file(path)
    except OSError:
        pass


# ---------------------------------------------------------------- claude
#
# Only documented commands: `agents --json`, `stop`, `rm`, `attach`, `--bg`, `--name`, `--settings`,
# `--permission-mode`. Nothing under the account folders' jobs, daemon or sessions is read.

def claude_bin():
    """FLEET_CLAUDE_BIN, else `claude` on PATH, else ~/.local/bin/claude: a service runs without a login shell, and
    its PATH often lacks the folder the installer puts `claude` in."""
    if os.environ.get("FLEET_CLAUDE_BIN"):
        return os.environ["FLEET_CLAUDE_BIN"]
    if shutil.which("claude"):
        return "claude"
    local = os.path.join(os.path.expanduser("~"), ".local", "bin", "claude")
    return local if os.access(local, os.X_OK) else "claude"


def agents_list(env=None):
    """`claude agents --json` as a list of dicts, or None when it cannot be run or does not answer a list. `env` is
    the environment to run it in (an account's CLAUDE_CONFIG_DIR)."""
    try:
        r = subprocess.run([claude_bin(), "agents", "--json"], capture_output=True, text=True, timeout=20, env=env)
        data = json.loads(r.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if r.returncode != 0 or not isinstance(data, list):
        return None
    return [a for a in data if isinstance(a, dict)]


def find_started(name, since_ms, wait=None, env=None):
    """The background session `name` that started after `since_ms`, found in `claude agents --json` (it can take
    a moment to be listed). A bounded wait for this one start (FLEET_FIND_WAIT, 10 s), never a poller. -> its
    entry, or None."""
    end = time.time() + (env_float("FLEET_FIND_WAIT", 10.0) if wait is None else wait)
    while True:
        hits = [a for a in agents_list(env) or []
                if a.get("name") == name and a.get("kind") in ("bg", "background") and (a.get("startedAt") or 0) >= since_ms]
        if hits:
            return max(hits, key=lambda a: a.get("startedAt") or 0)
        if time.time() >= end:
            return None
        time.sleep(0.3)


def start_background(args, cwd, name, prompt=None, env=None):
    """`claude <args> [prompt]` in cwd (with `env`, an account's environment), started as the background session
    `name`; -> its `claude agents --json` entry."""
    cmd = [claude_bin()] + args
    if prompt:
        cmd.append(prompt)
    since = int(time.time() * 1000) - 2000
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120, env=env)
    except (OSError, subprocess.SubprocessError) as e:
        raise FleetError("fleet: could not run %s: %s" % (cmd[0], e))
    text = ((r.stdout or "") + (r.stderr or "")).strip()
    if r.returncode != 0:
        if "trust" in text.lower():
            raise FleetError("fleet: Claude Code does not trust %s, and --bg refuses an untrusted folder.\n"
                             "Fix: run `claude` once in that folder and accept the trust prompt, then try again.\n%s"
                             % (cwd, text))
        raise FleetError("fleet: claude --bg failed (exit %d): %s" % (r.returncode, text))
    entry = find_started(name, since, env=env)
    if not entry:
        raise FleetError("fleet: claude --bg started %r but `claude agents --json` does not list it (output: %s)."
                         % (name, text[:200] or "none"))
    return entry


# ---------------------------------------------------------------- the inbox socket (`fleet cluster brief`)

def attr(s):
    return str(s).replace('"', "'").replace("<", "(").replace(">", ")").replace("\n", " ")


ERROR_TYPES = ("error", "refused", "rejected", "denied", "held", "not_sent")


def reply_problem(raw):
    """Why a socket reply says the message was not taken, or None. The docs name no reply format, so only an
    explicit refusal is read as one: a JSON line with an `error` field, `ok` false or an error-like `type`."""
    for line in raw.decode("utf-8", "replace").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, dict):
            continue
        if r.get("error"):
            return str(r["error"] if not isinstance(r["error"], dict) else r["error"].get("message") or r["error"])[:200]
        if r.get("ok") is False or str(r.get("type") or r.get("status") or "").lower() in ERROR_TYPES:
            return str(r.get("message") or r.get("reason") or r.get("type") or r.get("status"))[:200]
    return None


def post(path, text, from_addr, from_name):
    """One line into a session's inbox socket -> (written, why not). The socket accepts it without an auth line
    on macOS and Linux (documented), so none is sent. Written is not read: a busy session reads it at its next
    tool round."""
    if not path:
        return False, "no inbox socket recorded for the session"
    # < > & in the text are escaped so a sender cannot close the wrapper and forge a header of its own
    body = '<cross-session-message from="%s" from-name="%s">\n%s\n</cross-session-message>' % (
        attr(from_addr), attr(from_name), text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    msg = {"msgV": 1, "msg_id": str(uuid.uuid4()), "type": "user",
           "message": {"role": "user", "content": body}, "priority": "next", "from": from_addr}
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    raw = b""
    try:
        s.connect(path)
        s.sendall((json.dumps(msg) + "\n").encode())
        try:
            s.shutdown(socket.SHUT_WR)
            s.settimeout(0.5)
            raw = s.recv(4096)
        except (OSError, socket.timeout):
            pass
    except OSError as e:
        return False, "the inbox socket refused the connection (%s)" % e
    finally:
        s.close()
    why = reply_problem(raw)
    return (False, why) if why else (True, "")


# ---------------------------------------------------------------- tmux (where an interactive session runs)

TMUX_PLACES = ("/opt/homebrew/bin/tmux", "/usr/local/bin/tmux", "/usr/bin/tmux")


def tmux_bin():
    """FLEET_TMUX, else tmux on PATH, else where Homebrew and the system put it."""
    if os.environ.get("FLEET_TMUX"):
        return os.environ["FLEET_TMUX"]
    return shutil.which("tmux") or next((p for p in TMUX_PLACES if os.access(p, os.X_OK)), "tmux")


def tmux_socket():
    return os.environ.get("FLEET_TMUX_SOCKET") or "claude"


def parse_panes(text):
    """`tmux list-panes -a -F '#{pane_pid} #{session_name}'` -> {pane pid: session name}."""
    out = {}
    for line in (text or "").splitlines():
        parts = line.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].isdigit():
            out[int(parts[0])] = parts[1]
    return out


def parse_parents(text):
    """`ps -A -o pid=,ppid=` -> {pid: parent pid}."""
    out = {}
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            out[int(parts[0])] = int(parts[1])
    return out


def pane_of(pid, panes, parents):
    """The tmux session a process runs in: its pid or the nearest parent that is a pane's pid, else None."""
    seen = set()
    p = pid
    while isinstance(p, int) and p > 1 and p not in seen and len(seen) < 64:
        if p in panes:
            return panes[p]
        seen.add(p)
        p = parents.get(p)
    return None


def tmux_panes():
    """({pane pid: tmux session} of the claude tmux server, whether that server answered)."""
    try:
        r = subprocess.run([tmux_bin(), "-L", tmux_socket(), "list-panes", "-a", "-F", "#{pane_pid} #{session_name}"],
                           capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return {}, False
    return (parse_panes(r.stdout), True) if r.returncode == 0 else ({}, False)


def process_parents():
    try:
        r = subprocess.run([os.environ.get("FLEET_PS") or "ps", "-A", "-o", "pid=,ppid="], capture_output=True,
                           text=True, timeout=5, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return {}
    return parse_parents(r.stdout)


# ---------------------------------------------------------------- sessions

KIND_WORDS = {"background": "bg", "bg": "bg", "interactive": "cli"}


def sessions_rows():
    """The live sessions of this computer: `claude agents --json` once per account folder that a cluster names
    (and the default one), merged by sessionId. -> [{id, sessionId, name, kind, state, where, cwd, cluster,
    member}], newest first. Raises FleetError when no list answered."""
    import fleet_cluster as fc
    recs = fc.all_records()
    agents, answered = fc.live(fc.accounts_in(recs))
    if not any(answered.values()):
        raise FleetError("fleet: cannot read the session list (`claude agents --json` did not answer).")
    members = {m.get("sessionId"): (r["name"], m["short"]) for r in recs for m in r["members"] if m.get("sessionId")}
    interactive = [e for e in agents.values() if e.get("pid") and e.get("kind") not in ("background", "bg")]
    panes, parents = ({}, {})
    if interactive:
        panes, _ = tmux_panes()
        parents = process_parents() if panes else {}
    rows = []
    for e in agents.values():
        kind = KIND_WORDS.get(str(e.get("kind") or ""), str(e.get("kind") or ""))
        where = "bg" if kind == "bg" else ("tmux" if panes and e.get("pid") and pane_of(int(e["pid"]), panes, parents)
                                           else "terminal")
        cluster, member = members.get(e.get("sessionId"), (None, None))
        rows.append({"id": e.get("id") or str(e.get("sessionId") or "")[:8], "sessionId": e.get("sessionId"),
                     "name": e.get("name") or "", "kind": kind, "state": e.get("state") or e.get("status") or "",
                     "where": where, "cwd": e.get("cwd") or "", "cluster": cluster, "member": member,
                     "pid": e.get("pid"), "startedAt": e.get("startedAt")})
    rows.sort(key=lambda r: r.get("startedAt") or 0, reverse=True)
    return rows


def stop_target(target):
    """`claude stop <id>` for a background session (TARGET is `<cluster>/<short>` or an 8-hex id). An interactive
    session is the person's own window: refused. -> {stopped, id, label}."""
    import fleet_cluster as fc
    import fleet_tab
    s = fleet_tab.resolve(target)
    if s["kind"] not in ("background", "bg"):
        raise FleetError("fleet: %s is an interactive session; it is never stopped from here." % s["label"])
    try:
        r = subprocess.run([claude_bin(), "stop", s["id"]], capture_output=True, text=True, timeout=60,
                           env=fc.account_env(s["account"]))
    except (OSError, subprocess.SubprocessError) as e:
        raise FleetError("fleet: claude stop %s failed: %s" % (s["id"], e))
    if r.returncode != 0:
        raise FleetError("fleet: claude stop %s failed: %s" % (s["id"], (r.stderr or r.stdout).strip()[:200]))
    return {"stopped": True, "id": s["id"], "label": s["label"]}


# ---------------------------------------------------------------- output

def stdout_gone():
    """Stdout's reader went away (`fleet sessions --json | head`): point stdout at /dev/null, so neither the rest
    of the output nor the flush at exit raises again."""
    try:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except (OSError, ValueError, io.UnsupportedOperation):
        pass


def emit(text):
    """print(text), quietly ending when the reader of stdout has gone (`| head`)."""
    try:
        print(text)
        sys.stdout.flush()
    except BrokenPipeError:
        stdout_gone()


def sessions_text(rows):
    if not rows:
        return "no sessions"
    return "\n".join("%-8s %-4s %-8s %-8s %-36s %s" % (
        r["id"], r["kind"], r["state"] or "-", r["where"],
        ("%s/%s" % (r["cluster"], r["member"]) if r["cluster"] else r["name"])[:36], r["cwd"]) for r in rows)


def show_text(c):
    lines = ["%s (%s)%s" % (c["name"], c.get("permission_mode") or "default",
                            "" if c.get("list_answered", True) else "  the session list did not answer")]
    for m in c["members"]:
        report = "owes" if m["owes"] else time.strftime("%H:%M", time.localtime(m["reported_at"])) \
            if m["reported_at"] else "-"
        quiet = " quiet %d min" % m["quiet_min"] if m.get("quiet_min") else ""
        lines.append("  %s%-10s %-8s %-8s %-10s %-7s %s%s" % (
            "*" if m["role"] == "manager" else " ", m["short"], m["id"] or "-", m["state"], m["ticket"] or "-",
            report, m["doing"] or "", quiet))
    for o in c["overlaps"]:
        lines.append("  overlap: " + o["what"])
    if c.get("answer"):
        lines.append("  manager answered at %s" % time.strftime("%H:%M", time.localtime(c["answer"]["at"])))
    return "\n".join(lines)


def read_spec(path):
    try:
        text = sys.stdin.read() if path == "-" else open(os.path.expanduser(path)).read()
        return json.loads(text)
    except OSError as e:
        raise FleetError("fleet: cannot read %s: %s" % (path, e.strerror or e), 2)
    except ValueError as e:
        raise FleetError("fleet: the spec is not JSON: %s" % e, 2)


# ---------------------------------------------------------------- cli

PUBLIC = "{sessions,cluster,open,stop,tail,ui,profile,doctor,install}"  # every verb; `fleet --help` lists them all


def cluster_cmd(a):
    import fleet_cluster as fc
    import fleet_watch as fw
    if a.what == "start":
        rec = fc.start(read_spec(a.spec))
        agents, answered = fc.live(fc.accounts_in([rec]))
        for m in rec["members"]:
            emit("%s %s %s" % (m["short"], m["id"], fc.state_of(agents.get(m["sessionId"]), any(answered.values()))))
    elif a.what == "add":
        m = fc.add(a.cluster, a.short, a.folder, a.account, a.task, a.ticket)
        emit("%s %s started" % (m["short"], m["id"]))
    elif a.what == "list":
        rows = fc.listing()
        if a.json:
            emit(json.dumps(rows, indent=2))
        else:
            emit("\n".join("%-24s %d  %s" % (r["name"], r["members"], ", ".join("%d %s" % (n, s) for s, n in
                                                                                 sorted(r["states"].items())))
                           for r in rows) or "no clusters")
    elif a.what == "show":
        c = fw.show(a.cluster)
        if c is None:
            raise FleetError("fleet: no cluster named %s." % a.cluster)
        emit(json.dumps(c, indent=2) if a.json else show_text(c))
    elif a.what == "brief":
        res = fc.brief(a.cluster, " ".join(a.text))
        if not res["sent"]:
            raise FleetError("fleet: not sent: %s" % res["why"])
        emit("sent to manager (%s)" % res["state"])
    elif a.what == "end":
        for r in fc.end(a.cluster, a.rm):
            emit("%s %s %s%s" % (r["short"], r["id"] or "-", "stopped" if r["stopped"] else "not running",
                                 ", removed" if r["removed"] else ""))
    return 0


def tail_cmd(a):
    import fleet_cluster as fc
    import fleet_tab
    import fleet_watch as fw
    try:
        s = fleet_tab.resolve(a.target)
        sid, account = s["sessionId"], s["account"]
    except FleetError as e:  # a member that is not running still has its transcript
        m = fleet_tab.TARGET_RE.match(a.target or "")
        rec = fc.load(m.group(1)) if m else None
        member = fc.member_by_short(rec, m.group(2)) if rec else None
        if not member:
            raise e
        sid, account = member.get("sessionId"), member.get("account")
    path = fw.find_transcript(sid, account)
    if not path:
        raise FleetError("fleet: no transcript for %s." % a.target)
    turns = fw.turns(path, max(1, a.turns))
    if a.json:
        emit(json.dumps({"sessionId": sid, "transcript": path, "turns": turns}, indent=2))
    else:
        emit("\n\n".join("%s %s\n%s" % ("you" if t["role"] == "user" else "claude",
                                        time.strftime("%H:%M", time.localtime(t["at"])) if t["at"] else "",
                                        t["text"]) for t in turns) or "no turns")
    return 0


def parser():
    p = argparse.ArgumentParser(prog="fleet", description="The Claude Code sessions of this computer: the live "
                                "list, clusters with a manager, and stepping into a session in a Ghostty tab.",
                                epilog="TARGET is <cluster>/<short> or an exact 8-hex id. Exit codes: 0 done, 1 refused "
                                       "(one line on stderr), 2 bad arguments.")
    sub = p.add_subparsers(dest="cmd", required=True, metavar=PUBLIC)
    s = sub.add_parser("sessions", help="the live sessions of this computer")
    s.add_argument("--json", action="store_true")
    c = sub.add_parser("cluster", help="start, add to, list, show, brief or end a cluster")
    cs = c.add_subparsers(dest="what", required=True, metavar="{start,add,list,show,brief,end}")
    x = cs.add_parser("start", help="start every member of a spec file (or - for stdin), manager first")
    x.add_argument("spec")
    x = cs.add_parser("add", help="start one more member")
    x.add_argument("cluster")
    x.add_argument("short")
    x.add_argument("--folder", required=True)
    x.add_argument("--account")
    x.add_argument("--task", required=True)
    x.add_argument("--ticket")
    x = cs.add_parser("list", help="cluster names with counts by state")
    x.add_argument("--json", action="store_true")
    x = cs.add_parser("show", help="members, overlaps and who owes a report")
    x.add_argument("cluster")
    x.add_argument("--json", action="store_true")
    x = cs.add_parser("brief", help="one line to the manager's inbox")
    x.add_argument("cluster")
    x.add_argument("text", nargs="+")
    x = cs.add_parser("end", help="stop every member; --rm also removes them and files the record under ended/")
    x.add_argument("cluster")
    x.add_argument("--rm", action="store_true")
    o = sub.add_parser("open", help="step into a session in a Ghostty tab (claude attach <exact id>)")
    o.add_argument("target")
    o.add_argument("--print", action="store_true", help="print the command line, open nothing")
    sub.add_parser("stop", help="claude stop a background session; an interactive one is refused").add_argument("target")
    t = sub.add_parser("tail", help="the last turns of a session's transcript")
    t.add_argument("target")
    t.add_argument("--turns", type=int, default=3)
    t.add_argument("--json", action="store_true")
    u = sub.add_parser("ui", help="serve this computer's page on loopback, or print its sign-in link (`ui url`)")
    u.add_argument("what", nargs="?", choices=["url"])
    u.add_argument("--port", type=int)
    u.add_argument("--host")
    pr = sub.add_parser("profile", help="which launch profile a folder's new sessions get").add_subparsers(dest="profile_cmd", required=True)
    pr.add_parser("ls", help="every folder sessions ran in, with its profile").add_argument("--json", action="store_true")
    s = pr.add_parser("show", help="a folder's profile and what it keeps")
    s.add_argument("folder", nargs="?")
    s.add_argument("--json", action="store_true")
    s = pr.add_parser("set", help="set a folder's profile, or `inherit`")
    s.add_argument("folder")
    s.add_argument("name")
    sub.add_parser("doctor", help="check this computer is ready for fleet; changes nothing")
    sub.add_parser("install", help="put `fleet` on a plain terminal's PATH and fix what doctor marks fix")
    return p


def main(argv=None):
    os.umask(0o077)  # anything this command creates is private to the user
    argv = sys.argv[1:] if argv is None else list(argv)
    a = parser().parse_args(argv)
    try:
        if a.cmd == "sessions":
            rows = sessions_rows()
            emit(json.dumps(rows, indent=2) if a.json else sessions_text(rows))
        elif a.cmd == "cluster":
            return cluster_cmd(a)
        elif a.cmd == "open":
            import fleet_tab
            res = fleet_tab.open(a.target, print_only=a.print)
            emit(res["command"] if res["action"] == "printed" else "%s %s" % (res["action"], res["label"]))
        elif a.cmd == "stop":
            res = stop_target(a.target)
            emit("stopped %s (%s)" % (res["label"], res["id"]))
        elif a.cmd == "tail":
            return tail_cmd(a)
        elif a.cmd == "ui":
            import fleet_page
            fleet_page.verb(a.what, a.port, a.host)
        elif a.cmd == "profile":
            import fleet_page
            fleet_page.profile_cmd(a.profile_cmd, getattr(a, "folder", None), getattr(a, "name", None),
                                   getattr(a, "json", False))
        elif a.cmd in ("doctor", "install"):
            import fleet_doctor
            return fleet_doctor.run(fix=a.cmd == "install")
    except FleetError as e:
        print(e, file=sys.stderr)
        return e.code
    return 0


if __name__ == "__main__":
    sys.modules.setdefault("fleet", sys.modules[__name__])  # the modules that `import fleet` get this one
    code = main()
    try:
        sys.stdout.flush()
    except BrokenPipeError:
        stdout_gone()
    sys.exit(code)
