"""fleet cluster: start, add, list, brief and end, with the fake `claude` of fleet_testkit."""
import json
import os

from fleet_testkit import fleet, wait_for, world  # noqa: F401

import fleet_cluster as fc  # noqa: E402
import fleet_watch as fw  # noqa: E402


def spec(world, name="today", mode="auto", **over):
    a = world.folder("a")
    b = world.folder("b")
    acct = world.account("side", trusted=[b])
    world.trust_default(a)
    s = {"name": name, "permission_mode": mode, "members": [
        {"short": "346", "folder": b, "account": acct, "ticket": "ABC-346", "task": "Fix the totals."},
        {"short": "manager", "role": "manager", "folder": a, "task": "Steer the others."}]}
    s.update(over)
    return s


def start(world, s):
    path = os.path.join(world.base, "spec.json")
    json.dump(s, open(path, "w"))
    return world.run("cluster", "start", path)


def test_start_runs_each_member_in_its_folder_on_its_account_with_the_settings_manager_first(world):
    world.mp.setenv("STUB_BG_IDS", "aaaa0001,bbbb0002")
    s = spec(world)
    code, out, err = start(world, s)
    assert (code, err) == (0, "")
    assert out.splitlines() == ["manager aaaa0001 working", "346 bbbb0002 working"]
    calls = [c for c in world.calls() if "--bg" in c["argv"]]
    assert [c["argv"][c["argv"].index("--name") + 1] for c in calls] == ["today-manager", "today-346"]
    mgr, mem = calls
    assert mgr["cwd"] == os.path.realpath(s["members"][1]["folder"]) and mgr["config_dir"] is None  # the default account
    assert mem["cwd"] == os.path.realpath(s["members"][0]["folder"]) and mem["config_dir"] == s["members"][0]["account"]
    for c in calls:
        a = c["argv"]
        assert a[a.index("--permission-mode") + 1] == "auto"
        settings = json.loads(a[a.index("--settings") + 1])
        assert settings["worktree"] == {"bgIsolation": "none"} and settings["crossSessionInbound"] == "accept"
        assert settings["env"]["FLEET_HOME"] == world.fleet_home
    assert calls[1]["argv"][-1].startswith("You are today-346, a member of the fleet cluster today")
    assert "Report to today-manager with SendMessage." in calls[1]["argv"][-1]
    assert calls[1]["argv"][-1].endswith("Fix the totals.")
    rec = fc.load("today")
    assert [(m["short"], m["id"], m["sessionId"][:8]) for m in rec["members"]] == [
        ("manager", "aaaa0001", "aaaa0001"), ("346", "bbbb0002", "bbbb0002")]
    assert rec["members"][1]["ticket"] == "ABC-346" and rec["members"][1]["started_at"]
    assert oct(os.stat(fc.record_path("today")).st_mode & 0o777) == "0o600"


def test_start_refuses_a_bad_spec_before_starting_anything(world):
    cases = []
    s = spec(world)
    start(world, s)
    cases.append((spec(world), "already exists"))
    s2 = spec(world, name="dup")
    s2["members"].append(dict(s2["members"][0]))
    cases.append((s2, "used twice"))
    s3 = spec(world, name="untrusted")
    s3["members"][0]["folder"] = world.folder("nobody-trusts-me")
    cases.append((s3, "does not trust"))
    s4 = spec(world, name="hold")
    held = world.folder("held")
    world.trust_default(world.folder("a"), held)
    s4["members"][1]["folder"] = held
    os.makedirs(os.path.join(held, ".claude"))
    json.dump({"crossSessionInbound": "hold"}, open(os.path.join(held, ".claude", "settings.json"), "w"))
    cases.append((s4, "crossSessionInbound"))
    before = len(world.calls())
    for bad, words in cases:
        code, out, err = start(world, bad)
        assert code == 1 and words in err, (bad["name"], err)
    s5 = spec(world, name="twomgr")
    s5["members"][0]["role"] = "manager"
    code, _, err = start(world, s5)
    assert code == 2 and "exactly one" in err
    assert len(world.calls()) == before  # nothing was started


