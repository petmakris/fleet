"""Login clean-ups (fleet_cleanup.py): the suggestions, hiding and showing a server in a profile (a commit of the
profile's settings file), removing a server entry from a login with a copy kept and adding it back, the checks against
a fresh read, the folders that are not logins, and the page's POST /api/accounts/save. Every login, profile and server
here is made up, under a temp home."""
import json
import os
import stat
import sys

import pytest

import fleet_accounts as acc
import fleet_cleanup as cu
import fleet_skills as sk
from fleet_testkit import world  # noqa: F401
from test_fleet_profiles import PW, git  # noqa: F401

UI = os.path.join(os.path.dirname(os.path.abspath(cu.__file__)), "ui")

REMOVE_STUB = """#!%s
import json, os, sys
a = sys.argv[1:]
with open(os.path.join(os.environ["CU_STUB_DIR"], "calls"), "a") as f:
    f.write(json.dumps([os.environ.get("CLAUDE_CONFIG_DIR"), a]) + "\\n")
if a[:2] == ["mcp", "remove"] and os.environ.get("CU_STUB_REFUSE"):
    sys.stderr.write("refused\\n"); sys.exit(1)
if a[:2] == ["mcp", "remove"]:
    p = os.path.join(os.environ["CLAUDE_CONFIG_DIR"], ".claude.json")
    d = json.load(open(p))
    d.get("mcpServers", {}).pop(a[2], None)
    json.dump(d, open(p, "w"))
"""


