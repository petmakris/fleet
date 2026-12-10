"""Clusters: a named group of background sessions on this computer, one of them the manager.

A cluster is one record, `$FLEET_HOME/clusters/<name>.json`: the spec it was started from plus, per member, the
`sessionId`, `id` and `started_at` Claude gave it. Only `start`, `add` and `end` write it. What a member is doing is
never stored here: the session list (`claude agents --json`) says whether it runs, and fleet_watch reads the rest
from its transcript.

Each member starts as `claude --bg --name <cluster>-<short> --permission-mode <mode> --settings <json> "<preamble +
task>"` in its own folder, on its own account (`CLAUDE_CONFIG_DIR`; the default account `~/.claude` runs with the
variable unset, because Claude reads `~/.claude.json` only then). One cluster has one permission mode: a session
holds a message from a sender in a different mode for its user's approval.

Stdlib only, Python 3.9+.
"""
import json
import os
import re
import shutil
import subprocess
import time

import fleet
from fleet import FleetError

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
SHORT_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,23}$")
MODES = ("default", "acceptEdits", "plan", "auto", "dontAsk", "bypassPermissions")
SPEC_KEYS = ("name", "permission_mode", "members")
MEMBER_KEYS = ("short", "role", "folder", "account", "task", "ticket")
ROLES = ("manager", "member")
TASK_MAX = 20000


# ---------------------------------------------------------------- where things are

def clusters_dir():
    return os.path.join(fleet.fleet_home(), "clusters")


def record_path(name):
    return os.path.join(clusters_dir(), name + ".json")


def facts_dir(name):
    return os.path.join(clusters_dir(), name)


def default_account():
    return os.path.join(os.path.expanduser("~"), ".claude")


def account_dir(account):
    """An account folder as an absolute path: `~` expanded, the default account when none is given."""
    return os.path.abspath(os.path.expanduser(account or default_account()))


def account_label(account):
    """What the page shows for an account folder: `second` for `~/.claude-second`, `default` for `~/.claude`."""
    base = os.path.basename(account_dir(account))
    if base == ".claude":
        return "default"
    return base[len(".claude-"):] if base.startswith(".claude-") else base


def is_default_account(account):
    return os.path.realpath(account_dir(account)) == os.path.realpath(default_account())


def account_env(account, base=None):
    """The environment a command for this account runs with: CLAUDE_CONFIG_DIR set to the folder, or removed for
    the default account (with the variable set to `~/.claude`, Claude reads `~/.claude/.claude.json` instead of
    `~/.claude.json`, and its trusted folders differ)."""
    env = dict(os.environ if base is None else base)
    if is_default_account(account):
        env.pop("CLAUDE_CONFIG_DIR", None)
    else:
        env["CLAUDE_CONFIG_DIR"] = account_dir(account)
    return env


def config_dir_of(transcript):
    """The Claude config folder a transcript sits in (the part before `/projects/`), or None."""
    if transcript and "/projects/" in transcript:
        return os.path.normpath(transcript[:transcript.index("/projects/")])
    return None


def session_name(cluster, short):
    return "%s-%s" % (cluster, short)


def manager_of(rec):
    return next((m for m in rec.get("members") or [] if m.get("role") == "manager"), None)


# ---------------------------------------------------------------- the record

def load(name):
    """The record of cluster `name`, or None when there is none (or it cannot be read)."""
    if not isinstance(name, str) or not NAME_RE.match(name):
        return None
    try:
        with open(record_path(name)) as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) and isinstance(rec.get("members"), list) else None


def names():
    """The names of the clusters that have a record (ended ones are under clusters/ended/ and not listed)."""
    try:
        files = os.listdir(clusters_dir())
    except OSError:
        return []
    return sorted(f[:-5] for f in files if f.endswith(".json") and NAME_RE.match(f[:-5]))


def all_records():
    return [r for r in (load(n) for n in names()) if r]


def save(rec):
    """Write the record atomically, private to the user."""
    fleet.private_home()
    os.makedirs(clusters_dir(), mode=0o700, exist_ok=True)
    path = record_path(rec["name"])
    tmp = "%s.tmp.%d" % (path, os.getpid())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(rec, f, indent=1)
    os.replace(tmp, path)


def member_by_short(rec, short):
    return next((m for m in rec.get("members") or [] if m.get("short") == short), None)


def member_of_session(sid):
    """(record, member) of the cluster member whose session is `sid`, or (None, None)."""
    if not sid:
        return None, None
    for rec in all_records():
        for m in rec["members"]:
            if m.get("sessionId") == sid:
                return rec, m
    return None, None