def test_start_refuses_a_name_a_live_session_already_has(world):
    world.agents({"id": "11112222", "sessionId": "11112222-x", "name": "today-346", "kind": "interactive", "pid": 1,
                  "status": "idle"})
    code, _, err = start(world, spec(world))
    assert code == 1 and "already named today-346" in err
    assert fc.load("today") is None


def test_add_starts_one_more_member_and_end_stops_removes_and_files_the_record(world):
    world.mp.setenv("STUB_BG_IDS", "aaaa0001,bbbb0002,cccc0003")
    start(world, spec(world))
    c = world.folder("c")
    world.trust_default(c, world.folder("a"))
    code, out, err = world.run("cluster", "add", "today", "380", "--folder", c, "--task", "Look at 380.")
    assert (code, out, err) == (0, "380 cccc0003 started\n", "")
    assert [m["short"] for m in fc.load("today")["members"]] == ["manager", "346", "380"]
    os.makedirs(fc.facts_dir("today"), exist_ok=True)
    code, out, err = world.run("cluster", "end", "today", "--rm")
    assert code == 0 and out.splitlines() == ["manager aaaa0001 stopped, removed", "346 bbbb0002 stopped, removed",
                                              "380 cccc0003 stopped, removed"]
    assert [c["argv"][:2] for c in world.calls() if c["argv"][0] in ("stop", "rm")] == [
        ["stop", "aaaa0001"], ["rm", "aaaa0001"], ["stop", "bbbb0002"], ["rm", "bbbb0002"], ["stop", "cccc0003"],
        ["rm", "cccc0003"]]
    side = [c for c in world.calls() if c["argv"][:2] == ["stop", "bbbb0002"]][0]
    assert side["config_dir"].endswith(".claude-side")  # each member's own account
    assert fc.load("today") is None and fc.names() == []
    assert sorted(os.listdir(os.path.join(fc.clusters_dir(), "ended")))[0].startswith("today-")


def test_brief_writes_one_line_to_the_managers_inbox_noted_by_its_hook(world):
    world.mp.setenv("STUB_BG_IDS", "aaaa0001,bbbb0002")
    start(world, spec(world))
    code, _, err = world.run("cluster", "brief", "today", "hello")
    assert code == 1 and "inbox is not known" in err
    inbox = world.session("mgr")
    rec = fc.load("today")
    fw.update(rec, fc.manager_of(rec), socket=inbox.sock_path)
    code, out, err = world.run("cluster", "brief", "today", "please", "<check> 346")
    assert (code, out, err) == (0, "sent to manager (busy)\n", "")
    assert wait_for(lambda: inbox.messages())
    body = inbox.messages()[0]["message"]["content"]
    assert 'from-name="fleet"' in body and "please &lt;check&gt; 346" in body
    assert fc.last_brief("today")


def test_list_counts_members_by_state(world):
    world.mp.setenv("STUB_BG_IDS", "aaaa0001,bbbb0002")
    start(world, spec(world))
    world.run("stop", "today/346")
    code, out, _ = world.run("cluster", "list", "--json")
    assert code == 0 and json.loads(out) == [{"name": "today", "members": 2, "states": {"working": 1, "gone": 1}}]


def test_the_default_account_runs_with_config_dir_unset_and_another_with_it_set():
    """With CLAUDE_CONFIG_DIR=~/.claude Claude reads ~/.claude/.claude.json, not ~/.claude.json (gate G1)."""
    home = os.path.expanduser("~")
    assert "CLAUDE_CONFIG_DIR" not in fc.account_env(os.path.join(home, ".claude"), {"CLAUDE_CONFIG_DIR": "/x"})
    assert fc.account_env("~/.claude-side", {})["CLAUDE_CONFIG_DIR"] == os.path.join(home, ".claude-side")
    assert fc.account_label("~/.claude-side") == "side" and fc.account_label(None) == "default"
