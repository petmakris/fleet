"""The watcher: the Stop hook's facts files and `fleet cluster show`, from fixture transcripts."""
import json
import os
import subprocess
import sys
import time

from fleet_testkit import (ROOT, fleet, prompt, received, said, sent_ok, tool_result, tool_use, wait_for,  # noqa: F401
                           world, write_transcript)

import fleet_cluster as fc  # noqa: E402
import fleet_watch as fw  # noqa: E402

T0 = 1796800000.0


def cluster(world, name="today"):
    """A recorded cluster of a manager and two members (346, 380), all listed as done."""
    a, b, c = world.folder("a"), world.folder("b"), world.folder("c")
    members = []
    for short, role, folder, sid in (("manager", "manager", a, "aaaa0001"), ("346", "member", b, "bbbb0002"),
                                     ("380", "member", c, "cccc0003")):
        members.append({"short": short, "role": role, "folder": folder, "account": os.path.join(world.home, ".claude"),
                        "task": "t", "sessionId": sid + "-0000-4000-8000-000000000000", "id": sid, "started_at": T0})
    fc.save({"name": name, "permission_mode": "auto", "members": members})
    world.agents(*[{"id": m["id"], "sessionId": m["sessionId"], "name": "%s-%s" % (name, m["short"]), "pid": 7,
                    "kind": "background", "state": "done", "status": "idle", "cwd": m["folder"]} for m in members])
    return fc.load(name)


def transcript(world, sid):
    return os.path.join(world.home, ".claude", "projects", "-w", sid + ".jsonl")


def hook(world, sid, event="Stop", transcript_path=None, sock=None, foreground=True):
    env = dict(os.environ, FLEET_HOOK_FOREGROUND="1" if foreground else "0")
    env.pop("CLAUDE_CODE_MESSAGING_SOCKET", None)
    if sock:
        env["CLAUDE_CODE_MESSAGING_SOCKET"] = sock
    payload = {"hook_event_name": event, "session_id": sid, "transcript_path": transcript_path}
    return subprocess.run(["sh", os.path.join(ROOT, "hooks", "watch.sh")], input=json.dumps(payload),
                          capture_output=True, text=True, env=env, timeout=30)


def tree(path):
    out = []
    for d, _, files in os.walk(path):
        out += [os.path.join(d, f) for f in files]
    return sorted(out)


def test_the_hook_writes_nothing_for_a_session_that_is_no_member(world):
    cluster(world)
    before = tree(world.fleet_home)
    r = hook(world, "ffff9999-0000-4000-8000-000000000000", transcript_path="/nonexistent.jsonl")
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    assert tree(world.fleet_home) == before


def test_a_facts_file_holds_paths_branch_and_times_but_no_prompt_or_answer_text(world):
    rec = cluster(world)
    m = rec["members"][1]
    path = write_transcript(transcript(world, m["sessionId"]), [
        prompt("SECRET-PROMPT please fix the totals", T0),
        tool_use("t1", "Edit", T0 + 10, "abc-346-totals", file_path=os.path.join(m["folder"], "x.py"),
                 old_string="SECRET-OLD", new_string="SECRET-NEW"),
        tool_result("t1", T0 + 11, "SECRET-RESULT", "abc-346-totals"),
        *sent_ok("t2", "today-manager", T0 + 20, "abc-346-totals"),
        said("SECRET-ANSWER the totals are fixed", T0 + 30, "abc-346-totals"),
    ])
    r = hook(world, m["sessionId"], transcript_path=path, sock="/run/member.sock")
    assert r.returncode == 0
    raw = open(fw.facts_path("today", "346")).read()
    assert "SECRET" not in raw and "report" not in raw and "please" not in raw
    facts = json.loads(raw)
    assert facts["files"] == {os.path.realpath(os.path.join(m["folder"], "x.py")): T0 + 10}
    assert facts["branch"] == "abc-346-totals" and facts["sent"] == {"today-manager": T0 + 20}
    assert facts["answered_at"] == T0 + 30 and facts["offset"] == os.path.getsize(path)
    assert "socket" not in facts  # only the manager's inbox is noted
    assert oct(os.stat(fw.facts_path("today", "346")).st_mode & 0o777) == "0o600"


