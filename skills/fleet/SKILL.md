---
name: fleet
description: The Claude Code sessions of this computer and clusters of them with a manager - list the live sessions, start a named cluster of background sessions, see what every member is doing and who owes a report, brief the manager, open any session in a Ghostty tab, stop one. Use when the user says "/fleet", "which sessions are running", "start a cluster", "what is everyone doing", "open that session", or when you are a cluster's manager. Also "which profile does this folder use", "which skills does this account get". Verbs - sessions, cluster, open, stop, tail, ui, profile.
argument-hint: "[sessions|cluster|open|stop|tail|ui|profile] ..."
allowed-tools:
  - Bash
  - SendMessage
---

# /fleet: the sessions of this computer and their clusters

The CLI is `fleet`, on `PATH` in Claude Code sessions while this plugin is installed; `fleet install` puts it on a
plain terminal's `PATH` too, and `fleet doctor` checks the setup. `/fleet <verb> ...` runs `fleet <verb> ...` in Bash
and shows its output. `/fleet` with no arguments runs `fleet sessions`. Everything acts on this computer only.

| Verb | Does |
|---|---|
| `fleet sessions [--json]` | The live sessions: id, name, kind, state, where, folder, cluster and member. |
| `fleet cluster start <spec.json\|->` | Starts every member, manager first, and saves the record. |
| `fleet cluster add <cluster> <short> --folder F [--account DIR] --task T [--ticket K]` | Starts one more member. |
| `fleet cluster list [--json]` | Cluster names with counts by state. |
| `fleet cluster show <cluster> [--json]` | Each member's state, what it is doing now, its files, ticket and report; overlaps. |
| `fleet cluster brief <cluster> TEXT` | One line into the manager's inbox. |
| `fleet cluster end <cluster> [--rm]` | Stops every member; `--rm` also removes them and files the record. |
| `fleet open TARGET [--print]` | A Ghostty tab running `claude attach <exact id>`; `--print` gives the command line. |
| `fleet stop TARGET` | `claude stop` for a background session; an interactive one is refused. |
| `fleet tail TARGET [--turns N] [--json]` | The last turns of a session's transcript. |
| `fleet ui` | Serves this computer's page (Clusters, Sessions, Profiles, Skills) on loopback; `fleet ui url` prints its sign-in link. |
| `fleet profile ls\|show [FOLDER]\|set FOLDER NAME` | Which launch profile each folder's new sessions get, what a profile keeps, and setting it (`inherit` removes it). |

TARGET is `<cluster>/<short>` or an exact 8-hex id. Exit codes: 0 done, 1 refused with one line on stderr, 2 bad
arguments.

## Starting a cluster

A spec names the cluster, its one permission mode and its members. Each member has its own folder, account folder
(`~/.claude-<name>`; leave it out for the default account) and first task; exactly one is the manager.

```json
{ "name": "today-x", "permission_mode": "auto",
  "members": [
    {"short": "manager", "role": "manager", "folder": "~/a", "task": "Steer the members below."},
    {"short": "346", "folder": "~/b", "account": "~/.claude-a", "ticket": "ABC-346", "task": "Fix ABC-346."} ] }
```

Each member runs as the background session `<cluster>-<short>`, in its folder, on its account. `cluster start`
refuses an existing cluster name, a short name used twice, an untrusted folder, a name a live session already has,
and a project that holds cross-session messages. One cluster stays inside one group of linked account folders.

## If you are a cluster's manager

Your first task starts with your cluster's name. These are your five moves:

1. **Start and end members** with `fleet cluster add`, `fleet stop <cluster>/<short>` and `fleet cluster end`.
2. **Answer "what is everyone doing" and "who owes a report"** from `fleet cluster show <cluster> --json`. It reads
   every member's transcript by plain code. Never keep your own list, and never ask a member for its state.
3. **Give work** with one `SendMessage` per member, to `<cluster>-<short>`. A broadcast is one message per member.
4. **Receive reports** in your own inbox: members report to you with `SendMessage`.
5. **Wait** with `SendMessage` and `notify_when_idle: true`, never a timer or a sleep loop.

A message is not an interrupt. An idle member reads it at once; a busy one reads it at its next tool round, which
can take tens of seconds. A line from the person may reach you as a message from `fleet` (the page's ask box or
`fleet cluster brief`): answer it in your next reply.

`owes` in `show` is true when your newest message to a member is newer than its newest report to you.

## If you are a member

Your first task starts with three lines: your cluster and name, "report to `<cluster>-manager` with SendMessage",
and "report when you finish or when asked". Report in a few sentences with `SendMessage` to the manager's name, or
reply to the address its message came from.

## Stepping in

`fleet open <cluster>/<short>` opens the member in a Ghostty tab running `claude attach <exact id>` in its folder,
on its account. A tab that already attaches it is focused instead, so there is never a second tab. `attach` only
adds a viewer: the background session stays the only writer. An interactive session in another terminal is
refused with its pid. A member that is not running prints the `claude --resume` line to run by hand. Without
Ghostty, `fleet open` prints the attach line.

## What fleet keeps

`$FLEET_HOME` (default `~/.claude/fleet`, private to the user) holds `clusters/<name>.json` (the spec plus each
member's session id) and `clusters/<name>/<short>.facts.json` (file paths, branch, times and offsets, written by
the member's own Stop hook; never a prompt or an answer). The design is `docs/fleet.md`.
