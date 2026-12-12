"""fleet open (a Ghostty tab around `claude attach <exact id>`), fleet stop, fleet sessions and the CLI's verbs, with
a fake `claude`, a fake osascript and a fake ps."""
import json
import os
import re
import stat
import subprocess
import sys

import pytest

from fleet_testkit import ROOT, fleet, world  # noqa: F401

import fleet_cluster as fc  # noqa: E402
import fleet_tab  # noqa: E402

FAKE_OSA = """#!%s
import json, os, sys
script = sys.stdin.read()
d = os.environ["OSA_DIR"]
kind = "open" if "new surface configuration" in script else "focus" if "select tab" in script else "list"
with open(os.path.join(d, "osa.jsonl"), "a") as f:
    f.write(json.dumps({"kind": kind, "args": sys.argv[2:]}) + "\\n")
if kind == "list":
    sys.stdout.write(open(os.path.join(d, "terminals.txt")).read() if os.path.exists(os.path.join(d, "terminals.txt")) else "")
elif kind == "open":
    print("/dev/ttys099")
else:
    print("focused")
"""

FAKE_PS = """#!%s
import os, sys
a = sys.argv[1:]
d = os.environ["OSA_DIR"]
key = "tty-" + a[a.index("-t") + 1] if "-t" in a else "pid-" + a[a.index("-p") + 1] if "-p" in a else "none"
p = os.path.join(d, key)
sys.stdout.write(open(p).read() if os.path.exists(p) else "")
"""


@pytest.fixture
def mac(world):
    """A fake Ghostty: osascript and ps are scripts; terminals.txt is what the list script answers."""
    d = os.path.join(world.base, "osa")
    os.makedirs(d)
    for name, body in (("osascript", FAKE_OSA), ("ps", FAKE_PS)):
        path = os.path.join(d, name)
        open(path, "w").write(body % sys.executable)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    world.mp.setenv("OSA_DIR", d)
    world.mp.setenv("FLEET_OSASCRIPT", os.path.join(d, "osascript"))
    world.mp.setenv("FLEET_PS", os.path.join(d, "ps"))

    class M:
        dir = d

        def calls(self):
            try:
                return [json.loads(x) for x in open(os.path.join(d, "osa.jsonl"))]
            except OSError:
                return []

        def put(self, name, text):
            open(os.path.join(d, name), "w").write(text)
    return M()


def member_cluster(world, account=None):
    folder = world.folder("b")
    acct = account or world.account("side")
    fc.save({"name": "today", "permission_mode": "auto", "members": [
        {"short": "346", "role": "member", "folder": folder, "account": acct, "task": "t",
         "sessionId": "bbbb0002-0000-4000-8000-000000000000", "id": "bbbb0002", "started_at": 1}]})
    world.agents({"id": "bbbb0002", "sessionId": "bbbb0002-0000-4000-8000-000000000000", "name": "today-346",
                  "pid": 4242, "kind": "background", "state": "done", "cwd": folder})
    return folder, acct


def test_open_starts_a_tab_with_the_absolute_claude_path_the_exact_id_folder_and_account(world, mac):
    folder, acct = member_cluster(world)
    world.mp.setenv("FLEET_CLAUDE_BIN", os.path.join(world.stub_dir, "claude"))
    code, out, err = world.run("open", "today/346")
    assert (code, out, err) == (0, "opened today/346\n", "")
    kinds = [c["kind"] for c in mac.calls()]
    assert kinds == ["list", "open"]
    cmd, cwd, env, name = mac.calls()[1]["args"]
    assert cmd == "%s attach bbbb0002" % os.path.join(world.stub_dir, "claude")
    assert os.path.isabs(cmd.split()[0]) and re.search(r" attach [0-9a-f]{8}$", cmd)
    assert (cwd, env, name) == (folder, "CLAUDE_CONFIG_DIR=" + acct, "today/346")


def test_open_finds_claude_by_its_absolute_path_when_it_is_only_on_path(world, mac, monkeypatch):
    member_cluster(world)
    monkeypatch.setenv("FLEET_CLAUDE_BIN", "claude")
    monkeypatch.setenv("PATH", world.stub_dir + os.pathsep + os.environ["PATH"])
    assert fleet_tab.claude_path() == os.path.join(world.stub_dir, "claude")


