"""The watcher: what each cluster member is doing, read from its transcript by plain code (no Claude usage).

Each member has `clusters/<cluster>/<short>.facts.json`, written only by that member's own Stop or SessionEnd hook
(fleet_hook.py, in a detached child), so no lock is needed. It holds file paths, the branch, the repo, times, the
byte offset read up to and, for the manager only, its inbox socket. It never holds prompt or answer text; it can
be rebuilt from the transcript at any time.

`show(cluster)` builds the `fleet cluster show --json` answer: state from `claude agents --json`, the rest from the
facts plus what the transcript gained since (read on the spot for a member that is working, never saved there).
"Doing now" and the manager's answer are read from the transcript when drawn and never stored.

Transcript records used (Claude Code's JSONL): `assistant` records with `tool_use` blocks (Edit, Write, MultiEdit,
NotebookEdit for files; SendMessage with `input.to`), `user` records with `tool_result` blocks (did a send succeed),
a received message (`<cross-session-message ... from-name="X">` in a user record), and `gitBranch` on each record.

Stdlib only, Python 3.9+.
"""
import glob
import json
import os
import re
import subprocess
import time
from datetime import datetime

import fleet_cluster as fc

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
TICKET_RE = re.compile(r"[A-Z][A-Z0-9]+-\d+")
FROM_NAME_RE = re.compile(r'<cross-session-message[^>]*\bfrom-name="([^"]*)"')
DOING_MAX = 120
ANSWER_MAX = 4000
TAIL_BYTES = 1 << 20  # what is read from the end of a transcript for "doing now", the answer and `fleet tail`


# ---------------------------------------------------------------- transcripts

def epoch(ts):
    if not isinstance(ts, str) or not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def find_transcript(sid, account=None):
    """`<account>/projects/*/<sid>.jsonl`, else the same under the default account; None when there is none."""
    if not sid:
        return None
    for a in (fc.account_dir(account), fc.account_dir(None)):
        hits = glob.glob(os.path.join(a, "projects", "*", sid + ".jsonl"))
        if hits:
            return max(hits, key=lambda p: os.path.getmtime(p))
    return None


def blocks(rec):
    msg = rec.get("message")
    content = msg.get("content") if isinstance(msg, dict) else None
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def text_of(rec):
    return "\n".join(b.get("text") or "" for b in blocks(rec) if b.get("type") == "text").strip()


def is_prompt(rec):
    """A user record a person typed (not a tool result, a meta record, a command echo or a message from another
    session)."""
    if rec.get("type") != "user" or rec.get("isMeta") or rec.get("isSidechain"):
        return False
    bl = blocks(rec)
    if not bl or any(b.get("type") == "tool_result" for b in bl):
        return False
    text = text_of(rec)
    return bool(text) and not text.startswith(("<command-", "<local-command", "<task-notification")) \
        and "<cross-session-message" not in text


def records(path, offset=0):
    """(records, end) for the whole lines of `path` from byte `offset` (a last line still being written is left
    for the next read)."""
    out, pos = [], offset
    try:
        f = open(path, "rb")
    except OSError:
        return out, offset
    with f:
        f.seek(offset)
        for line in f:
            if not line.endswith(b"\n"):
                break
            pos += len(line)
            if b'"user"' not in line and b'"assistant"' not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                out.append(rec)
    return out, pos


def tail_records(path, size=TAIL_BYTES):
    """The records of the last `size` bytes of the transcript (the first, cut line is skipped)."""
    try:
        n = os.path.getsize(path)
    except OSError:
        return []
    start = max(0, n - size)
    if start:
        with open(path, "rb") as f:
            f.seek(start)
            start += len(f.readline())
    return records(path, start)[0]


def empty_facts():
    return {"transcript": None, "offset": 0, "files": {}, "branch": None, "repo": None, "sent": {}, "got": {},
            "answered_at": None, "updated": None}


