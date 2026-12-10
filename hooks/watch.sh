#!/bin/sh
# Stop, SessionEnd: note a fleet cluster member's facts from its transcript (fleet_hook.py). A session that is no
# member costs one lookup. Never fails a session: always exit 0.
python3 "$(dirname "$0")/../fleet_hook.py" >/dev/null 2>&1
exit 0