# ---------------------------------------------------------------- the live list, per account

def accounts_in(records):
    """The distinct account folders the records name, the default one first."""
    out = [account_dir(None)]
    for rec in records:
        for m in rec.get("members") or []:
            a = account_dir(m.get("account"))
            if a not in out:
                out.append(a)
    return out


def live(accounts):
    """`claude agents --json` run once per account folder and merged by sessionId -> ({sessionId: entry},
    {account: bool answered}). The list is shared only between account folders whose `jobs` and `sessions` are
    links, so each distinct folder is asked."""
    seen, answered = {}, {}
    for a in accounts:
        got = fleet.agents_list(env=account_env(a))
        answered[a] = got is not None
        for e in got or []:
            sid = e.get("sessionId")
            if sid and sid not in seen:
                seen[sid] = dict(e, account=a)
    return seen, answered


STATES = {"working": "working", "busy": "working", "blocked": "waiting", "waiting": "waiting", "done": "done",
          "failed": "failed", "idle": "idle"}


def state_of(entry, answered=True):
    """working, waiting (on its user), done, failed, idle, gone (in the record, in no list) or unknown (the list
    did not answer)."""
    if entry is None:
        return "gone" if answered else "unknown"
    for key in ("state", "status"):
        v = STATES.get(str(entry.get(key) or ""))
        if v:
            return v
    return "unknown"


# ---------------------------------------------------------------- checks before starting

def trusted(folder, account):
    """Does Claude trust `folder` (or a folder above it) for this account? None when it cannot tell."""
    cfg = os.path.join(os.path.expanduser("~"), ".claude.json") if is_default_account(account) \
        else os.path.join(account_dir(account), ".claude.json")
    try:
        with open(cfg) as f:
            projects = json.load(f).get("projects") or {}
    except (OSError, ValueError, AttributeError):
        return None
    d = os.path.realpath(folder)
    while True:
        p = projects.get(d)
        if isinstance(p, dict) and p.get("hasTrustDialogAccepted"):
            return True
        up = os.path.dirname(d)
        if up == d:
            return False
        d = up


def holds_inbound(folder):
    """True when the project's own settings force `crossSessionInbound: hold`: its members could not be messaged."""
    for name in ("settings.json", "settings.local.json"):
        try:
            with open(os.path.join(folder, ".claude", name)) as f:
                if json.load(f).get("crossSessionInbound") == "hold":
                    return True
        except (OSError, ValueError, AttributeError):
            continue
    return False


