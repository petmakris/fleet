"""The joined answer of fleet_start.py: what every start command and profile gives, the grouping of one tool's
forms, and the words for a missing tool. Every command, login, profile, folder and tool here is made up."""
import fleet_start as st

HOME = "/home/me"
CONF = {"default_dirs": ["~/kit/skills"],
        "commands": [{"name": "@main", "dir": "~/.claude", "about": "The main login.", "adds": []},
                     {"name": "@work", "dir": "~/.claude-work", "about": "The work login.", "adds": ["~/kit/work-skills"]},
                     {"name": "@work", "dir": "~/.claude-twice"}, {"name": "", "dir": "~/.x"}, "broken"],
        "jobs": ["@main", "@nobody"], "job_profile": "job"}
PROFILES = [
    {"name": "home", "repo": "~/kit", "pluginDirs": ["~/kit/skills"], "denied": ["mcp__claude_ai_Calendar", "Bash(rm:*)"],
     "disabledPlugins": ["chat@market"], "enabledPlugins": [], "deniedServers": [], "claudeAiOff": False, "mcpServers": []},
    {"name": "job", "repo": "~/kit", "pluginDirs": ["~/kit/skills"], "denied": [], "disabledPlugins": [],
     "enabledPlugins": [], "deniedServers": ["browser-b", "notes"], "claudeAiOff": True, "mcpServers": []},
    {"name": "office", "repo": "~/kit", "pluginDirs": ["~/kit/skills", "~/kit/work-skills"], "denied": [],
     "disabledPlugins": [], "enabledPlugins": ["chat@market"], "deniedServers": [], "claudeAiOff": False,
     "mcpServers": ["rules"]},
]
FOLDERS = [
    {"path": HOME + "/a", "display": "~/a", "sessions": 9, "lastUsed": 1.0, "source": {"kind": "here", "profile": "home", "from": None, "content": None}},
    {"path": HOME + "/a/b", "display": "~/a/b", "sessions": 2, "lastUsed": 1.0, "source": {"kind": "inherited", "profile": "home", "from": "~/a", "content": None}},
    {"path": HOME + "/c", "display": "~/c", "sessions": 1, "lastUsed": 1.0, "source": {"kind": "none", "profile": None, "from": None, "content": None}},
]
PDATA = {"configured": True, "home": HOME, "profiles": PROFILES, "folders": FOLDERS, "toolsError": None,
         "tools": [{"id": "~/kit/skills", "kind": "pluginDir", "label": "your skills", "locked": True}]}


def row(group, rid, label, main, work, spare="absent", sub=""):
    return {"group": group, "id": rid, "label": label, "sub": sub, "differs": True,
            "cells": {"~/.claude": main, "~/.claude-work": work, "~/.claude-spare": spare}}


ACCOUNTS = {"accounts": [{"name": "~/.claude"}, {"name": "~/.claude-work"}, {"name": "~/.claude-spare"}], "notes": [],
            "rows": [
                row("plugin", "chat@market", "chat", "off", "off", "not installed"),
                row("plugin", "draw@market", "draw", "on", "not installed", "not installed"),
                row("plugin", "inner@builtin", "inner", "on", "on", "on", sub="builtin"),
                row("plugin", "lint@market", "lint", "off", "off", "not installed"),
                row("mcp", "notes", "notes", "absent", "needs sign-in"),
                row("mcp", "notes-next", "notes-next", "failed", "absent"),
                row("mcp", "claude_ai_Notes", "claude.ai Notes", "connected", "absent"),
                row("mcp", "claude_ai_Calendar", "claude.ai Calendar", "connected", "connected"),
                row("mcp", "claude_ai_Chat", "claude.ai Chat", "denied", "denied"),
                row("mcp", "browser-a", "browser-a", "connected", "connected"),
                row("mcp", "browser-b", "browser-b", "connected", "absent"),
                row("mcp", "claude_ai_Sheet_Maker", "claude.ai Sheet Maker", "absent", "needs sign-in"),
            ]}
SOURCES = [{"path": "~/kit/skills", "pid": "x@inline", "c": [{"k": "skill"}, {"k": "skill"}, {"k": "file"}]},
           {"path": "~/.claude/plugins/draw", "pid": "draw@market", "c": [{"k": "skill"}]},
           {"path": "~/kit/work-skills", "pid": "w@inline", "c": [{"k": "skill"}]}]


def answer():
    return st.build(CONF, PDATA, ACCOUNTS, SOURCES)


def tool(a, label):
    return next(t for t in a["tools"] if t["label"] == label)


def cell(a, command, profile, label):
    return a["results"][command][profile][tool(a, label)["id"]]


