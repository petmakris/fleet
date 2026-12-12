"""Accounts side by side (fleet_accounts.py): the parsing of `claude mcp list`, deny rules, the rows and their
`differs`, a read of made-up accounts through a stub `claude`, and the page's GET /api/accounts. Every account,
plugin and server here is made up."""
import json
import os
import stat
import sys

import fleet_accounts as acc
import fleet_skills as sk

MCP_OUT = """Checking MCP server health…

claude.ai Mail: https://mail.example/mcp - ✔ Connected
tracker: https://tracker.example/mcp?key=s3cret (HTTP) - ! Needs authentication
wiki: npx wiki-server --token=abc - ✘ Failed to connect
odd: npx odd - ! Something else
"""

STUB = """#!%s
import json, os, sys
a = sys.argv[1:]
acct = os.path.basename(os.environ.get("CLAUDE_CONFIG_DIR", ""))
data = json.load(open(os.path.join(os.environ["ACC_STUB_DIR"], "answers.json")))
if a[:3] == ["plugin", "list", "--json"]:
    print(json.dumps(data["plugins"].get(acct, [])))
elif a[:2] == ["mcp", "list"]:
    if acct in data.get("broken", []):
        sys.exit(1)
    sys.stdout.write(data["mcp"].get(acct, ""))
"""