def gain(facts, recs, folder):
    """Fold the facts out of new transcript records into `facts` (in place). Only names, paths and times."""
    sends = {}
    for rec in recs:
        at = epoch(rec.get("timestamp"))
        if isinstance(rec.get("gitBranch"), str) and rec["gitBranch"]:
            facts["branch"] = rec["gitBranch"]
        t = rec.get("type")
        if t == "assistant":
            for b in blocks(rec):
                if b.get("type") == "text" and (b.get("text") or "").strip() and at:
                    facts["answered_at"] = at
                if b.get("type") != "tool_use" or not isinstance(b.get("input"), dict):
                    continue
                name, inp = b.get("name"), b["input"]
                if name in EDIT_TOOLS:
                    path = inp.get("file_path") or inp.get("notebook_path")
                    if isinstance(path, str) and path:
                        real = os.path.realpath(os.path.join(folder or "/", os.path.expanduser(path)))
                        facts["files"][real] = at
                elif name == "SendMessage" and isinstance(inp.get("to"), str) and b.get("id"):
                    sends[b["id"]] = (inp["to"], at)
        elif t == "user":
            for b in blocks(rec):
                if b.get("type") == "tool_result" and b.get("tool_use_id") in sends:
                    to, sent_at = sends.pop(b["tool_use_id"])
                    raw = json.dumps(b.get("content"))
                    if not b.get("is_error") and '\\"success\\":false' not in raw and '"success":false' not in raw:
                        facts["sent"][to] = sent_at or at
            m = FROM_NAME_RE.search(text_of(rec)) if not any(b.get("type") == "tool_result" for b in blocks(rec)) else None
            if m and at:
                facts["got"][m.group(1)] = at
    return facts


# ---------------------------------------------------------------- facts files

def facts_path(cluster, short):
    return os.path.join(fc.facts_dir(cluster), short + ".facts.json")


def read_facts(cluster, short):
    try:
        with open(facts_path(cluster, short)) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_facts(cluster, short, facts):
    d = fc.facts_dir(cluster)
    os.makedirs(d, mode=0o700, exist_ok=True)
    path = facts_path(cluster, short)
    tmp = "%s.tmp.%d" % (path, os.getpid())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(facts, f)
    os.replace(tmp, path)


