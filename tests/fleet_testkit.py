"""Fixtures for the fleet tests: one computer with a fake `claude`, fake inbox sockets and fake transcripts.

The fake `claude` (FLEET_CLAUDE_BIN) answers the documented commands fleet uses:
- `agents --json`: the entries of $STUB_DIR/agents.json, plus every session a `--bg` call started that `stop` has
  not ended. With CLAUDE_CONFIG_DIR set to a folder whose `agents.<folder name>.json` exists in $STUB_DIR, that file
  is listed instead (an account folder that is not linked to the others). STUB_AGENTS_BROKEN answers no JSON.
- `--bg ... --name N ...`: starts N (id $STUB_BG_ID, or the next of STUB_BG_IDS), listed as a background session.
- `stop ID`, `rm ID`, `attach ID`.
Every call but `agents` is logged to $STUB_DIR/calls.jsonl with its argv, cwd and CLAUDE_CONFIG_DIR.

A FakeSession is a unix socket that records every line posted to it (an inbox), listed in agents.json.
Nothing here reads the real ~/.claude: HOME, CLAUDE_CONFIG_DIR and FLEET_HOME point into a temp folder.
"""
import json
import os
import socket
import stat
import sys
import tempfile
import threading
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import fleet  # noqa: E402
import fleet_page  # noqa: E402,F401

CLAUDE_STUB = """#!%s
import json, os, sys, time
a = sys.argv[1:]
d = os.environ["STUB_DIR"]


def load(name, default):
    try:
        return json.load(open(os.path.join(d, name)))
    except (OSError, ValueError):
        return default


def save(name, data):
    json.dump(data, open(os.path.join(d, name), "w"))


cfg = os.environ.get("CLAUDE_CONFIG_DIR")
if a[:1] == ["agents"]:
    if os.environ.get("STUB_AGENTS_BROKEN"):
        print("not json")
        sys.exit(0)
    own = os.path.join(d, "agents.%%s.json" %% os.path.basename(cfg)) if cfg else None
    if own and os.path.exists(own):
        print(json.dumps(load(os.path.basename(own), [])))
        sys.exit(0)
    stopped = load("stopped.json", [])
    print(json.dumps(load("agents.json", []) + [e for e in load("started.json", []) if e["id"] not in stopped]))
    sys.exit(0)
with open(os.path.join(d, "calls.jsonl"), "a") as f:
    f.write(json.dumps({"argv": a, "cwd": os.getcwd(), "config_dir": cfg}) + "\\n")
if a[:1] == ["stop"]:
    save("stopped.json", load("stopped.json", []) + [a[1]])
    print("stopped " + a[1])
elif a[:1] == ["rm"]:
    save("started.json", [e for e in load("started.json", []) if e["id"] != a[1]])
    print("removed " + a[1])
elif a[:1] == ["attach"]:
    print("attached " + a[1])
elif "--bg" in a:
    if os.environ.get("STUB_FAIL"):
        sys.stderr.write(os.environ["STUB_FAIL"] + "\\n")
        sys.exit(1)
    ids = [x for x in (os.environ.get("STUB_BG_IDS") or "").split(",") if x]
    started = load("started.json", [])
    bid = ids[len(started)] if len(ids) > len(started) else os.environ.get("STUB_BG_ID") or "ab12cd34"
    name = a[a.index("--name") + 1] if "--name" in a else ""
    started.append({"id": bid, "sessionId": bid + "-0000-4000-8000-000000000000", "name": name, "cwd": os.getcwd(),
                    "kind": "background", "state": "working", "pid": os.getpid(), "startedAt": int(time.time() * 1000)})
    save("started.json", started)
    print("backgrounded \\u00b7 %%s \\u00b7 %%s" %% (bid, name))
else:
    sys.stderr.write("unknown command\\n")
    sys.exit(2)
"""


def install_claude_stub(world, bg_id="ab12cd34"):
    """Put the fake `claude` in place as FLEET_CLAUDE_BIN; -> the folder STUB_DIR points at."""
    d = os.path.join(world.base, "claude-stub")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "claude")
    with open(path, "w") as f:
        f.write(CLAUDE_STUB % sys.executable)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    world.mp.setenv("FLEET_CLAUDE_BIN", path)
    world.mp.setenv("STUB_DIR", d)
    world.mp.setenv("STUB_BG_ID", bg_id)
    for k in ("STUB_FAIL", "STUB_AGENTS_BROKEN", "STUB_BG_IDS"):
        world.mp.delenv(k, raising=False)
    return d


class FakeSession:
    """An inbox socket that records every line posted to it."""

    def __init__(self, base, name):
        self.name = name
        self.sock_path = os.path.join(base, "s", "%s.sock" % name)
        self.lines = []
        self.reply = b""  # what the socket answers before it closes
        self.srv = socket.socket(socket.AF_UNIX)
        self.srv.bind(self.sock_path)
        self.srv.listen(8)
        self.srv.settimeout(0.2)
        self.stop = False
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        while not self.stop:
            try:
                c, _ = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            data = b""
            c.settimeout(2)
            try:
                while True:
                    chunk = c.recv(65536)
                    if not chunk:
                        break
                    data += chunk
            except (OSError, socket.timeout):
                pass
            if self.reply:
                try:
                    c.sendall(self.reply)
                except OSError:
                    pass
            c.close()
            for ln in data.decode().splitlines():
                self.lines.append(json.loads(ln))

    def messages(self):
        return [ln for ln in self.lines if ln.get("type") == "user"]

    def close(self):
        self.stop = True
        self.srv.close()


