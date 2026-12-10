"""The plugin's hooks: Stop and SessionEnd run the watcher (watch.sh); record.sh is a no-op left for sessions that
started before 9 December 2026 and still run the hooks they read at start."""
import json
import os
import subprocess

from fleet_testkit import ROOT


def test_hooks_json_runs_only_the_watcher_on_stop_and_session_end():
    h = json.load(open(os.path.join(ROOT, "hooks", "hooks.json")))
    assert set(h["hooks"]) == {"Stop", "SessionEnd"}
    commands = [x["command"] for groups in h["hooks"].values() for g in groups for x in g["hooks"]]
    assert commands == ['sh "${CLAUDE_PLUGIN_ROOT}/hooks/watch.sh"'] * 2
    assert all(x["timeout"] <= 5 for groups in h["hooks"].values() for g in groups for x in g["hooks"])
    assert sorted(os.listdir(os.path.join(ROOT, "hooks"))) == ["hooks.json", "record.sh", "watch.sh"]


def test_the_retired_recorder_is_a_silent_no_op():
    body = [ln for ln in open(os.path.join(ROOT, "hooks", "record.sh")) if ln.strip() and not ln.startswith("#")]
    assert body == ["exit 0\n"]
    r = subprocess.run(["sh", os.path.join(ROOT, "hooks", "record.sh")], input='{"session_id": "s"}',
                       capture_output=True, text=True, timeout=10)
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")


def test_the_marketplace_points_at_the_plugin_and_the_version_is_declared_once():
    m = json.load(open(os.path.join(ROOT, ".claude-plugin", "marketplace.json")))
    [p] = [p for p in m["plugins"] if p["name"] == "fleet"]
    assert p["source"] == "./" and "version" not in p
    assert json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json")))["name"] == "fleet"