def test_the_managers_hook_notes_its_socket_and_reads_only_what_the_transcript_gained(world):
    rec = cluster(world)
    m = rec["members"][0]
    path = write_transcript(transcript(world, m["sessionId"]), [*sent_ok("s1", "today-346", T0)])
    hook(world, m["sessionId"], transcript_path=path, sock="/run/mgr.sock")
    f1 = fw.read_facts("today", "manager")
    assert f1["socket"] == "/run/mgr.sock" and f1["sent"] == {"today-346": T0}
    write_transcript(path, [*sent_ok("s2", "today-380", T0 + 50)], append=True)
    hook(world, m["sessionId"], event="SessionEnd", transcript_path=path, sock="/run/mgr.sock")
    f2 = fw.read_facts("today", "manager")
    assert f2["sent"] == {"today-346": T0, "today-380": T0 + 50} and f2["last_event"] == "end"


def test_the_hook_child_runs_detached_and_the_hook_returns_at_once(world):
    rec = cluster(world)
    m = rec["members"][1]
    path = write_transcript(transcript(world, m["sessionId"]), [said("done", T0)])
    r = hook(world, m["sessionId"], transcript_path=path, foreground=False)
    assert r.returncode == 0
    assert wait_for(lambda: fw.read_facts("today", "346") is not None)


def test_overlap_and_owes_are_computed_from_two_member_transcripts_and_the_managers(world):
    rec = cluster(world)
    mgr, a, b = rec["members"]
    shared = os.path.join(world.folder("repo"), "Service.java")
    # the manager asked 346 at T0+100 and 380 at T0+100; 380 reported after, 346 only before
    write_transcript(transcript(world, mgr["sessionId"]), [*sent_ok("m1", "today-346", T0 + 100),
                                                           *sent_ok("m2", "today-380", T0 + 100)])
    write_transcript(transcript(world, a["sessionId"]), [
        tool_use("e1", "Edit", T0 + 10, "ABC-346-fix", file_path=shared),
        *sent_ok("r1", "today-manager", T0 + 50, "ABC-346-fix")])
    write_transcript(transcript(world, b["sessionId"]), [
        tool_use("e2", "Write", T0 + 20, "ABC-346-other", file_path=shared),
        received("today-manager", "please report", T0 + 100, "ABC-346-other"),
        *sent_ok("r2", "uds:/run/mgr.sock", T0 + 150, "ABC-346-other")])
    for m, sock in ((mgr, "/run/mgr.sock"), (a, None), (b, None)):
        hook(world, m["sessionId"], transcript_path=transcript(world, m["sessionId"]), sock=sock)
    c = fw.show("today")
    rows = {r["short"]: r for r in c["members"]}
    assert rows["346"]["asked_at"] == T0 + 100 and rows["346"]["reported_at"] == T0 + 50 and rows["346"]["owes"]
    # 380 replied to the manager's socket address, as Claude does when it answers a message (gate G4)
    assert rows["380"]["asked_at"] == T0 + 100 and rows["380"]["reported_at"] == T0 + 150 and not rows["380"]["owes"]
    assert rows["manager"]["owes"] is False and rows["manager"]["asked_at"] is None
    assert rows["346"]["ticket"] == "ABC-346" and rows["380"]["ticket"] == "ABC-346"  # from the branch
    kinds = sorted((o["kind"], tuple(o["members"])) for o in c["overlaps"])
    assert kinds == [("file", ("346", "380")), ("ticket", ("346", "380"))]
    f = next(o for o in c["overlaps"] if o["kind"] == "file")
    assert f["path"] == os.path.realpath(shared) and f["what"] == "346 and 380 both edited %s." % os.path.realpath(shared)