def put(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(obj if isinstance(obj, str) else json.dumps(obj))


def test_mcp_list_keeps_only_a_name_and_a_status_never_the_command_or_address():
    got = acc.parse_mcp_list(MCP_OUT)
    assert got == {"claude_ai_Mail": ("claude.ai Mail", "connected"), "tracker": ("tracker", "needs sign-in"),
                   "wiki": ("wiki", "failed"), "odd": ("odd", "warning")}
    assert "s3cret" not in json.dumps(got) and "token" not in json.dumps(got)


def test_a_display_name_and_a_deny_rule_meet_on_one_key(tmp_path):
    assert acc.server_key("claude.ai Mail") == "claude_ai_Mail"
    put(str(tmp_path / "settings.json"), {"deniedMcpServers": [{"serverName": "claude.ai Chat"}],
                                          "permissions": {"deny": ["mcp__tracker", "mcp__wiki__search", "Bash(rm:*)"]}})
    assert acc.denied_of(str(tmp_path / "settings.json")) == {"claude_ai_Chat": "claude.ai Chat", "tracker": "tracker"}
    assert acc.denied_of(str(tmp_path / "missing.json")) == {}


def test_rows_say_what_each_account_has_and_mark_the_ones_that_differ():
    cfgs = [{"name": "a", "shared": ["a2"], "bad": ""}, {"name": "b", "shared": [], "bad": ""}]
    d = acc.build(cfgs, {"a": {"x@m": True, "y@m": False}, "b": {"x@m": True}},
                  {"a": {"mail": ("Mail", "connected")}, "b": None}, {"a": {}, "b": {"chat": "chat"}},
                  [{"t": "x", "on": {"a": True, "b": False}, "c": [{"t": "s", "q": "x:s", "mode": {"a": "typed", "b": "on"}}]}])
    rows = {(r["group"], r["id"]): r for r in d["rows"]}
    assert rows[("plugin", "x@m")]["cells"] == {"a": "on", "b": "on"} and not rows[("plugin", "x@m")]["differs"]
    assert rows[("plugin", "y@m")]["cells"] == {"a": "off", "b": "not installed"} and rows[("plugin", "y@m")]["differs"]
    assert rows[("mcp", "mail")]["cells"] == {"a": "connected", "b": "unknown"}
    assert rows[("mcp", "chat")]["cells"] == {"a": "absent", "b": "denied"}
    assert rows[("skill", "x|s")]["cells"] == {"a": "typed only", "b": "off"}
    assert d["accounts"][0] == {"name": "a", "shared": ["a2"], "bad": ""}
    assert d["differ"] == sum(r["differs"] for r in d["rows"]) == 4
    assert any("b: its MCP servers could not be read" in n for n in d["notes"])


def test_compare_reads_every_account_through_claude_with_its_config_dir(tmp_path, monkeypatch):
    home = tmp_path / "home"
    for n in (".claude", ".claude-work", ".claude-spare"):
        put(str(home / n / "settings.json"), {})
    put(str(home / ".claude-work" / "settings.json"), {"deniedMcpServers": [{"serverName": "claude.ai Mail"}]})
    os.makedirs(str(home / ".claude-twin"))
    os.symlink(str(home / ".claude" / "settings.json"), str(home / ".claude-twin" / "settings.json"))
    stub_dir = tmp_path / "stub"
    put(str(stub_dir / "answers.json"), {
        "plugins": {".claude": [{"id": "notes@m", "enabled": True}], ".claude-work": [{"id": "notes@m", "enabled": False}],
                    ".claude-twin": [{"id": "notes@m", "enabled": True}]},
        "mcp": {".claude": "claude.ai Mail: https://x - ✔ Connected\n", ".claude-work": "claude.ai Mail: https://x - ✔ Connected\n",
                ".claude-twin": "claude.ai Mail: https://x - ! Needs authentication\n"},
        "broken": [".claude-spare"]})
    bin_ = stub_dir / "claude"
    put(str(bin_), STUB % sys.executable)
    bin_.chmod(bin_.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("ACC_STUB_DIR", str(stub_dir))
    ctx = sk.Ctx(home=str(home), config_dir=str(home / ".claude"), claude_bin=str(bin_))
    d = acc.compare(ctx, skills_env={"sources": []})
    names = [a["name"] for a in d["accounts"]]
    # a dir that shares its settings.json is still its own login, so its own column, marked as sharing
    assert names == ["~/.claude", "~/.claude-twin", "~/.claude-spare", "~/.claude-work"]
    assert d["accounts"][0]["shared"] == ["~/.claude-twin"]
    assert d["accounts"][1]["shared"] == ["~/.claude"]
    rows = {(r["group"], r["id"]): r["cells"] for r in d["rows"]}
    assert rows[("plugin", "notes@m")] == {"~/.claude": "on", "~/.claude-twin": "on", "~/.claude-spare": "not installed",
                                          "~/.claude-work": "off"}
    assert rows[("mcp", "claude_ai_Mail")] == {"~/.claude": "connected", "~/.claude-twin": "needs sign-in",
                                               "~/.claude-spare": "unknown", "~/.claude-work": "denied"}
    assert any("~/.claude-spare: its MCP servers could not be read" in n for n in d["notes"])


def test_two_user_config_files_of_the_default_account_are_named(tmp_path):
    home = tmp_path / "home"
    put(str(home / ".claude" / ".claude.json"), {})
    ctx = sk.Ctx(home=str(home))
    assert acc.two_user_files(ctx) == []
    put(str(home / ".claude.json"), {})
    assert "two user config files" in acc.two_user_files(ctx)[0]


def test_the_page_answers_accounts_from_its_fixture(tmp_path, monkeypatch):
    import shutil
    import threading
    import urllib.error
    import urllib.request
    import fleet_page
    ui = os.path.join(os.path.dirname(os.path.abspath(acc.__file__)), "ui")
    fix = tmp_path / "fixtures"
    shutil.copytree(os.path.join(ui, "fixtures"), fix)
    (tmp_path / "h").mkdir(mode=0o700)
    monkeypatch.setenv("FLEET_HOME", str(tmp_path / "h"))
    monkeypatch.setenv("FLEET_SHARED_TOKEN_FILE", str(tmp_path / "no-shared-token"))
    monkeypatch.setenv("FLEET_PAGE_FIXTURES", str(fix))
    srv = fleet_page.make_server(port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request("http://127.0.0.1:%d/api/accounts" % srv.server_address[1],
                                     headers={"Authorization": "Bearer " + srv.fleet_token})
        data = json.loads(urllib.request.urlopen(req, timeout=10).read())
        assert {"accounts", "rows", "notes", "differ"} <= set(data)
        assert {r["group"] for r in data["rows"]} == {"plugin", "mcp", "skill"}
        noauth = urllib.request.Request("http://127.0.0.1:%d/api/accounts" % srv.server_address[1])
        try:
            urllib.request.urlopen(noauth, timeout=10)
            assert False, "answered without the token"
        except urllib.error.HTTPError as e:
            assert e.code in (401, 403)
    finally:
        srv.shutdown()
        srv.server_close()