def repo_of(folder):
    try:
        r = subprocess.run(["git", "-C", folder, "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                           timeout=5, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return os.path.realpath(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


def current(rec, m, transcript=None):
    """The member's facts as saved, plus what the transcript gained since (not saved). -> facts."""
    facts = dict(empty_facts(), **(read_facts(rec["name"], m["short"]) or {}))
    path = transcript or facts.get("transcript") or find_transcript(m.get("sessionId"), m.get("account"))
    if path and path != facts.get("transcript"):
        facts.update(transcript=path, offset=0)
    if path:
        recs, end = records(path, int(facts.get("offset") or 0))
        gain(facts, recs, m.get("folder"))
        facts["offset"] = end
    return facts


def update(rec, m, transcript=None, socket=None, event=None, now=None):
    """What the member's own hook runs: read the transcript from the saved offset and save the facts."""
    facts = current(rec, m, transcript)
    if not facts.get("repo") and m.get("folder"):
        facts["repo"] = repo_of(m["folder"])
    if m.get("role") == "manager" and socket:
        facts["socket"] = socket
    facts["updated"] = now or time.time()
    if event:
        facts["last_event"] = event
    write_facts(rec["name"], m["short"], facts)
    return facts


# ---------------------------------------------------------------- read on draw: doing now, the answer

def target_of(inp):
    for key in ("file_path", "notebook_path", "path", "pattern", "url", "query", "to", "description"):
        v = inp.get(key)
        if isinstance(v, str) and v.strip():
            return v.strip().splitlines()[0]
    v = inp.get("command")
    if isinstance(v, str) and v.strip():
        return v.strip().splitlines()[0]
    return ""


def first_line(text, limit=DOING_MAX):
    line = next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "")
    return line if len(line) <= limit else line[:limit - 1] + "…"


def doing_now(path):
    """The newest tool call's name and target, else the first line of the last answer; "" when nothing."""
    for rec in reversed(tail_records(path) if path else []):
        if rec.get("type") != "assistant":
            if is_prompt(rec):
                return ""
            continue
        bl = blocks(rec)
        for b in reversed(bl):
            if b.get("type") == "tool_use":
                inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                return first_line("%s %s" % (b.get("name") or "tool", target_of(inp)))
            if b.get("type") == "text" and (b.get("text") or "").strip():
                return first_line(b["text"])
    return ""


def answer_after(path, since):
    """The manager's newest answer after `since` (the last brief): {at, text} or None."""
    if not path or not since:
        return None
    for rec in reversed(tail_records(path)):
        if rec.get("type") != "assistant":
            continue
        at = epoch(rec.get("timestamp"))
        if at is None or at <= since:
            return None
        text = text_of(rec)
        if text:
            return {"at": at, "text": text[:ANSWER_MAX]}
    return None


# ---------------------------------------------------------------- show

def newest(*vals):
    vals = [v for v in vals if v]
    return max(vals) if vals else None


def ticket_of(m, branch):
    if m.get("ticket"):
        return m["ticket"]
    hit = TICKET_RE.search(branch or "")
    return hit.group(0) if hit else None


def overlaps(rows):
    """Pairs of members on the same real file, the same ticket, or the same repo and branch."""
    out = []
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            pair = [a["short"], b["short"]]
            common = sorted(set(f["path"] for f in a["files"]) & set(f["path"] for f in b["files"]))
            for path in common:
                out.append({"kind": "file", "members": pair, "path": path,
                            "what": "%s and %s both edited %s." % (a["short"], b["short"], path)})
            if a["ticket"] and a["ticket"] == b["ticket"]:
                out.append({"kind": "ticket", "members": pair, "ticket": a["ticket"],
                            "what": "%s and %s both work on %s." % (a["short"], b["short"], a["ticket"])})
            if a["repo"] and a["branch"] and (a["repo"], a["branch"]) == (b["repo"], b["branch"]):
                out.append({"kind": "branch", "members": pair, "repo": a["repo"], "branch": a["branch"],
                            "what": "%s and %s are both on the branch %s of %s." % (a["short"], b["short"], a["branch"],
                                                                                  a["repo"])})
    return out


def show(cluster, now=None):
    """The `fleet cluster show --json` answer for `cluster`, or None when there is no such cluster."""
    rec = fc.load(cluster)
    if rec is None:
        return None
    now = now or time.time()
    agents, answered = fc.live(fc.accounts_in([rec]))
    manager = fc.manager_of(rec)
    manager_name = fc.session_name(cluster, manager["short"]) if manager else None
    facts = {}
    states = {}
    for m in rec["members"]:
        entry = agents.get(m.get("sessionId"))
        states[m["short"]] = (entry, fc.state_of(entry, answered.get(fc.account_dir(m.get("account")), False)))
        working = states[m["short"]][1] == "working"
        facts[m["short"]] = current(rec, m) if working else dict(empty_facts(),
                                                                **(read_facts(cluster, m["short"]) or {}))
    mf = facts.get(manager["short"]) if manager else {}
    sock = (mf or {}).get("socket")
    rows = []
    for m in rec["members"]:
        entry, state = states[m["short"]]
        f = facts[m["short"]]
        name = fc.session_name(cluster, m["short"])
        path = f.get("transcript") or find_transcript(m.get("sessionId"), m.get("account"))
        quiet_since = None
        if state == "working" and path:
            try:
                quiet_since = os.path.getmtime(path)
            except OSError:
                pass
        is_manager = m.get("role") == "manager"
        asked = None if is_manager else newest((mf or {}).get("sent", {}).get(name), f["got"].get(manager_name))
        reported = None if is_manager else newest(f["sent"].get(manager_name),
                                                  f["sent"].get("uds:" + sock) if sock else None,
                                                  (mf or {}).get("got", {}).get(name))
        files = sorted(({"path": p, "at": at} for p, at in f["files"].items()), key=lambda x: -(x["at"] or 0))
        rows.append({
            "short": m["short"], "role": m.get("role") or "member", "name": name,
            "id": (entry or {}).get("id") or m.get("id"), "sessionId": m.get("sessionId"),
            "state": state, "kind": (entry or {}).get("kind"),
            "quiet_since": quiet_since, "quiet_min": int((now - quiet_since) // 60) if quiet_since else None,
            "doing": doing_now(path) if state in ("working", "waiting", "idle", "done") else "",
            "folder": m.get("folder"), "account": fc.account_label(m.get("account")),
            "account_dir": fc.account_dir(m.get("account")),
            "ticket": ticket_of(m, f.get("branch")), "branch": f.get("branch"), "repo": f.get("repo"),
            "files": files, "asked_at": asked, "reported_at": reported,
            "owes": bool(asked and (not reported or asked > reported)),
            "started_at": m.get("started_at"), "last_stop": f.get("updated"),
        })
    briefed = fc.last_brief(cluster)
    mpath = None
    if manager:
        mpath = (mf or {}).get("transcript") or find_transcript(manager.get("sessionId"), manager.get("account"))
    return {"name": cluster, "permission_mode": rec.get("permission_mode"), "created_at": rec.get("created_at"),
            "manager": manager["short"] if manager else None, "members": rows, "overlaps": overlaps(rows),
            "briefed_at": briefed, "answer": answer_after(mpath, briefed),
            "list_answered": all(answered.values()), "as_of": now}


# ---------------------------------------------------------------- tail

def turns(path, n=3):
    """The last `n` turns of a transcript: [{role: user|assistant, text, at}], oldest first."""
    out, prompts = [], 0
    for rec in reversed(tail_records(path)):
        if rec.get("type") == "assistant":
            text = text_of(rec)
            if text:
                out.append({"role": "assistant", "text": text, "at": epoch(rec.get("timestamp"))})
        elif is_prompt(rec):
            out.append({"role": "user", "text": text_of(rec), "at": epoch(rec.get("timestamp"))})
            prompts += 1
            if prompts >= n:
                break
    return list(reversed(out))