def test_show_reads_a_working_members_new_lines_on_the_spot_without_saving_them(world):
    rec = cluster(world)
    m = rec["members"][1]
    path = write_transcript(transcript(world, m["sessionId"]), [said("first", T0)])
    hook(world, m["sessionId"], transcript_path=path)
    saved = open(fw.facts_path("today", "346")).read()
    write_transcript(path, [tool_use("e1", "Edit", T0 + 60, file_path="/w/new.py")], append=True)
    world.agents(*[dict(e, state="working") if e["id"] == "bbbb0002" else e
                   for e in json.load(open(os.path.join(world.stub_dir, "agents.json")))])
    row = next(r for r in fw.show("today")["members"] if r["short"] == "346")
    assert row["state"] == "working" and [f["path"] for f in row["files"]] == ["/w/new.py"]
    assert row["doing"] == "Edit /w/new.py" and row["quiet_min"] is not None and row["quiet_since"]
    assert open(fw.facts_path("today", "346")).read() == saved  # only the member's own hook writes its facts


def test_show_states_and_doing_now_and_the_managers_answer_after_a_brief(world):
    rec = cluster(world)
    mgr = rec["members"][0]
    world.agents({"id": "aaaa0001", "sessionId": mgr["sessionId"], "pid": 7, "kind": "background", "state": "blocked"},
                 {"id": "bbbb0002", "sessionId": rec["members"][1]["sessionId"], "pid": 7, "kind": "background",
                  "state": "failed"})
    now = time.time()
    write_transcript(transcript(world, mgr["sessionId"]), [said("Old answer.", now - 100),
                                                           said("Everyone is on track.\nDetails follow.", now - 5)])
    os.makedirs(fc.facts_dir("today"), exist_ok=True)
    json.dump({"at": now - 50}, open(fc.brief_path("today"), "w"))
    c = fw.show("today")
    assert [r["state"] for r in c["members"]] == ["waiting", "failed", "gone"]
    assert c["members"][0]["doing"] == "Everyone is on track."
    assert c["answer"]["text"].startswith("Everyone is on track.") and abs(c["answer"]["at"] - (now - 5)) < 1
    assert c["briefed_at"] == now - 50
    json.dump({"at": now}, open(fc.brief_path("today"), "w"))
    assert fw.show("today")["answer"] is None  # no answer yet after the newest brief


def test_show_says_unknown_when_the_session_list_does_not_answer(world):
    cluster(world)
    world.mp.setenv("STUB_AGENTS_BROKEN", "1")
    c = fw.show("today")
    assert {r["state"] for r in c["members"]} == {"unknown"} and c["list_answered"] is False


def test_tail_prints_the_last_turns_of_a_member(world):
    rec = cluster(world)
    m = rec["members"][1]
    write_transcript(transcript(world, m["sessionId"]), [prompt("one", T0), said("first answer", T0 + 1),
                                                         prompt("two", T0 + 2), said("second answer", T0 + 3)])
    code, out, err = world.run("tail", "today/346", "--turns", "1", "--json")
    assert code == 0, err
    assert [(t["role"], t["text"]) for t in json.loads(out)["turns"]] == [("user", "two"), ("assistant", "second answer")]


def test_the_watcher_reads_a_large_transcript_in_well_under_the_hooks_timeout(world):
    """Gate G7 in small: 20,000 records (about 8 MB) are read from offset 0 in under the hook's 5 s."""
    rec = cluster(world)
    m = rec["members"][1]
    recs = []
    for i in range(10000):
        recs.append(tool_use("t%d" % i, "Edit", T0 + i, file_path="/w/f%d.py" % (i % 50), old_string="x" * 300))
        recs.append(tool_result("t%d" % i, T0 + i, "y" * 100))
    path = write_transcript(transcript(world, m["sessionId"]), recs)
    t = time.time()
    fw.update(rec, m, transcript=path)
    assert time.time() - t < 5
    assert len(fw.read_facts("today", "346")["files"]) == 50