def check_member(m, taken_shorts):
    if not isinstance(m, dict):
        raise FleetError("fleet: each member must be an object.", 2)
    extra = sorted(set(m) - set(MEMBER_KEYS))
    if extra:
        raise FleetError("fleet: unknown member field %s." % ", ".join(extra), 2)
    short = m.get("short")
    if not isinstance(short, str) or not SHORT_RE.match(short):
        raise FleetError("fleet: %r is not a short name (lower-case letters, digits and hyphens)." % (short,), 2)
    if short in taken_shorts:
        raise FleetError("fleet: the short name %r is used twice." % short)
    role = m.get("role") or "member"
    if role not in ROLES:
        raise FleetError("fleet: %s: role must be manager or member." % short, 2)
    for key in ("folder", "task"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            raise FleetError("fleet: %s: %s is required." % (short, key), 2)
    if len(m["task"]) > TASK_MAX:
        raise FleetError("fleet: %s: the task is longer than %d characters." % (short, TASK_MAX), 2)
    for key in ("account", "ticket"):
        if m.get(key) is not None and not isinstance(m[key], str):
            raise FleetError("fleet: %s: %s must be text." % (short, key), 2)
    folder = os.path.abspath(os.path.expanduser(m["folder"]))
    if not os.path.isdir(folder):
        raise FleetError("fleet: %s: the folder %s does not exist." % (short, folder))
    account = account_dir(m.get("account"))
    if not os.path.isdir(account):
        raise FleetError("fleet: %s: the account folder %s does not exist." % (short, account))
    if trusted(folder, account) is False:
        raise FleetError("fleet: %s: Claude Code does not trust %s on the account %s, and --bg refuses an untrusted "
                         "folder.\nFix: run `claude` once in that folder on that account and accept the trust prompt."
                         % (short, folder, account_label(account)))
    if holds_inbound(folder):
        raise FleetError("fleet: %s: the project in %s sets crossSessionInbound to hold, so the manager could not "
                         "message this member." % (short, folder))
    out = {"short": short, "role": role, "folder": folder, "account": account, "task": m["task"]}
    if m.get("ticket"):
        out["ticket"] = m["ticket"].strip()
    return out


def check_spec(spec):
    if not isinstance(spec, dict):
        raise FleetError("fleet: the spec must be a JSON object.", 2)
    extra = sorted(set(spec) - set(SPEC_KEYS))
    if extra:
        raise FleetError("fleet: unknown spec field %s." % ", ".join(extra), 2)
    name = spec.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise FleetError("fleet: %r is not a cluster name (lower-case letters, digits and hyphens, at most 32)."
                         % (name,), 2)
    mode = spec.get("permission_mode") or "default"
    if mode not in MODES:
        raise FleetError("fleet: permission_mode must be one of %s." % ", ".join(MODES), 2)
    members = spec.get("members")
    if not isinstance(members, list) or not members:
        raise FleetError("fleet: the spec needs at least one member.", 2)
    if load(name) is not None or os.path.exists(record_path(name)):
        raise FleetError("fleet: a cluster named %s already exists." % name)
    out, shorts = [], set()
    for m in members:
        c = check_member(m, shorts)
        shorts.add(c["short"])
        out.append(c)
    if sum(1 for m in out if m["role"] == "manager") != 1:
        raise FleetError("fleet: a cluster has exactly one member with role manager.", 2)
    out.sort(key=lambda m: m["role"] != "manager")  # the manager starts first
    return {"name": name, "permission_mode": mode, "members": out}


def refuse_taken_names(cluster, members, agents):
    names_live = {str(e.get("name") or "") for e in agents.values()}
    for m in members:
        n = session_name(cluster, m["short"])
        if n in names_live:
            raise FleetError("fleet: a running session is already named %s." % n)


# ---------------------------------------------------------------- starting

def preamble(cluster, short, role, manager_short):
    """The three lines each member's first task starts with."""
    name = session_name(cluster, short)
    if role == "manager":
        return ("You are %s, the manager of the fleet cluster %s on this computer.\n"
                "Read `fleet cluster show %s --json` for what every member is doing and who owes a report; never "
                "keep your own list and never ask members for their state.\n"
                "Give work with one SendMessage per member, and wait for reports with notify_when_idle, never a timer.\n"
                % (name, cluster, cluster))
    return ("You are %s, a member of the fleet cluster %s on this computer.\n"
            "Report to %s with SendMessage.\n"
            "Report when you finish, and when you are asked.\n" % (name, cluster, session_name(cluster, manager_short)))


def member_settings():
    """--settings for a member: fleet's state folder, accept messages, and no worktree (members write to the
    real checkout they are started in)."""
    return json.dumps({"env": {"FLEET_HOME": fleet.fleet_home()}, "crossSessionInbound": "accept",
                       "worktree": {"bgIsolation": "none"}}, separators=(",", ":"))


def start_member(cluster, mode, m, manager_short):
    name = session_name(cluster, m["short"])
    pre = preamble(cluster, m["short"], m["role"], manager_short)
    args = ["--bg", "--name", name, "--permission-mode", mode, "--settings", member_settings()]
    entry = fleet.start_background(args, m["folder"], name, prompt=pre + "\n" + m["task"],
                                   env=account_env(m["account"]))
    return dict(m, sessionId=entry.get("sessionId") or "", id=entry.get("id") or (entry.get("sessionId") or "")[:8],
                started_at=time.time())


def start(spec):
    """Start every member of `spec`, manager first, saving the record after each. -> the record."""
    spec = check_spec(spec)
    agents, _ = live(accounts_in([spec]))
    refuse_taken_names(spec["name"], spec["members"], agents)
    manager_short = manager_of(spec)["short"]
    rec = {"name": spec["name"], "permission_mode": spec["permission_mode"], "created_at": time.time(), "members": []}
    for m in spec["members"]:
        rec["members"].append(start_member(rec["name"], rec["permission_mode"], m, manager_short))
        save(rec)
    return rec


def add(cluster, short, folder, account, task, ticket=None):
    """Start one more member of a running cluster. -> the member as recorded."""
    rec = load(cluster)
    if rec is None:
        raise FleetError("fleet: no cluster named %s." % cluster)
    m = check_member({"short": short, "folder": folder, "account": account, "task": task, "ticket": ticket},
                     {x["short"] for x in rec["members"]})
    agents, _ = live(accounts_in([rec, {"members": [m]}]))
    refuse_taken_names(cluster, [m], agents)
    manager = manager_of(rec)
    added = start_member(cluster, rec.get("permission_mode") or "default", m, manager["short"] if manager else "manager")
    rec["members"].append(added)
    save(rec)
    return added


def end(cluster, rm=False):
    """`claude stop` every running member; with `rm` also `claude rm` each and move the record (and the facts) to
    clusters/ended/. -> [{short, id, stopped, removed}]."""
    rec = load(cluster)
    if rec is None:
        raise FleetError("fleet: no cluster named %s." % cluster)
    agents, answered = live(accounts_in([rec]))
    if not any(answered.values()):
        raise FleetError("fleet: cannot read the session list (`claude agents --json` did not answer); nothing is "
                         "stopped.")
    out = []
    for m in rec["members"]:
        e = agents.get(m.get("sessionId"))
        row = {"short": m["short"], "id": m.get("id"), "stopped": False, "removed": False}
        env = account_env(m.get("account"))
        if e and e.get("kind") in ("background", "bg") and e.get("pid"):
            row["stopped"] = run_claude(["stop", e.get("id") or m["id"]], env) == 0
        if rm and m.get("id"):
            row["removed"] = run_claude(["rm", m["id"]], env) == 0
        out.append(row)
    if rm:
        ended = os.path.join(clusters_dir(), "ended")
        os.makedirs(ended, mode=0o700, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        os.replace(record_path(cluster), os.path.join(ended, "%s-%s.json" % (cluster, stamp)))
        if os.path.isdir(facts_dir(cluster)):
            shutil.move(facts_dir(cluster), os.path.join(ended, "%s-%s" % (cluster, stamp)))
    return out


def run_claude(args, env):
    try:
        return subprocess.run([fleet.claude_bin()] + args, capture_output=True, text=True, timeout=60,
                              env=env).returncode
    except (OSError, subprocess.SubprocessError):
        return 1


# ---------------------------------------------------------------- brief: one line to the manager

def brief_path(cluster):
    return os.path.join(facts_dir(cluster), "brief.json")


def last_brief(cluster):
    try:
        with open(brief_path(cluster)) as f:
            at = json.load(f).get("at")
        return float(at) if at else None
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def brief(cluster, text):
    """One line into the manager's inbox socket (noted by the manager's own Stop hook). -> {sent, state, why}.
    A busy manager reads it at its next tool round; an idle one at once."""
    import fleet_watch
    rec = load(cluster)
    if rec is None:
        raise FleetError("fleet: no cluster named %s." % cluster)
    if not isinstance(text, str) or not text.strip() or len(text) > TASK_MAX:
        raise FleetError("fleet: the brief must be text of 1 to %d characters." % TASK_MAX, 2)
    manager = manager_of(rec)
    if manager is None:
        raise FleetError("fleet: the cluster %s has no manager." % cluster)
    agents, answered = live([account_dir(manager.get("account"))])
    state = state_of(agents.get(manager.get("sessionId")), all(answered.values()))
    if state in ("gone", "unknown", "failed"):
        return {"sent": False, "state": state, "why": "the manager is %s" % ("not running" if state == "gone" else state)}
    sock = (fleet_watch.read_facts(cluster, manager["short"]) or {}).get("socket")
    if not sock:
        return {"sent": False, "state": state,
                "why": "the manager has not finished a turn yet, so its inbox is not known; try again after its first answer"}
    written, why = fleet.post(sock, " ".join(text.split()), "fleet:brief", "fleet")
    if written:
        os.makedirs(facts_dir(cluster), mode=0o700, exist_ok=True)
        tmp = brief_path(cluster) + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"at": time.time()}, f)
        os.replace(tmp, brief_path(cluster))
    return {"sent": bool(written), "state": "busy" if state == "working" else "idle" if state in ("idle", "done") else state,
            "why": why}


# ---------------------------------------------------------------- list

def listing():
    """[{name, members, states: {state: n}}] for every cluster."""
    recs = all_records()
    agents, answered = live(accounts_in(recs))
    out = []
    for rec in recs:
        counts = {}
        for m in rec["members"]:
            st = state_of(agents.get(m.get("sessionId")), answered.get(account_dir(m.get("account")), False))
            counts[st] = counts.get(st, 0) + 1
        out.append({"name": rec["name"], "members": len(rec["members"]), "states": counts})
    return out