def test_open_focuses_the_tab_that_already_attaches_and_opens_no_second_one(world, mac):
    member_cluster(world)
    mac.put("terminals.txt", "1\t1\t/dev/ttys003\n1\t2\t/dev/ttys007\n")
    mac.put("tty-ttys007", "-/Users/x/.local/bin/claude attach bbbb0002\n")
    mac.put("tty-ttys003", "zsh\n")
    code, out, _ = world.run("open", "bbbb0002")
    assert (code, out) == (0, "focused today/346\n")
    assert [(c["kind"], c["args"]) for c in mac.calls()] == [("list", []), ("focus", ["1", "2"])]


def test_the_list_script_binds_the_tab_character_outside_the_ghostty_tell_block():
    # Inside `tell application "Ghostty"` the word `tab` is Ghostty's tab class, so `& tab &` wrote the word "tab"
    # and the dedupe never found the tab that already attaches.
    script = fleet_tab.LIST_SCRIPT
    inside = script[script.index('tell application "Ghostty"'):script.index("end tell")]
    assert not re.search(r"&\s*tab\s*&", inside)
    assert "set sep to character id 9" in script[:script.index('tell application "Ghostty"')]


def test_open_never_matches_another_sessions_attach_by_a_prefix(world, mac):
    member_cluster(world)
    mac.put("terminals.txt", "1\t1\t/dev/ttys003\n")
    mac.put("tty-ttys003", "claude attach bbbb00021\nclaude attach today-346\n")
    code, out, _ = world.run("open", "today/346")
    assert out == "opened today/346\n" and [c["kind"] for c in mac.calls()] == ["list", "open"]


def test_open_refuses_an_interactive_session_in_another_terminal_and_focuses_one_in_ghostty(world, mac):
    world.agents({"id": "dddd0004", "sessionId": "dddd0004-0000-4000-8000-000000000000", "name": "chat", "pid": 555,
                  "kind": "interactive", "status": "idle", "cwd": "/w"})
    code, _, err = world.run("open", "dddd0004")
    assert code == 1 and err == "fleet: chat is an interactive session open in another terminal (pid 555).\n"
    assert mac.calls() == []  # no tty, so no Ghostty tab can hold it
    mac.put("pid-555", "ttys004\n")
    mac.put("terminals.txt", "2\t3\t/dev/ttys004\n")
    code, out, _ = world.run("open", "dddd0004")
    assert (code, out) == (0, "focused chat\n") and mac.calls()[-1] == {"kind": "focus", "args": ["2", "3"]}


def test_open_print_and_a_computer_without_ghostty_print_the_attach_line(world, mac):
    folder, acct = member_cluster(world)
    code, out, _ = world.run("open", "today/346", "--print")
    assert code == 0 and out.strip().endswith("attach bbbb0002") and ("CLAUDE_CONFIG_DIR=%s" % acct) in out
    assert out.startswith("cd %s && " % folder) and mac.calls() == []
    world.mp.delenv("FLEET_OSASCRIPT")
    world.mp.setenv("FLEET_PLATFORM", "linux")
    code, out2, _ = world.run("open", "today/346")
    assert (code, out2) == (0, out) and mac.calls() == []


def test_open_says_not_running_with_the_resume_line_and_never_guesses_without_a_list(world, mac):
    member_cluster(world)
    world.agents()
    code, _, err = world.run("open", "today/346")
    assert code == 1 and "not running" in err and "claude --resume bbbb0002-0000-4000-8000-000000000000" in err
    world.mp.setenv("STUB_AGENTS_BROKEN", "1")
    code, _, err = world.run("open", "today/346")
    assert code == 1 and "cannot read the session list" in err
    code, _, err = world.run("open", "today-346")
    assert code == 2  # a name is never a target: it would reach `attach` as a prefix
    assert [c for c in mac.calls() if c["kind"] == "open"] == []


def test_open_reads_the_list_of_the_members_own_account(world, mac):
    acct = world.account("solo", linked=False)
    member_cluster(world, account=acct)
    code, _, err = world.run("open", "today/346")
    assert code == 1 and "not running" in err  # that account's own list does not hold it
    world.agents_for("solo", [{"id": "bbbb0002", "sessionId": "bbbb0002-0000-4000-8000-000000000000", "pid": 1,
                               "kind": "background", "state": "idle"}])
    assert world.run("open", "today/346")[0] == 0