class World:
    def __init__(self, base, monkeypatch, capsys):
        self.base, self.mp, self.capsys = base, monkeypatch, capsys
        os.makedirs(os.path.join(base, "s"))
        self.home = os.path.join(base, "userhome")
        os.makedirs(os.path.join(self.home, ".claude", "projects"))
        monkeypatch.setenv("FLEET_HOME", os.path.join(base, "home"))
        monkeypatch.setenv("FLEET_SHARED_TOKEN_FILE", os.path.join(base, "shared-token"))  # never the owner's
        monkeypatch.setenv("HOME", self.home)
        monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
        for k in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_MESSAGING_SOCKET", "FLEET_OSASCRIPT", "FLEET_PLATFORM",
                  "FLEET_PS", "FLEET_TMUX", "FLEET_HOOK_FOREGROUND"):
            monkeypatch.delenv(k, raising=False)
        monkeypatch.setenv("FLEET_FIND_WAIT", "1")
        monkeypatch.setenv("FLEET_TMUX", os.path.join(base, "no-tmux"))
        self.sessions = []
        self.stub_dir = install_claude_stub(self)

    @property
    def fleet_home(self):
        return os.environ["FLEET_HOME"]

    def session(self, name):
        s = FakeSession(self.base, name)
        self.sessions.append(s)
        return s

    def account(self, name, trusted=(), linked=True):
        """An account folder `~/.claude-<name>` whose .claude.json trusts the folders in `trusted`. linked=False
        gives it a session list of its own (agents.<folder>.json, empty until a test writes it)."""
        d = os.path.join(self.home, ".claude-" + name)
        os.makedirs(os.path.join(d, "projects"), exist_ok=True)
        with open(os.path.join(d, ".claude.json"), "w") as f:
            json.dump({"projects": {os.path.realpath(t): {"hasTrustDialogAccepted": True} for t in trusted}}, f)
        if not linked:
            self.agents_for(name, [])
        return d

    def trust_default(self, *folders):
        with open(os.path.join(self.home, ".claude.json"), "w") as f:
            json.dump({"projects": {os.path.realpath(t): {"hasTrustDialogAccepted": True} for t in folders}}, f)

    def folder(self, name):
        p = os.path.join(self.base, "work", name)
        os.makedirs(p, exist_ok=True)
        return p

    def agents(self, *entries):
        with open(os.path.join(self.stub_dir, "agents.json"), "w") as f:
            json.dump(list(entries), f)

    def agents_for(self, account_name, entries):
        with open(os.path.join(self.stub_dir, "agents..claude-%s.json" % account_name), "w") as f:
            json.dump(list(entries), f)

    def started(self):
        try:
            return json.load(open(os.path.join(self.stub_dir, "started.json")))
        except (OSError, ValueError):
            return []

    def calls(self):
        try:
            return [json.loads(x) for x in open(os.path.join(self.stub_dir, "calls.jsonl"))]
        except OSError:
            return []

    def run(self, *argv):
        """`fleet <argv>` in this process -> (code, stdout, stderr)."""
        self.capsys.readouterr()
        try:
            code = fleet.main(list(argv))
        except SystemExit as e:  # argparse
            code = e.code
        out = self.capsys.readouterr()
        return code, out.out, out.err

    def close(self):
        for s in self.sessions:
            s.close()


@pytest.fixture
def world(monkeypatch, capsys):
    base = tempfile.mkdtemp(prefix="fl", dir="/tmp")  # short: unix socket paths are limited to ~100 bytes
    w = World(base, monkeypatch, capsys)
    yield w
    w.close()
    import shutil
    shutil.rmtree(base, ignore_errors=True)


def wait_for(cond, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


# ---------------------------------------------------------------- transcripts

def ts(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))


def tool_use(tid, name, at, branch="main", **inp):
    return {"type": "assistant", "timestamp": ts(at), "gitBranch": branch,
            "message": {"role": "assistant", "content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def tool_result(tid, at, text="ok", branch="main"):
    return {"type": "user", "timestamp": ts(at), "gitBranch": branch,
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid,
                                                      "content": [{"type": "text", "text": text}]}]}}


def said(text, at, branch="main"):
    return {"type": "assistant", "timestamp": ts(at), "gitBranch": branch,
            "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def prompt(text, at, branch="main"):
    return {"type": "user", "timestamp": ts(at), "gitBranch": branch, "message": {"role": "user", "content": text}}


def received(from_name, text, at, branch="main"):
    body = ('Another Claude session sent a message:\n<cross-session-message from="uds:/run/x.sock" from-name="%s" '
            'from-mode="bypass">\n%s\n</cross-session-message>' % (from_name, text))
    return prompt(body, at, branch)


def sent_ok(tid, to, at, branch="main"):
    """A SendMessage call and its successful result."""
    return [tool_use(tid, "SendMessage", at, branch, to=to, message="report"),
            tool_result(tid, at + 1, '{"success":true,"message":"in that session\'s inbox"}', branch)]


def write_transcript(path, recs, append=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a" if append else "w") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    return path
