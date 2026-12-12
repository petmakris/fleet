<div align="center">

<a href="https://petmakris.github.io/fleet/"><img src="docs/img/hero.png" alt="Many Claude sessions, one computer: a manager in the middle, four sessions around it, messages flying between them" width="100%"></a>

# fleet

### Run a crew of Claude Code sessions from one seat.

Start four sessions with one ask. See who is doing what. Catch two of them editing the same file.<br>
Jump into any one of them with one command. Pay nothing to keep watch.

[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-d97757?style=flat-square)](https://docs.claude.com/en/docs/claude-code/plugins)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776ab?style=flat-square)](#install)
[![No dependencies](https://img.shields.io/badge/dependencies-none-2f9e5b?style=flat-square)](#how-it-stays-light)
[![MIT](https://img.shields.io/badge/licence-MIT-1f2a3a?style=flat-square)](LICENSE)

**[Open the illustrated tutorial →](https://petmakris.github.io/fleet/)**

</div>

---

## Three lines to start

```text
/plugin marketplace add petmakris/fleet
/plugin install fleet@fleet
! fleet install
```

Open a new terminal, and `fleet` is there. `fleet doctor` tells you if anything is missing.

## What it feels like

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/img/step-2.png" alt="One spec file fans out into four sessions, each in its own folder">
<h3>One ask, a whole crew</h3>
<code>fleet cluster start today.json</code> starts a manager and its members as background sessions, each in its own folder, each with its first task.
</td>
<td width="50%" valign="top">
<img src="docs/img/step-4.png" alt="A manager in the middle sending messages to four members, with a same-file warning between two">
<h3>A manager that sees everything</h3>
It knows who is working, who is stuck, who owes a report, and when two members touch the same file. Ask it "who is doing what?" and it answers.
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="docs/img/step-3.png" alt="A Ghostty window with one tab per session">
<h3>Step in, instantly</h3>
<code>fleet open today/api</code> opens a Ghostty tab attached to that session. Run it again and the same tab comes back.
</td>
<td width="50%" valign="top">
<img src="docs/img/step-6.png" alt="The fleet page with every cluster and its members">
<h3>Every cluster at a glance</h3>
<code>fleet ui</code> serves a local page: members, state, what each is doing now, overlaps, and an Open button for each.
</td>
</tr>
</table>

## How it stays light

<img align="right" width="42%" src="docs/img/step-5.png" alt="The Stop hook writing a small facts file after each answer">

- **Watching is free.** After each answer a Stop hook runs plain Python that reads what the transcript gained: files touched, branch, times. No model call, no Claude usage.
- **Facts, never words.** It never stores a prompt or an answer.
- **Fast messages.** The manager steers with SendMessage; a message lands in under a second, and a busy session reads it at its next step.
- **Only documented `claude` commands.** `agents --json`, `--bg`, `attach`, `stop`, `rm`. Nothing hidden is read.
- **One computer, nothing leaves it.** No server, no account, no dependencies beyond Python 3.9.

<br clear="right">

## The verbs

```text
fleet sessions                       the live sessions of this computer
fleet cluster start <spec.json>      start a manager and its members
fleet cluster add <c> <short> ...    one more member
fleet cluster show <c>               who is doing what, overlaps, who owes a report
fleet cluster brief <c> "question"   ask the manager
fleet open <c>/<short>               step into a session in a Ghostty tab
fleet tail <c>/<short>               its last turns
fleet stop <c>/<short>               stop one
fleet cluster end <c> --rm           stop and remove them all
fleet ui                             the page: Clusters, Sessions, Profiles and Skills
fleet profile ls | show | set        which launch profile each folder's new sessions get
fleet doctor | install               check, and fix, this computer's setup
```

The page also has a **Profiles** view (where to start: tick the tools you need and get the folder and the start
command, see what a folder gives with each start command, and move folders between launch profiles) and a
**Skills** view (every skill this computer's accounts can reach, what each costs every session, and
switches per account, with an **Accounts side by side** view that marks the plugins, MCP servers and skills one
account has and another lacks). The full design, state and every flag: [docs/fleet.md](docs/fleet.md).

## Install

Inside Claude Code:

```text
/plugin marketplace add petmakris/fleet
/plugin install fleet@fleet
! fleet install
```

Claude Code puts a plugin's commands on `PATH` only inside its own sessions. `fleet install` writes a small `fleet`
into `~/.local/bin` and adds that folder to your shell's `PATH`, so a plain terminal has it too; after a plugin update
it finds the new copy by itself. `fleet doctor` checks Python, Claude Code, the plugin, the command, `PATH` and Ghostty,
and changes nothing. Ghostty is needed only for `fleet open`.

## Develop

```text
uv run -q --python 3.12 --with-requirements requirements-test.txt python -m pytest -q
uv run --with playwright python tools/fleet_ui_e2e.py      # the page, in a real browser
```

MIT licence.
