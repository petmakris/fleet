"""fleet's one hook, on Stop and SessionEnd: note a cluster member's facts from its transcript (fleet_watch).

1. It reads `session_id` from its input.
2. It looks for that id in `$FLEET_HOME/clusters/*.json`.
3. For a session that is no member it exits 0 at once, writing nothing.
4. For a member it starts a detached child that reads the transcript and saves the facts, and exits 0.

The manager's inbox socket (`CLAUDE_CODE_MESSAGING_SOCKET`, visible to the hook: gate G3) goes into its facts, so
`fleet cluster brief` can reach it. The hook never fails a session: it always exits 0, and a problem is one line
in `$FLEET_HOME/hooks.log`. FLEET_HOOK_FOREGROUND=1 runs the child's work in the hook itself, for the tests.
Stdlib only, Python 3.9+.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

EVENTS = {"Stop": "stop", "SessionEnd": "end"}


def run(hook, environ=None):
    """The hook's work for one input. Always 0."""
    environ = dict(os.environ) if environ is None else environ
    import fleet
    try:
        sid = hook.get("session_id") if isinstance(hook, dict) else None
        event = EVENTS.get(hook.get("hook_event_name")) if isinstance(hook, dict) else None
        if not sid or not event:
            return 0
        import fleet_cluster as fc
        rec, m = fc.member_of_session(sid)
        if rec is None:
            return 0
        sock = environ.get("CLAUDE_CODE_MESSAGING_SOCKET") if m.get("role") == "manager" else None
        transcript = hook.get("transcript_path") if isinstance(hook.get("transcript_path"), str) else ""
        if environ.get("FLEET_HOOK_FOREGROUND") == "1":
            return child(rec["name"], m["short"], transcript, sock or "", event)
        with open(os.devnull, "rb") as dn_in, open(os.devnull, "wb") as dn_out:
            subprocess.Popen([sys.executable, os.path.abspath(__file__), "--update", rec["name"], m["short"],
                              transcript, sock or "", event], env=environ, stdin=dn_in, stdout=dn_out, stderr=dn_out,
                             start_new_session=True, close_fds=True)
    except BaseException as e:  # noqa: B902 - a problem may cost a fact, never a session
        fleet.log_line("hook: %s: %s" % (type(e).__name__, e))
    return 0


def child(cluster, short, transcript, sock, event):
    import fleet
    import fleet_cluster as fc
    import fleet_watch
    try:
        rec = fc.load(cluster)
        m = fc.member_by_short(rec, short) if rec else None
        if m:
            fleet_watch.update(rec, m, transcript=transcript or None, socket=sock or None, event=event)
    except BaseException as e:  # noqa: B902
        fleet.log_line("hook child: %s: %s" % (type(e).__name__, e))
    return 0


def main(argv):
    if argv[:1] == ["--update"] and len(argv) == 6:
        return child(*argv[1:])
    try:
        hook = json.load(sys.stdin)
    except (ValueError, OSError):
        return 0
    return run(hook)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
