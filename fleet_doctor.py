"""fleet doctor and fleet install: is this computer ready for fleet, and make it so.

`fleet doctor` checks and changes nothing. `fleet install` fixes what it can, then checks again. Each check is one
line: `ok`, `fix` (install fixes it), `warn` (fleet works without it) or `FAIL` (only a person can fix it).

What install does:
- Writes a small `fleet` command into ~/.local/bin (FLEET_BIN_DIR), the folder Claude Code's own installer puts
  `claude` in. Claude Code puts a plugin's bin folder on PATH only inside its sessions, so a plain terminal has no
  `fleet` until this runs. The command remembers where the plugin is; after a plugin update moves it, the command
  asks `claude plugin list --json` where it went and remembers that instead.
- Adds that folder to the shell's PATH, in ~/.zshrc or ~/.bashrc (FLEET_RC), when a new login shell lacks it.
- Makes $FLEET_HOME private (0700).
Nothing else is changed: Claude Code, the plugin itself and Ghostty are installed by a person.
"""
import json
import os
import shutil
import subprocess
import sys

import fleet

PLUGIN = os.path.dirname(os.path.realpath(__file__))
MARK = "# added by fleet install"

SHIM = """#!/bin/sh
# fleet: written by `fleet install`. It runs the fleet plugin's command, wherever the plugin is installed.
FLEET_PLUGIN='%s'
if [ ! -x "$FLEET_PLUGIN/bin/fleet" ]; then
  # The plugin moved (an update): ask Claude Code where it is now, and remember it.
  FLEET_PLUGIN="$(claude plugin list --json 2>/dev/null | python3 -c '%s' "$0")"
  [ -n "$FLEET_PLUGIN" ] || { echo "fleet: the fleet plugin is not installed; in Claude Code run /plugin install fleet" >&2; exit 1; }
fi
exec "$FLEET_PLUGIN/bin/fleet" "$@"
"""

# Reads `claude plugin list --json` on stdin, prints the enabled fleet plugin's folder and rewrites the shim
# (argv[1]) to point at it. No single quotes: it sits inside a shell single-quoted string.
RESOLVE = r"""
import json, os, re, sys
try:
    d = json.load(sys.stdin)
except ValueError:
    sys.exit(0)
d = d if isinstance(d, list) else d.get("plugins", [])
for p in d:
    if str(p.get("id", "")).split("@")[0] != "fleet" or not p.get("enabled", True):
        continue
    for k in ("readFromFolder", "installPath"):
        f = p.get(k)
        if f and os.access(os.path.join(f, "bin", "fleet"), os.X_OK):
            s = open(sys.argv[1]).read()
            t = sys.argv[1] + ".new"
            open(t, "w").write(re.sub(r"(?m)^FLEET_PLUGIN=.*$", lambda m: "FLEET_PLUGIN=" + chr(39) + f + chr(39), s, count=1))
            os.chmod(t, 0o755)
            os.replace(t, sys.argv[1])  # a new file: the shell running the old one reads on undisturbed
            print(f)
            sys.exit(0)
""".strip()


def bin_dir():
    return os.environ.get("FLEET_BIN_DIR") or os.path.join(os.path.expanduser("~"), ".local", "bin")


def shim_text(plugin=PLUGIN):
    return SHIM % (plugin, RESOLVE)


def rc_file():
    if os.environ.get("FLEET_RC"):
        return os.environ["FLEET_RC"]
    shell = os.path.basename(os.environ.get("SHELL") or "")
    name = ".bashrc" if shell == "bash" else ".zshrc" if shell == "zsh" else ".profile"
    return os.path.join(os.path.expanduser("~"), name)


def login_path():
    """PATH as a new terminal sees it: the user's shell, as a login shell, with a clean environment, so this
    session's PATH (which holds the plugin's bin) does not leak in. FLEET_LOGIN_PATH stands in for it (tests).
    -> a list of folders, or None when the shell did not answer."""
    if "FLEET_LOGIN_PATH" in os.environ:
        return os.environ["FLEET_LOGIN_PATH"].split(os.pathsep)
    shell = os.environ.get("SHELL") or "/bin/sh"
    env = {"HOME": os.path.expanduser("~"), "USER": os.environ.get("USER", ""), "TERM": "dumb", "SHELL": shell}
    try:
        r = subprocess.run([shell, "-lic", 'printf "\\nFLEETPATH=%s\\n" "$PATH"'], capture_output=True, text=True,
                           timeout=15, env=env, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    for line in r.stdout.splitlines():
        if line.startswith("FLEETPATH="):
            return line[len("FLEETPATH="):].split(os.pathsep)
    return None


def same_dir(a, b):
    return os.path.realpath(os.path.expanduser(a)) == os.path.realpath(os.path.expanduser(b))


# ---------------------------------------------------------------- checks
# Each returns (status, name, detail). status: ok, fix, warn, FAIL.

def check_python():
    v = sys.version_info
    ok = v >= (3, 9)
    return ("ok" if ok else "FAIL", "python", "%d.%d.%d%s" % (v[0], v[1], v[2], "" if ok else ", fleet needs 3.9 or newer"))


def check_claude():
    exe = fleet.claude_bin()
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20)
        if r.returncode == 0:
            return ("ok", "claude", "%s (%s)" % (r.stdout.strip().splitlines()[0] if r.stdout.strip() else "?",
                                                shutil.which(exe) or exe))
    except (OSError, subprocess.SubprocessError):
        pass
    return ("FAIL", "claude", "Claude Code not found; install it from https://claude.com/claude-code")