def test_the_commands_come_from_the_config_and_a_login_without_one_is_named():
    a = answer()
    assert [(c["name"], c["dir"], c["job"], c["adds"]) for c in a["commands"]] == [
        ("@main", "~/.claude", True, []), ("@work", "~/.claude-work", False, ["work-skills"])]
    assert a["noCommand"] == ["~/.claude-spare"] and a["jobProfile"] == "job" and a["hasCommands"]


def test_one_tool_has_one_row_with_its_forms():
    a = answer()
    notes = tool(a, "Notes")
    assert [(f["kind"], f["via"]) for f in notes["forms"]] == [
        ("server", "the local server notes"), ("server", "the local server notes-next"), ("connector", "claude.ai")]
    assert not notes["each"]
    chat = tool(a, "Chat")
    assert [f["kind"] for f in chat["forms"]] == ["plugin", "connector"]
    browser = tool(a, "Browser")
    assert browser["each"] and [f["variant"] for f in browser["forms"]] == ["a", "b"]
    assert tool(a, "Sheet Maker")["forms"][0]["via"] == "claude.ai" and tool(a, "Calendar")
    assert not any(t["label"] == "inner" for t in a["tools"])  # a built-in plugin is never listed


def test_a_folder_without_a_profile_gets_what_the_login_has_and_the_default_plugin_folder():
    a = answer()
    assert cell(a, "@main", "", "your skills")["on"] and cell(a, "@main", "", "draw")["on"]
    assert cell(a, "@main", "", "Calendar")["on"]
    assert cell(a, "@main", "", "Notes")["forms"] == {"mcp:notes": "no-login", "mcp:notes-next": "down", "mcp:claude_ai_Notes": "on"}
    assert cell(a, "@work", "", "Notes") == {"on": False, "forms": {"mcp:notes": "sign-in", "mcp:notes-next": "no-login", "mcp:claude_ai_Notes": "no-login"}}


def test_a_start_command_adds_its_plugin_folders_in_every_folder_but_not_to_a_job():
    a = answer()
    assert cell(a, "@work", "home", "work-skills")["on"] and cell(a, "@work", "", "work-skills")["on"]
    assert cell(a, "@main", "home", "work-skills")["forms"] == {"dir:~/kit/work-skills": "not-added"}
    assert cell(a, "@main", "office", "work-skills")["on"]
    assert "job" not in a["results"]["@work"]  # only the commands named in jobs run background jobs
    assert not cell(a, "@main", "job", "work-skills")["on"]


def test_a_profile_turns_tools_off_and_on_and_adds_servers():
    a = answer()
    assert cell(a, "@main", "home", "Calendar")["forms"] == {"mcp:claude_ai_Calendar": "off-profile"}
    assert cell(a, "@main", "home", "Chat")["forms"]["plugin:chat@market"] == "off-profile"
    # installed but switched off in the login: a profile that turns it on makes it available
    assert cell(a, "@main", "", "Chat")["forms"] == {"plugin:chat@market": "login-off", "mcp:claude_ai_Chat": "login-off"}
    assert cell(a, "@main", "office", "Chat")["on"] and tool(a, "Chat")["reachable"]
    assert cell(a, "@main", "office", "rules")["on"]
    assert cell(a, "@main", "home", "rules")["forms"] == {"mcp:rules": "not-added"}


def test_the_job_profile_reads_denied_servers_and_the_switch_for_every_connector():
    a = answer()
    job = a["results"]["@main"]["job"]
    assert job[tool(a, "Notes")["id"]]["forms"]["mcp:claude_ai_Notes"] == "off-profile"
    assert job[tool(a, "Calendar")["id"]]["forms"] == {"mcp:claude_ai_Calendar": "off-profile"}
    assert job[tool(a, "Browser")["id"]] == {"on": True, "forms": {"mcp:browser-a": "on", "mcp:browser-b": "off-profile"}}
    p = next(p for p in a["profiles"] if p["name"] == "job")
    assert p["job"] and p["claudeAiOff"] and p["turnsOff"] == ["Notes (the local server)", "Browser (b)"]


def test_no_tool_is_both_reachable_and_not_and_installed_but_off_everywhere_is_not_reachable():
    a = answer()
    assert not tool(a, "lint")["reachable"]            # off in every login and no profile turns it on
    assert not tool(a, "Sheet Maker")["reachable"]     # only waiting for a sign-in
    assert tool(a, "Chat")["reachable"] and tool(a, "Notes")["reachable"]
    labels = [t["label"].lower() for t in a["tools"]]
    assert len(labels) == len(set(labels))