def test_stop_stops_a_background_session_on_its_account_and_refuses_an_interactive_one(world):
    _, acct = member_cluster(world)
    code, out, _ = world.run("stop", "today/346")
    assert (code, out) == (0, "stopped today/346 (bbbb0002)\n")
    [call] = [c for c in world.calls() if c["argv"][0] == "stop"]
    assert call["argv"] == ["stop", "bbbb0002"] and call["config_dir"] == acct
    world.agents({"id": "dddd0004", "sessionId": "dddd0004-x", "name": "chat", "pid": 5, "kind": "interactive"})
    code, _, err = world.run("stop", "dddd0004")
    assert code == 1 and "interactive" in err
    assert len([c for c in world.calls() if c["argv"][0] == "stop"]) == 1


def test_sessions_lists_the_live_rows_with_their_cluster_and_member(world):
    member_cluster(world)
    world.agents({"id": "bbbb0002", "sessionId": "bbbb0002-0000-4000-8000-000000000000", "name": "today-346", "pid": 1,
                  "kind": "background", "state": "working", "cwd": "/b", "startedAt": 2},
                 {"id": "dddd0004", "sessionId": "dddd0004-x", "name": "chat", "pid": 5, "kind": "interactive",
                  "status": "idle", "cwd": "/w", "startedAt": 1})
    code, out, _ = world.run("sessions", "--json")
    rows = json.loads(out)
    keys = {"id", "sessionId", "name", "kind", "state", "where", "cwd", "cluster", "member"}
    assert code == 0 and all(keys <= set(r) for r in rows)
    assert [(r["id"], r["kind"], r["state"], r["where"], r["cluster"], r["member"]) for r in rows] == [
        ("bbbb0002", "bg", "working", "bg", "today", "346"), ("dddd0004", "cli", "idle", "terminal", None, None)]
    world.mp.setenv("STUB_AGENTS_BROKEN", "1")
    code, _, err = world.run("sessions")
    assert code == 1 and "cannot read the session list" in err


# ---------------------------------------------------------------- the CLI and the cut

RETIRED = ["tell", "ask", "answer", "ack", "wait", "thread", "notify", "inbox", "todo", "todos", "tools", "skills",
           "profiles", "history", "canary", "attach", "session", "join", "leave", "name", "ls", "forget",
           "statusline", "spawn", "respawn", "hub", "_control", "_members", "_rename-here", "_open-window",
           "_force-stop", "import", "rebuild", "describe", "reclassify", "take", "pick"]


@pytest.mark.parametrize("verb", RETIRED)
def test_no_retired_verb_parses(world, verb):
    code, out, err = world.run(verb)
    assert code == 2 and "invalid choice" in err


def test_help_lists_only_the_verbs_of_this_computer():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "fleet.py"), "--help"], capture_output=True, text=True)
    assert r.returncode == 0
    assert re.search(r"\{sessions,cluster,open,stop,tail,ui,profile,doctor,install\}", r.stdout)
    for word in ("machine", "hub", "session index", "respawn", "take"):
        assert word not in r.stdout.lower(), word


PAGE_FILES = ("ui", "fleet_page.py", os.path.join("tests", "test_fleet_ui.py"),
              os.path.join("tests", "test_fleet_hardening.py"))


def test_nothing_in_fleet_knows_another_computer_or_the_cut_parts():
    """`grep -rn "ssh\\|machines.json\\|sessions_dir\\|respawn\\|PETROS" fleet/` finds nothing outside the page
    job's files (and this test, which names them). Profiles and Skills came back on 12 December 2026 for this computer
    only: their remote verbs (`_skills`, `_skills_op`), fan-out and the question route stay out."""
    pat = re.compile(r"\bssh\b|machines\.json|sessions_dir|respawn|PETROS|\b_skills(_op)?\b|fan_out|run_remote|/api/skills/ask")
    hits = []
    for d, _, files in os.walk(ROOT):
        rel = os.path.relpath(d, ROOT)
        if rel.split(os.sep)[0] in PAGE_FILES or "__pycache__" in rel or rel.split(os.sep)[0] in (".git", ".scratch"):
            continue
        for f in files:
            path = os.path.join(rel, f)
            if path in PAGE_FILES or path == os.path.join("tests", "test_fleet_control.py"):
                continue
            try:
                text = open(os.path.join(d, f), encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            hits += ["%s: %s" % (path, m.group(0)) for m in pat.finditer(text)]
    assert hits == []


def test_no_module_reads_claudes_jobs_daemon_or_sessions_folders():
    pat = re.compile(r"""join\([^)]*["'](jobs|daemon|sessions)["']|/(jobs|daemon|sessions)/""")
    for name in os.listdir(ROOT):
        if name.endswith(".py") and name != "fleet_page.py":  # the page's /api/sessions is a route, not a folder
            assert not pat.search(open(os.path.join(ROOT, name)).read()), name