def check_plugin():
    try:
        r = subprocess.run([fleet.claude_bin(), "plugin", "list", "--json"], capture_output=True, text=True, timeout=30)
        data = json.loads(r.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return ("warn", "plugin", "could not read `claude plugin list --json`")
    data = data if isinstance(data, list) else data.get("plugins", [])
    mine = [p for p in data if isinstance(p, dict) and str(p.get("id", "")).split("@")[0] == "fleet"]
    if not mine:
        return ("FAIL", "plugin", "not installed: in Claude Code run /plugin install fleet (its hook watches clusters)")
    if not any(p.get("enabled", True) for p in mine):
        return ("FAIL", "plugin", "installed but disabled: claude plugin enable %s" % mine[0].get("id"))
    return ("ok", "plugin", "%s %s, enabled" % (mine[0].get("id"), mine[0].get("version", "")))


def shim_state():
    """-> (status, detail) for the `fleet` command in bin_dir()."""
    path = os.path.join(bin_dir(), "fleet")
    if os.path.islink(path):
        target = os.path.realpath(path)
        if os.path.dirname(os.path.dirname(target)) == PLUGIN:
            return "ok", "%s -> %s" % (path, target)
        return "fix", "%s links to %s, not this plugin" % (path, target)
    if not os.path.exists(path):
        return "fix", "%s missing: a plain terminal has no `fleet`" % path
    try:
        text = open(path).read()
    except OSError:
        return "fix", "%s unreadable" % path
    if "written by `fleet install`" not in text:
        return "FAIL", "%s is another program; move it away, then run fleet install" % path
    if text != shim_text():
        return "fix", "%s points at an older copy of the plugin" % path
    return "ok", path


def check_command():
    st, detail = shim_state()
    return (st, "command", detail)


def check_path():
    d = bin_dir()
    seen = login_path()
    if seen is None:
        return ("warn", "path", "could not start a login shell to read its PATH; make sure %s is on it" % d)
    if any(p and same_dir(p, d) for p in seen):
        return ("ok", "path", "%s is on a new terminal's PATH" % d)
    rc = rc_file()
    try:
        if MARK in open(rc).read():
            return ("ok", "path", "%s added in %s; open a new terminal" % (d, rc))
    except OSError:
        pass
    return ("fix", "path", "%s is not on a new terminal's PATH" % d)


def check_home():
    home = fleet.fleet_home()
    if not os.path.isdir(home):
        return ("fix", "home", "%s not made yet" % home)
    if os.stat(home).st_mode & 0o077:
        return ("fix", "home", "%s is readable by others" % home)
    return ("ok", "home", home)


def check_ghostty():
    if sys.platform != "darwin":
        return ("warn", "ghostty", "fleet open needs Ghostty on macOS; everything else works here")
    app = os.environ.get("FLEET_GHOSTTY_APP") or "/Applications/Ghostty.app"
    if os.path.isdir(app):
        return ("ok", "ghostty", app)
    return ("warn", "ghostty", "%s not found: fleet open needs it (https://ghostty.org); everything else works" % app)


CHECKS = ("check_python", "check_claude", "check_plugin", "check_command", "check_path", "check_home", "check_ghostty")


def checks():
    """The checks, looked up when run (a test replaces one)."""
    return [globals()[n] for n in CHECKS]


# ---------------------------------------------------------------- fixes

def write_shim():
    d = bin_dir()
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "fleet")
    if os.path.islink(path):
        os.unlink(path)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(shim_text())
    os.chmod(tmp, 0o755)
    os.replace(tmp, path)
    return "wrote %s" % path


def add_to_path():
    rc = rc_file()
    d = bin_dir()
    home = os.path.expanduser("~")
    shown = "$HOME" + d[len(home):] if d.startswith(home + os.sep) else d
    line = 'export PATH="%s:$PATH"  %s\n' % (shown, MARK)
    try:
        text = open(rc).read()
    except OSError:
        text = ""
    if MARK in text:
        return "%s already has the line" % rc
    with open(rc, "a") as f:
        f.write(("" if not text or text.endswith("\n") else "\n") + line)
    return "added %s to PATH in %s" % (d, rc)


FIXES = {"command": write_shim, "path": add_to_path, "home": lambda: "made %s private" % fleet.private_home()}


def run(fix):
    """-> exit code: 0 when nothing is FAIL or left to fix, else 1."""
    if fix:
        for check in checks():
            st, name, _ = check()
            if st == "fix" and name in FIXES:
                fleet.emit("  did  %-8s %s" % (name, FIXES[name]()))
    bad = 0
    for check in checks():
        st, name, detail = check()
        fleet.emit("%5s  %-8s %s" % (st, name, detail))
        bad += st in ("FAIL", "fix")
    if bad and not fix and any(globals()[n]()[0] == "fix" for n in ("check_command", "check_path", "check_home")):
        fleet.emit("run `fleet install` to fix the lines marked fix")
    return 1 if bad else 0