def test_profiles_say_what_they_add_and_turn_off_and_how_many_folders_use_them():
    a = answer()
    by = {p["name"]: p for p in a["profiles"]}
    assert by["office"]["adds"] == ["work-skills", "Chat (the plugin)", "rules"] and by["office"]["turnsOff"] == []
    assert by["home"]["adds"] == [] and by["home"]["turnsOff"] == ["Chat (the plugin)", "Calendar"]
    assert by["home"]["folders"] == 2 and by["office"]["folders"] == 0
    assert [(f["display"], f["kind"], f["profile"], f["from"]) for f in a["folders"]] == [
        ("~/a", "here", "home", None), ("~/a/b", "inherited", "home", "~/a"), ("~/c", "none", "", None)]


def test_skill_counts_come_from_the_sources_and_count_only_skills():
    a = answer()
    assert tool(a, "your skills")["forms"][0]["skills"] == 2 and tool(a, "draw")["forms"][0]["skills"] == 1


def test_a_plugin_folder_with_no_skill_is_not_a_tool_and_its_profile_says_so():
    profiles = [dict(p, pluginDirs=p["pluginDirs"] + ["~/kit/hollow"]) if p["name"] == "office" else p for p in PROFILES]
    a = st.build(CONF, dict(PDATA, profiles=profiles), ACCOUNTS, SOURCES)
    assert not any(t["label"] == "hollow" for t in a["tools"])
    by = {p["name"]: p for p in a["profiles"]}
    assert by["office"]["emptyDirs"] == ["hollow"] and by["home"]["emptyDirs"] == []
    b = st.build(CONF, dict(PDATA, profiles=profiles), ACCOUNTS, None)  # no scan: nothing is called empty
    assert any(t["label"] == "hollow" for t in b["tools"])


def test_without_commands_or_a_job_profile_the_answer_is_still_whole():
    a = st.build({}, PDATA, ACCOUNTS, None)
    assert a["commands"] == [] and a["results"] == {} and not a["hasCommands"] and a["jobProfile"] == ""
    assert a["noCommand"] == ["~/.claude", "~/.claude-work", "~/.claude-spare"] and len(a["folders"]) == 3
    b = st.build(dict(CONF, job_profile="nope"), PDATA, ACCOUNTS, None)
    assert b["jobProfile"] == "" and not any(c["job"] for c in b["commands"])


def test_a_profile_names_the_command_to_prefer_and_an_unknown_one_is_dropped():
    a = st.build(dict(CONF, prefer={"office": "@work", "home": "@nobody", "job": 3}), PDATA, ACCOUNTS, SOURCES)
    assert {p["name"]: p["prefer"] for p in a["profiles"]} == {"home": "", "job": "", "office": "@work"}
    assert all(p["prefer"] == "" for p in answer()["profiles"])


def test_a_form_carries_the_hint_the_config_gives_its_name():
    a = st.build(dict(CONF, hints={"browser-a": "a browser with nothing signed in", "browser-b": 7}), PDATA, ACCOUNTS, SOURCES)
    hints = {f["name"]: f["hint"] for t in a["tools"] for f in t["forms"]}
    assert hints["browser-a"] == "a browser with nothing signed in" and hints["browser-b"] == "" and hints["draw"] == ""


def folder(display, profile=None, kind=None):
    return {"path": HOME + display[1:], "display": display, "sessions": 0, "lastUsed": 0,
            "source": {"kind": kind or ("here" if profile else "none"), "profile": profile, "from": None, "content": None}}


def test_a_folder_without_a_profile_is_suggested_one_from_below_beside_or_its_name():
    folders = [folder("~/p/shop"), folder("~/p/shop/api", "office"), folder("~/p/shop/web", "office"), folder("~/p/shop/old", "home"),
               folder("~/p/kit-docs"), folder("~/p/kit", "office"),
               folder("~/p/my-home"), folder("~/p/job-notes"), folder("~/p/plain"), folder("~/p/tie"),
               folder("~/p/tie/x", "home"), folder("~/p/tie/y", "office"), folder("~/p/.cache/home"), folder("~/p/custom", kind="custom")]
    got = st.suggestions(folders, ["home", "office"])
    assert {k[len(HOME):]: v for k, v in got.items()} == {
        "/p/shop": {"profile": "office", "why": "most folders below it use it"},
        "/p/kit-docs": {"profile": "office", "why": "~/p/kit beside it uses it"},
        "/p/my-home": {"profile": "home", "why": "its name holds the profile's name"}}
    a = st.build(CONF, dict(PDATA, folders=folders), ACCOUNTS, SOURCES)
    assert {f["display"]: f["suggest"]["profile"] for f in a["folders"] if f["suggest"]} == {
        "~/p/shop": "office", "~/p/kit-docs": "office", "~/p/my-home": "home"}