def put(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(obj if isinstance(obj, str) else json.dumps(obj))


def fixture():
    with open(os.path.join(UI, "fixtures", "accounts.json")) as f:
        return json.load(f)


# ---------------------------------------------------------------- suggestions


def test_suggestions_come_from_the_data_with_a_why_and_the_keep_list_unticked():
    s = cu.suggest(fixture())
    kinds = [(x["kind"], x.get("profile") or x.get("server")) for x in s]
    assert kinds == [("hide-many", "personal"), ("remove-many", "wiki"), ("sign-in", "browser"), ("sign-in", "tracker"),
                     ("sign-in", "tracker")]
    hide = s[0]
    # tracker needs a sign-in in the profile's login but another login has it signed in: offered as a sign-in, not a hide;
    # a server already hidden in the profile is not offered again
    assert hide["items"] == [{"name": "claude.ai Boards", "keep": False}, {"name": "claude.ai Calendar", "keep": True}]
    assert hide["login"] == "~/.claude" and hide["command"] == "@main"
    assert "The unticked ones stay: you may sign in to it later." in hide["why"]
    assert s[1]["logins"] == ["~/.claude-work"] and "Add back" in s[1]["why"]
    assert s[3]["why"] == "@work has tracker signed in, so @main can have the same tools."
    for x in s:
        assert x["title"] and x["why"]


def test_a_server_on_this_computer_is_never_suggested_for_removal_or_hiding():
    d = fixture()
    d["entries"]["~/.claude-work"]["wiki"] = {"local": True}
    assert not [x for x in cu.suggest(d) if x["kind"] == "remove-many"]
    d["entries"]["~/.claude"]["claude.ai Boards"] = {"local": True}
    assert [i["name"] for i in cu.suggest(d)[0]["items"]] == ["claude.ai Calendar"]


def test_a_family_ignores_the_connector_prefix_case_and_punctuation():
    assert cu.family("claude.ai BillBox") == cu.family("billbox") == cu.family("Bill-Box")
    assert cu.family("claude.ai Mail") != cu.family("claude.ai Mail Two")


def test_extras_tie_a_profile_to_the_login_of_its_preferred_command(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    conf = {"commands": [{"name": "@main", "dir": "~/.claude"}, {"name": "@work", "dir": "~/.claude-work"}],
            "prefer": {"office": "@work", "home": "@nobody"},
            "cleanup": {"keep": {"office": {"names": ["claude.ai Cal", 3], "why": "may be needed"}, "home": ["x"]}}}
    profiles = [{"name": "office", "deniedServers": ["old"]}, {"name": "home"}]
    e = cu.extras(conf, profiles, str(tmp_path))
    assert e["profiles"] == [{"name": "office", "hidden": ["old"], "login": "~/.claude-work", "command": "@work"},
                             {"name": "home", "hidden": [], "login": "", "command": ""}]
    assert e["commands"] == {"~/.claude": "@main", "~/.claude-work": "@work"}
    assert e["keep"] == {"office": {"names": ["claude.ai Cal"], "why": "may be needed"}, "home": {"names": ["x"], "why": ""}}


# ---------------------------------------------------------------- logins and entries


def test_a_folder_nobody_signed_in_to_is_not_a_login_and_entries_keep_only_names(tmp_path):
    put(str(tmp_path / "a" / ".claude.json"), {"oauthAccount": {"accountUuid": "u"}, "mcpServers": {
        "ide": {"type": "http", "url": "http://127.0.0.1:64000/sse"}, "six": {"type": "http", "url": "http://[::1]:9/x"},
        "far": {"type": "http", "url": "https://far.example/mcp?key=s3cret"}, "tool": {"command": "npx", "args": ["t"]}}})
    put(str(tmp_path / "b" / ".claude.json"), {"mcpServers": {}})
    os.makedirs(str(tmp_path / "c"))
    assert acc.signed_in(str(tmp_path / "a")) and not acc.signed_in(str(tmp_path / "b"))
    assert acc.signed_in(str(tmp_path / "c"))  # no file yet: still a login
    e = acc.entries_of(str(tmp_path / "a"))
    assert e == {"ide": {"local": True}, "six": {"local": True}, "far": {"local": False}, "tool": {"local": False}}
    assert "s3cret" not in json.dumps(e)


# ---------------------------------------------------------------- hide and show in a profile


@pytest.fixture
def pw(world):  # noqa: F811
    from restore_glue import glue
    yield PW(world)
    glue.PROFILE_TOOLS.mcp = glue.PROFILE_TOOLS.audit = None


def test_hide_adds_denied_servers_to_the_profile_commits_and_pushes_and_show_takes_them_out(pw):
    res = cu.set_hidden(pw.cfg(), "work", ["claude.ai Boards", "tool one"], [])
    assert res["committed"] and res["pushed"], res
    js = pw.work_json()
    assert js["deniedMcpServers"] == [{"serverName": "claude.ai Boards"}, {"serverName": "tool one"}]
    assert js["permissions"] == {"deny": ["mcp__github", "mcp__unmanaged", "Bash(rm:*)"]}  # the rest stays
    assert git(pw.env, "log", "-1", "--format=%s") == "profiles: work hides claude.ai Boards, tool one"
    assert git(pw.env, "rev-parse", "HEAD") == git(pw.remote, "rev-parse", "main")
    again = cu.set_hidden(pw.cfg(), "work", ["tool one"], [])  # already there: nothing to commit
    assert not again["committed"]
    cu.set_hidden(pw.cfg(), "work", [], ["claude.ai Boards", "tool one"])
    assert "deniedMcpServers" not in pw.work_json()
    assert git(pw.env, "log", "-1", "--format=%s") == "profiles: work shows claude.ai Boards, tool one again"


def test_hide_adds_the_settings_line_when_a_standard_args_file_lacks_it(pw):
    with open(os.path.join(pw.pdir, "bare.args"), "w") as f:
        f.write("--plugin-dir ~/projects/kit\n")
    git(pw.env, "commit", "-qam", "no settings line")
    cu.set_hidden(pw.cfg(), "bare", ["x"], [])
    assert "--settings ~/projects/env-repo/claude/profiles/bare.json" in open(os.path.join(pw.pdir, "bare.args")).read()
    assert json.load(open(os.path.join(pw.pdir, "bare.json"))) == {"deniedMcpServers": [{"serverName": "x"}]}


def test_hide_is_refused_for_an_unknown_profile_or_a_broken_settings_file(pw):
    with pytest.raises(cu.CleanupError) as e:
        cu.set_hidden(pw.cfg(), "nope", ["x"], [])
    assert e.value.status == 404
    with open(os.path.join(pw.pdir, "work.json"), "w") as f:
        f.write("[1]")
    with pytest.raises(cu.CleanupError) as e:
        cu.set_hidden(pw.cfg(), "work", ["x"], [])
    assert e.value.status == 409 and "not a JSON object" in str(e.value)


# ---------------------------------------------------------------- remove and add back


class Logins:
    def __init__(self, tmp_path, monkeypatch):
        self.home = str(tmp_path / "home")
        self.fleet = str(tmp_path / "fleet")
        self.dir = os.path.join(self.home, ".claude-alt")
        put(os.path.join(self.home, ".claude", "settings.json"), {})
        put(os.path.join(self.home, ".claude", ".claude.json"), {"oauthAccount": {"accountUuid": "m"}})
        put(os.path.join(self.dir, "settings.json"), {})
        self.entry = {"type": "http", "url": "https://notes.example/mcp", "headers": {"X-Key": "s3cret"}}
        put(os.path.join(self.dir, ".claude.json"), {"oauthAccount": {"accountUuid": "a"}, "numStartups": 7,
                                                      "mcpServers": {"notes": self.entry, "other": {"command": "x"}}})
        os.chmod(os.path.join(self.dir, ".claude.json"), 0o600)
        put(os.path.join(self.home, ".claude-tool", "settings.json"), {})
        put(os.path.join(self.home, ".claude-tool", ".claude.json"), {"mcpServers": {"notes": {}}})
        self.stub_dir = str(tmp_path / "stub")
        bin_ = os.path.join(self.stub_dir, "claude")
        put(bin_, REMOVE_STUB % sys.executable)
        os.chmod(bin_, os.stat(bin_).st_mode | stat.S_IEXEC)
        monkeypatch.setenv("CU_STUB_DIR", self.stub_dir)
        monkeypatch.delenv("CU_STUB_REFUSE", raising=False)
        self.ctx = sk.Ctx(home=self.home, config_dir=os.path.join(self.home, ".claude"), claude_bin=bin_)

    def servers(self):
        return json.load(open(os.path.join(self.dir, ".claude.json"))).get("mcpServers")

    def calls(self):
        try:
            return [json.loads(l) for l in open(os.path.join(self.stub_dir, "calls"))]
        except OSError:
            return []


@pytest.fixture
def lg(tmp_path, monkeypatch):
    return Logins(tmp_path, monkeypatch)


def test_remove_keeps_a_private_copy_runs_claude_mcp_remove_and_add_back_restores_the_entry(lg):
    res = cu.remove_entry(lg.ctx, lg.fleet, "~/.claude-alt", "notes")
    assert lg.calls() == [[lg.dir, ["mcp", "remove", "notes", "-s", "user"]]]
    assert "notes" not in lg.servers()
    path = os.path.join(lg.fleet, cu.REMOVED_FILE)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    shown = cu.removed(lg.fleet)
    assert shown == [{"id": res["id"], "login": "~/.claude-alt", "name": "notes", "at": shown[0]["at"]}]
    assert "s3cret" not in json.dumps(shown)  # the page never sees the entry
    cu.add_back(lg.ctx, lg.fleet, res["id"])
    assert lg.servers()["notes"] == lg.entry
    d = json.load(open(os.path.join(lg.dir, ".claude.json")))
    assert d["numStartups"] == 7 and d["oauthAccount"] == {"accountUuid": "a"}  # the rest of the file stays
    assert stat.S_IMODE(os.stat(os.path.join(lg.dir, ".claude.json")).st_mode) == 0o600
    assert cu.removed(lg.fleet) == []


def test_remove_and_add_back_check_a_fresh_read_and_leave_nothing_half_done(lg):
    with pytest.raises(cu.CleanupError) as e:
        cu.remove_entry(lg.ctx, lg.fleet, "~/.claude-alt", "gone")
    assert e.value.status == 409 and "press Refresh" in str(e.value)
    with pytest.raises(cu.CleanupError) as e:
        cu.remove_entry(lg.ctx, lg.fleet, "~/.claude-tool", "notes")  # nobody signed in there: not a login
    assert e.value.status == 400
    os.environ["CU_STUB_REFUSE"] = "1"
    try:
        with pytest.raises(cu.CleanupError) as e:
            cu.remove_entry(lg.ctx, lg.fleet, "~/.claude-alt", "notes")
    finally:
        del os.environ["CU_STUB_REFUSE"]
    assert "refused" in str(e.value) and cu.removed(lg.fleet) == [] and "notes" in lg.servers()
    res = cu.remove_entry(lg.ctx, lg.fleet, "~/.claude-alt", "notes")
    p = os.path.join(lg.dir, ".claude.json")
    d = json.load(open(p))
    d["mcpServers"]["notes"] = {"command": "new"}  # someone added another entry by that name meanwhile
    json.dump(d, open(p, "w"))
    with pytest.raises(cu.CleanupError) as e:
        cu.add_back(lg.ctx, lg.fleet, res["id"])
    assert "already has an entry notes" in str(e.value) and lg.servers()["notes"] == {"command": "new"}
    assert len(cu.removed(lg.fleet)) == 1
    with pytest.raises(cu.CleanupError):
        cu.add_back(lg.ctx, lg.fleet, "nope")


def test_save_validates_every_change_and_reports_each_one_alone(lg, monkeypatch):
    for body in ({}, {"changes": []}, {"changes": [{"kind": "rm"}]}, {"changes": [{"kind": "hide", "profile": "p"}]},
                 {"changes": [{"kind": "remove", "login": "~/.claude-alt", "server": "a\nb"}]}):
        with pytest.raises(cu.CleanupError) as e:
            cu.save(lg.ctx, None, lg.fleet, body)
        assert e.value.status == 400, body
    res = cu.save(lg.ctx, None, lg.fleet, {"changes": [{"kind": "remove", "login": "~/.claude-alt", "server": "notes"},
                                                       {"kind": "remove", "login": "~/.claude-alt", "server": "gone"}]})
    assert [d["server"] for d in res["done"]] == ["notes"] and len(res["errors"]) == 1


def test_the_page_saves_clean_ups_only_from_itself_and_records_them_in_fixtures(tmp_path, monkeypatch):
    import shutil
    import threading
    import urllib.error
    import urllib.request
    import fleet_page
    fix = tmp_path / "fixtures"
    shutil.copytree(os.path.join(UI, "fixtures"), fix)
    (tmp_path / "h").mkdir(mode=0o700)
    monkeypatch.setenv("FLEET_HOME", str(tmp_path / "h"))
    monkeypatch.setenv("FLEET_SHARED_TOKEN_FILE", str(tmp_path / "no-shared-token"))
    monkeypatch.setenv("FLEET_PAGE_FIXTURES", str(fix))
    srv = fleet_page.make_server(port=0)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    tok = srv.fleet_token
    try:
        def call(path, body=None, origin=True):
            h = {"Authorization": "Bearer " + tok, "Host": "127.0.0.1:%d" % port, "Content-Type": "application/json"}
            if origin:
                h["Origin"] = "http://127.0.0.1:%d" % port
            req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), headers=h,
                                         data=json.dumps(body).encode() if body is not None else None)
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read() or b"{}")
        code, data = call("/api/accounts")
        assert code == 200 and [s["kind"] for s in data["suggestions"]][:2] == ["hide-many", "remove-many"]
        body = {"changes": [{"kind": "hide", "profile": "personal", "server": "claude.ai Boards"}]}
        assert call("/api/accounts/save", body, origin=False)[0] == 403
        code, data = call("/api/accounts/save", body)
        assert code == 200 and data["errors"] == []
        assert json.load(open(str(fix / "writes.json")))[-1] == {"/api/accounts/save": body}
    finally:
        srv.shutdown()
        srv.server_close()
