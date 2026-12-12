"""End-to-end browser check of the fleet page, in Playwright's headless Chromium, against fixture JSON.

The server is this checkout's fleet_page.py with FLEET_PAGE_FIXTURES pointing at a scratch copy of
ui/fixtures (sessions.json, clusters.json, profiles.json, start.json, skills.json and accounts.json, the shapes `fleet sessions --json` and `fleet cluster show
--json` give), so nothing touches a real session or ~/.claude. A write is recorded in the folder's writes.json
instead of acting. It drives the Clusters view, Open, the ask box's "sent, waiting" state, the Sessions view and
its State filter, the Profiles view (tick two tools for a start line, check a folder, stage a move and revert it, the
switches editor behind a profile's card), the Skills view (sources, account picker,
reading pane, a staged plugin switch, accounts side by side), light also when the system is dark, and 390 px, printing each PASS or FAIL and the computed styles it measured. The
exit code is the number of failures.

    uv run --with playwright python tools/fleet_ui_e2e.py

It needs Playwright's Chromium (`uv run --with playwright python -m playwright install chromium-headless-shell`).
It is not part of the pytest suite, which starts no browser. Screenshots and the scratch folder go to a new temp
folder, printed at the end. FLEET_E2E_PORT picks the port (default 8901).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright, expect

FLEET = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = tempfile.mkdtemp(prefix="fleet-e2e-")
FIX = os.path.join(OUT, "fixtures")
FH = os.path.join(OUT, "home")
PORT = int(os.environ.get("FLEET_E2E_PORT", "8901"))
TOKEN = "e2e-token-0123456789abcdefghij"
URL = "http://127.0.0.1:%d" % PORT
SHOTS = os.path.join(OUT, "shots")
results = []


def check(name, fn):
    try:
        fn()
        results.append((name, True, ""))
        print("PASS  " + name, flush=True)
    except Exception as e:  # noqa: BLE001
        results.append((name, False, str(e)))
        print("FAIL  %s\n      %s" % (name, str(e).splitlines()[0] if str(e) else e), flush=True)
        traceback.print_exc(limit=2)


def writes():
    try:
        return json.load(open(os.path.join(FIX, "writes.json")))
    except OSError:
        return []


def start_server():
    shutil.copytree(os.path.join(FLEET, "ui", "fixtures"), FIX)
    os.makedirs(FH, mode=0o700)
    json.dump({"token": TOKEN, "port": PORT}, open(os.path.join(FH, "ui.json"), "w"))
    env = dict(os.environ, FLEET_HOME=FH, FLEET_PAGE_FIXTURES=FIX, HOME=OUT, FLEET_SHARED_TOKEN_FILE=os.path.join(OUT, "none"))
    code = "import sys; sys.path.insert(0, %r); import fleet_page; fleet_page.serve(%d, '127.0.0.1')" % (FLEET, PORT)
    proc = subprocess.Popen([sys.executable, "-c", code], env=env, stdout=open(os.path.join(OUT, "server.log"), "w"), stderr=subprocess.STDOUT)
    for _ in range(50):
        try:
            urllib.request.urlopen(URL + "/login?t=x", timeout=1)
        except urllib.error.HTTPError:
            return proc
        except OSError:
            time.sleep(0.2)
    raise SystemExit("the server did not start; see " + os.path.join(OUT, "server.log"))


def style(page, sel, *props):
    return page.evaluate("([s, ps]) => { const c = getComputedStyle(document.querySelector(s)); return ps.map(p => c[p]); }", [sel, list(props)])


def box(page, sel, i=0):
    return page.evaluate("([s, i]) => { const r = document.querySelectorAll(s)[i].getBoundingClientRect(); return {x: r.x, y: r.y, w: r.width, h: r.height}; }", [sel, i])


def main():
    proc = start_server()
    os.makedirs(SHOTS)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
            page = ctx.new_page()
            errors, hosts = [], set()
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: hosts.add(r.url.split("/")[2]) if r.url.startswith("http") else None)
            page.goto(URL + "/login?t=" + TOKEN)
            expect(page.locator("#clusters .two")).to_have_count(1)

            def clusters_first():
                expect(page.locator("#tab-clusters")).to_have_attribute("aria-selected", "true")
                expect(page.locator("#view-sessions")).to_be_hidden()
                expect(page.locator("[data-cluster] .m-row")).to_have_count(5)
                expect(page.locator(".m-row.mgr")).to_have_count(1)
                for word in ("Message all", "Collect reports", "Add member"):
                    assert word not in page.content(), word
                assert "machine" not in page.inner_text("body").lower()
            check("the Clusters view is first with five member rows and a tinted manager", clusters_first)

            def aligned():
                heads = page.evaluate("() => [...document.querySelectorAll('.m-head > span')].map(s => Math.round(s.getBoundingClientRect().x))")
                for row in range(5):
                    xs = page.evaluate("(i) => [...document.querySelectorAll('.m-row')[i].children].map(s => Math.round(s.getBoundingClientRect().x))", row)
                    assert xs == heads, (row, xs, heads)
                print("      column x:", heads)
            check("every row's columns line up under the header", aligned)

            def shows_fields():
                row = page.locator('.m-row[data-member="346"]')
                text = row.inner_text()
                for want in ("working", "gradle", "ABC-346", ".claude-a", "owes"):
                    assert want in text, (want, text)
                assert "waits on you" in page.locator('.m-row[data-member="195"]').inner_text()
                assert "in, " in page.locator('.m-row[data-member="250"]').inner_text()
            check("a row shows state, doing now, folder, ticket, account and report", shows_fields)

            def opens():
                page.locator('.m-row[data-member="346"] [data-open]').click()
                expect(page.locator("#c-msg")).to_have_class("toast on")
                assert {"open": "today-abc/346"} in writes(), writes()
            check("Open posts the cluster and member, never a command", opens)

            def overlap_open():
                expect(page.locator(".ov")).to_have_count(2)
                page.locator(".ov").first.get_by_role("button", name="Open 380").click()
                time.sleep(0.3)
                assert {"open": "today-abc/380"} in writes(), writes()
            check("an overlap opens each side", overlap_open)

            def ask_waits():
                page.locator(".ask input").fill("who is touching the price list code?")
                page.locator(".ask button").click()
                expect(page.locator('.answer[data-ask="waiting"]')).to_contain_text("sent, waiting")
                brief = [w for w in writes() if "brief" in w][0]["brief"]
                assert brief == {"cluster": "today-abc", "text": "who is touching the price list code?"}, brief
                page.screenshot(path=os.path.join(SHOTS, "clusters-waiting-light.png"), full_page=True)
            check("the ask box shows sent, waiting after Ask", ask_waits)

            def ask_answered():
                data = json.load(open(os.path.join(FIX, "clusters.json")))
                data["clusters"][0]["answer"] = {"at": time.time() + 5, "text": "346 and 380 both touch PriceListService."}
                json.dump(data, open(os.path.join(FIX, "clusters.json"), "w"))
                page.evaluate("() => window.dispatchEvent(new Event('focus'))")
                expect(page.locator('.answer[data-ask="answered"]')).to_contain_text("PriceListService")
                assert page.locator(".wait").count() == 0
            check("the manager's next answer, read on focus, replaces sent, waiting", ask_answered)

            def light_styles():
                card = style(page, ".card", "backgroundColor", "color")
                body = style(page, "body", "backgroundImage", "backgroundColor")
                mgr = style(page, ".m-row.mgr", "backgroundColor")
                print("      light: card", card, "manager row", mgr, "body bg", [v[:60] for v in body])
                assert body[0] != "none", "no backdrop on body"
            check("light: the body sits on the backdrop", light_styles)

            def sessions():
                page.locator("#tab-sessions").click()
                expect(page.locator("#view-sessions")).to_be_visible()
                expect(page.locator(".s-row")).to_have_count(6)
                names = page.locator(".s-row .s-name").all_inner_texts()
                assert "notes" in names, names
                assert page.locator("#s-filter button").count() >= 3
                page.locator("#s-filter button", has_text="idle").click()
                expect(page.locator(".s-row")).to_have_count(2)
                page.locator("#s-filter button", has_text="All").click()
                expect(page.locator(".s-row")).to_have_count(6)
                assert page.locator("select").count() == 0
            check("Sessions lists the live rows with one State filter and no native select", sessions)

            def stop_needs_confirm():
                btn = page.locator('[data-stop="1f3a9c02"]')
                btn.click()
                assert not [w for w in writes() if "stop" in w], writes()
                expect(btn).to_have_text("Confirm")
                btn.click()
                time.sleep(0.3)
                assert {"stop": "1f3a9c02"} in writes(), writes()
            check("Stop asks twice and posts only the id", stop_needs_confirm)

            def start_line():
                page.locator("#tab-profiles").click()
                expect(page.locator("#view-profiles")).to_be_visible()
                expect(page.locator("#st-need")).to_be_visible()
                assert page.locator(".st-tick[aria-pressed=true]").count() == 0, "a tool is ticked on load"
                expect(page.locator("#st-need .st-wait")).to_contain_text("Tick one tool or more")
                page.locator(".st-tick", has_text="Mail").click()
                page.locator(".st-tick", has_text="browser").click()
                expect(page.locator("#st-need .st-ans")).to_have_text("Start like this for browser and Mail.")
                # profile personal turns Mail off, so the line names the folder without a profile and the main login
                expect(page.locator("#st-need [data-line]")).to_have_text("cd ~/projects/shop && @main")
                rows = page.locator("#st-need .st-rows").first.inner_text()
                assert "Yes, through the local server browser." in rows and "Yes, through claude.ai." in rows, rows
                expect(page.locator("#st-need .st-why")).to_contain_text("your most used folder without a profile, with @main.")
                expect(page.locator(".st-tick", has_text="browser").locator("small")).to_have_text("a browser with nothing signed in")
                top = box(page, "#st-need")
                assert top["y"] < 300, top  # the first card under the rule, above the fold
                page.screenshot(path=os.path.join(SHOTS, "profiles.png"), full_page=True)
            check("Profiles: ticking two tools gives one start line, and nothing is ticked on load", start_line)

            def check_folder():
                expect(page.locator("#st-check .st-wait")).to_contain_text("Pick a folder and a start command")
                page.locator("#st-check .st-menu-btn").click()
                first = page.locator("#st-check .st-item").first.inner_text()
                assert "my-env" in first and "14 sessions" in first, first  # the most used folder leads the one list
                page.keyboard.type("shop")
                expect(page.locator("#st-check .st-item").first).to_contain_text("~/projects/shop")
                page.keyboard.press("Enter")
                expect(page.locator("#st-check .st-wait")).to_contain_text("Pick a start command")
                page.locator("#st-check .st-cmds button", has_text="@second").click()
                eq = page.inner_text("#st-check .st-eq")
                assert "nothing to turn off here" in eq and "This session gets" in eq, eq
                expect(page.locator("#st-check [data-line]")).to_have_text("cd ~/projects/shop && @second")
                groups = page.locator("#st-check .st-grp").all_inner_texts()
                assert any("Not signed in on @second" in g for g in groups) and any("@second does not have it" in g for g in groups), groups
                mail = page.locator("#st-check .st-row", has_text="Mail").inner_text()
                assert "it is not signed in" in mail and "Use @main or @work here." in mail and "@second" not in mail, mail
                assert "open claude.ai" in mail and "start a session with this command and type /mcp" in page.inner_text("#st-check"), mail
                page.locator("#st-check [data-help=file]").click()
                expect(page.locator(".st-tip")).to_contain_text(".claude-launch")
                page.keyboard.press("Escape")
                expect(page.locator(".st-tip")).to_have_count(0)
                page.locator("#st-check .seg button", has_text="A background job").click()
                expect(page.locator("#st-check .st-ans2")).to_contain_text("A background job on the login of @main gets profile job")
                expect(page.locator("#st-check .st-cmds button")).to_have_count(2)  # only the logins jobs run on
                page.locator("#st-check .seg button", has_text="You, in a folder").click()
            check("Profiles: a folder and a start command give the sum and every missing tool by reason; a job shows at once", check_folder)

            def fixes_and_suggestions():
                # every "Use X here" was checked to give the tool, and a profile's own command leads
                bad = page.evaluate("""() => { const out = [];
                  for (const c of stCmds()) for (const p of stFolderProfiles()) for (const t of ST.data.tools.filter((t) => t.reachable).flatMap(stSplit)) {
                    const r = stEval(t, stRes(c, p)); if (r.on) continue;
                    const m = stFix(t, r, c, p).match(/^Use (.+?) here\\./);
                    if (m) for (const n of m[1].split(/, | or /)) if (!stIsOn(t, n, p)) out.push([t.label, c, p, n]);
                    const say = stSay(t, r, p).flat(Infinity).filter((x) => typeof x === "string").join("");
                    const cl = say.replace(/^; /, "").replace(/\\.$/, "").split(", and "); if (new Set(cl).size !== cl.length) out.push(["twice", say]);
                  } return out; }""")
                assert bad == [], bad
                assert page.evaluate("stPrefer('personal')") == "@main"
                sug = page.locator("[data-suggest='~/projects/blog-drafts']")
                expect(sug).to_have_text("Move to profile personal")
                expect(page.locator("#st-noprof .st-sugg")).to_contain_text("Suggested because ~/projects/blog beside it uses it.")
                sug.click()
                assert "~/projects/blog-drafts will get profile personal." in page.inner_text("#st-bar")
                assert not [w for w in writes() if "/api/profiles/folder" in w], writes()  # staged, not written
                page.locator("#st-revert").click()
                expect(page.locator("#st-bar")).to_have_count(0)
            check("Profiles: a fix names only a start that gives the tool, and a suggested move is staged, not saved", fixes_and_suggestions)

            def stage_a_move():
                expect(page.locator(".st-pc")).to_have_count(2)
                tree = page.inner_text(".st-pc[data-profile=personal]")
                for want in ("my-env", "blog", "14 sessions", "sessions started here", "Move to"):
                    assert want in tree, (want, tree)
                page.locator("#st-noprof .act").first.click()
                page.locator(".st-mv .st-menu-btn[title='Move ~/projects/shop to another profile']").click()
                expect(page.locator(".st-item[aria-selected=true]")).to_contain_text("no profile")
                page.locator(".st-item", has_text="profile personal").click()
                bar = page.inner_text("#st-bar")
                assert "1 move not saved. Nothing has changed yet." in bar, bar
                assert "~/projects/shop will get profile personal, and so will 1 folder below it." in bar, bar
                assert "With @main it will lose Mail." in bar, bar
                assert "st-new" in page.locator("#st-bar").get_attribute("class")
                expect(page.locator(".st-pc[data-profile=personal] .st-after")).to_have_count(2)  # shop and shop/api
                expect(page.locator(".st-pc[data-profile=personal] .count")).to_have_text("2 folders")  # as saved
                assert not [w for w in writes() if "/api/profiles/folder" in w], writes()  # staged, not written
                gap = page.evaluate("getComputedStyle(document.getElementById('st-main')).paddingBottom")
                assert int(float(gap[:-2])) >= 150, gap  # room under the page for the fixed bar
                # counted with the start command the new profile prefers, not the first login
                page.evaluate("ST.data.profiles.find((p) => p.name === 'personal').prefer = '@work'; stDraw()")
                assert "@work" in page.inner_text("#st-bar") and "@main" not in page.inner_text("#st-bar"), page.inner_text("#st-bar")
                page.evaluate("ST.data.profiles.find((p) => p.name === 'personal').prefer = '@main'; stDraw()")
                page.locator("#st-revert").click()
                expect(page.locator("#st-bar")).to_have_count(0)
                expect(page.locator(".st-after")).to_have_count(0)
                page.locator(".st-mv .st-menu-btn[title='Move ~/projects/shop to another profile']").click()
                page.locator(".st-item", has_text="profile personal").click()
                page.locator("#st-save").click()
                time.sleep(0.4)
                got = [w for w in writes() if "/api/profiles/folder" in w]
                assert got and got[-1]["/api/profiles/folder"] == {"folder": "/home/me/projects/shop", "profile": "personal"}, writes()
                expect(page.locator("#st-bar")).to_have_count(0)
            check("Profiles: a move is staged with its gains and losses, Revert drops it, Save writes it through its own route", stage_a_move)

            def profiles():
                page.locator("[data-edit=personal]").click()
                expect(page.locator("#p-old")).to_be_visible()
                expect(page.locator("#p-tree .t-row:not(.t-all)").first).to_be_visible()
                tree = page.inner_text("#p-tree")
                for want in ("All folders", "my-env", "blog", "shop", "personal"):
                    assert want in tree, (want, tree)
                expect(page.locator("#p-main .editor .card-head")).to_contain_text("Switches of")
                page.locator("#p-tree .t-all").click()
                expect(page.locator("#p-main .pl-row")).to_have_count(2)  # every profile: job and personal
                page.locator("#p-tree .t-row", has_text="shop").first.click()
                expect(page.locator("#p-main .src-line")).to_contain_text("No profile applies here")
                page.locator("#p-main .dd-btn").first.click()
                page.locator("#p-main .dd-menu li", has_text="personal").click()
                page.wait_for_function("() => true")
                time.sleep(0.3)
                got = [w for w in writes() if "/api/profiles/folder" in w]
                assert got and got[-1]["/api/profiles/folder"]["profile"] == "personal", writes()
                assert got[-1]["/api/profiles/folder"]["folder"].endswith("/projects/shop"), got
            check("the switches editor opens from a profile's card and still sets a folder's profile", profiles)

            def profile_switches():
                page.locator("#p-tree .t-all").click()
                page.locator("#p-main .pl-row", has_text="job").locator("button").click()
                sw = page.locator("#p-main .tl-row", has_text="notes").locator(".sw")
                expect(sw).to_have_attribute("aria-checked", "false")
                sw.click()
                expect(page.locator("#p-main .savebar")).to_contain_text("1 unsaved change")
                page.locator("#p-main .savebar .primary").click()
                time.sleep(0.3)
                saved = [w for w in writes() if "/api/profiles/save" in w]
                assert saved and saved[-1]["/api/profiles/save"]["name"] == "job", writes()
                assert "notes@market" not in saved[-1]["/api/profiles/save"]["disabledPlugins"], saved
            check("a profile's switch is saved through /api/profiles/save with the name and the lists only", profile_switches)

            def back_to_overview():
                page.locator("#p-back").click()
                expect(page.locator("#st-need")).to_be_visible()
                expect(page.locator("#p-old")).to_be_hidden()
            check("Back to the overview leaves the switches editor", back_to_overview)

            def skills():
                page.locator("#tab-skills").click()
                expect(page.locator("#view-skills")).to_be_visible()
                expect(page.locator("#sk-tree .sk-row.k-source").first).to_be_visible()
                text = page.inner_text("#sk-tree")
                assert "notes" not in text, "an installed copy shows only under All sources"
                page.locator("#sk-mine button", has_text="All sources").click()
                text = page.inner_text("#sk-tree")
                for want in ("notes", "my-env", "Your skills"):
                    assert want in text, (want, text)
                expect(page.locator("#sk-acct .dd-btn")).to_contain_text("~/.claude")
                assert page.locator("#sk-machine").is_hidden()
                assert "Ask Claude" not in page.content()
                page.locator("#sk-tree .sk-row", has_text="house-style").first.click()
                expect(page.locator("#sk-pane")).to_contain_text("house-style")
                page.screenshot(path=os.path.join(SHOTS, "skills.png"), full_page=True)
            check("Skills shows this computer's sources, the account picker and a reading pane, with no Ask", skills)

            def skills_preview():
                rows = page.locator("#sk-tree .sk-row.k-source", has_text="notes")
                tg = rows.first.locator(".tgl")
                if tg.count() == 0:
                    raise AssertionError("no switch on the notes row")
                tg.first.click()
                expect(page.locator("#sk-pend")).to_be_visible()
                time.sleep(0.4)
                ops = [w["skills_op"] for w in writes() if "skills_op" in w]
                assert ops and ops[-1]["op"] == "preview" and ops[-1]["changes"][0]["kind"] == "plugin", ops
            check("a plugin switch in Skills stages a change and asks for a preview first", skills_preview)

            def accounts():
                page.locator("#mode-accounts").click()
                expect(page.locator("#ac-card")).to_be_visible()
                assert page.locator("#sk-main").is_hidden()
                expect(page.locator("#ac-only button[aria-pressed=true]")).to_contain_text("Needs attention")
                expect(page.locator("#ac-mcp table")).to_be_visible()
                assert page.locator("#ac-plugin").count() == 0, "plugins show under Needs attention"
                heads = page.locator("#ac-mcp thead th").all_inner_texts()
                assert any("@work" in h and "~/.claude-work" in h for h in heads), heads
                assert any("@main" in h and "profile personal" in h for h in heads), heads
                assert not any("~/.claude-tool" in h for h in heads), heads
                expect(page.locator("#ac-notes")).to_contain_text("~/.claude-tool is left out")
                page.locator("#ac-only button", has_text="Everything").click()
                expect(page.locator("#ac-plugin table")).to_be_visible()
                expect(page.locator("#n-differ")).to_contain_text("15 differences")
                row = page.locator("#ac-plugin tbody tr", has_text="lint")
                assert row.locator(".ac-tag").all_inner_texts() == ["off", "off", "on", "not installed"], row.inner_text()
                assert page.locator("#ac-skill tbody tr:not(.ac-diff)").count() >= 1
                page.locator("#ac-only button", has_text="Only differences").click()
                assert page.locator("tr:not(.ac-diff) td").count() == 0, "a row that agrees shows under Only differences"
                expect(page.locator("#ac-notes")).to_contain_text("could not be read")
                page.locator("#ac-only button", has_text="Needs attention").click()
                page.screenshot(path=os.path.join(SHOTS, "accounts.png"), full_page=True)
            check("Accounts side by side opens on what needs attention, one column per login, and leaves out a folder nobody signed in to", accounts)

            def cleanups():
                expect(page.locator("#cu-card")).to_be_visible()
                expect(page.locator("#cu-card .cu-item[data-kind]")).to_have_count(5)
                expect(page.locator("#cu-card .ac-rec")).to_have_count(5)
                page.locator("[data-pick=personal]").click()
                expect(page.locator(".cu-list label")).to_have_count(2)
                cal = page.locator(".cu-list label", has_text="claude.ai Calendar")
                expect(cal).to_contain_text("kept: you may sign in to it later")
                assert not cal.locator("input").is_checked()
                expect(page.locator("[data-stage-hide=personal]")).to_have_text("Stage 1 to hide")
                page.locator("[data-stage-hide=personal]").click()
                bar = page.inner_text("#ac-bar")
                assert "1 change not saved. Nothing has changed yet." in bar, bar
                assert "claude.ai Boards is hidden in profile personal." in bar and "deniedMcpServers" in bar and "Undo:" in bar, bar
                assert not [w for w in writes() if "/api/accounts/save" in w], writes()
                page.locator("#ac-revert").click()
                expect(page.locator("#ac-bar")).to_have_count(0)
                # a label's menu: the recommended action first, with its why
                page.locator("tr[data-row=wiki] .ac-btn").click()
                first = page.locator("#ac-menu .ac-mi").first
                expect(first).to_contain_text("Remove from this login")
                expect(first).to_contain_text("Recommended")
                expect(first).to_contain_text("Why: It gives no tools")
                first.click()
                expect(page.locator("tr[data-row=wiki] .ac-staged")).to_have_text("will remove")
                page.locator("tr[data-row=ide] .ac-btn").click()
                expect(page.locator("#ac-menu .ac-mi").first).to_contain_text("Leave it")
                page.keyboard.press("Escape")
                expect(page.locator("#ac-menu")).to_have_count(0)
                page.locator("tr[data-row=tracker] .ac-btn").first.click()
                expect(page.locator("#ac-menu .ac-mi").first).to_contain_text("Sign in")
                expect(page.locator("#ac-menu .ac-mi").first).to_contain_text("@work has tracker signed in")
                page.locator("#ac-menu .ac-mi").first.click()
                expect(page.locator("#ac-menu .ac-how")).to_contain_text("Type /mcp, pick tracker")
                assert not [w for w in writes() if "/api/accounts/save" in w], writes()  # sign-in only shows steps
                page.keyboard.press("Escape")
                # undo paths: a hidden server shows again, a removed entry comes back
                page.locator("#ac-only button", has_text="Hidden").click()
                page.locator("tr[data-row='claude.ai Old'] .ac-btn").click()
                page.locator("#ac-menu .ac-mi", has_text="Show again").click()
                expect(page.locator("tr[data-row='claude.ai Old'] .ac-staged")).to_have_text("will show again")
                page.locator("[data-addback=old-notes]").click()
                page.locator("[data-stage-remove=wiki]").is_disabled()
                bar = page.inner_text("#ac-bar")
                assert "3 changes not saved" in bar and "shows again in profile personal" in bar and "old-notes comes back" in bar, bar
                page.screenshot(path=os.path.join(SHOTS, "accounts-staged.png"), full_page=False)
                page.locator("#ac-save").click()
                time.sleep(0.5)
                got = [w["/api/accounts/save"] for w in writes() if "/api/accounts/save" in w]
                assert got and sorted(got[-1]["changes"], key=lambda c: c["kind"]) == [
                    {"kind": "addback", "id": "r1old"}, {"kind": "remove", "login": "~/.claude-work", "server": "wiki"},
                    {"kind": "show", "profile": "personal", "server": "claude.ai Old"}], got
                expect(page.locator("#ac-bar")).to_have_count(0)
                page.locator("#mode-tree").click()
                expect(page.locator("#sk-main")).to_be_visible()
                expect(page.locator("#cu-card")).to_be_hidden()
            check("Clean-ups: a pick list stages hides, a label's menu puts the recommended action first, sign-in only shows steps, Show again and Add back undo, Save sends only names", cleanups)

            def dark():
                page.emulate_media(color_scheme="dark")
                page.locator("#tab-clusters").click()
                card = style(page, ".card", "backgroundColor", "color")
                body = style(page, "body", "backgroundImage", "backgroundColor")
                print("      dark system: card", card, "body bg", [v[:60] for v in body])
                assert card[0] == "rgb(255, 255, 255)", card
                page.screenshot(path=os.path.join(SHOTS, "clusters-dark.png"), full_page=True)
            check("dark system: the page stays light", dark)

            def phone():
                page.emulate_media(color_scheme="light")
                page.set_viewport_size({"width": 390, "height": 844})
                time.sleep(0.2)
                assert page.evaluate("document.documentElement.scrollWidth") <= 390, "sideways scroll"
                hs = [box(page, "#clusters [data-open]", i)["h"] for i in range(5)] + [box(page, ".ask button")["h"], box(page, ".tabs button")["h"]]
                print("      390 px target heights:", hs)
                assert min(hs) >= 44, hs
                page.screenshot(path=os.path.join(SHOTS, "clusters-390.png"), full_page=True)
                page.locator("#tab-sessions").click()
                assert page.evaluate("document.documentElement.scrollWidth") <= 390, "sideways scroll in Sessions"
                hs = [box(page, "#s-rows [data-open]", i)["h"] for i in range(6)]
                assert min(hs) >= 44, hs
                page.screenshot(path=os.path.join(SHOTS, "sessions-390.png"), full_page=True)
                for tab in ("profiles", "skills"):
                    page.locator("#tab-" + tab).click()
                    time.sleep(0.3)
                    assert page.evaluate("document.documentElement.scrollWidth") <= 390, "sideways scroll in " + tab
                    page.screenshot(path=os.path.join(SHOTS, tab + "-390.png"), full_page=True)
                page.locator("#mode-accounts").click()
                time.sleep(0.3)
                assert page.evaluate("document.documentElement.scrollWidth") <= 390, "sideways scroll in accounts"
                page.screenshot(path=os.path.join(SHOTS, "accounts-390.png"), full_page=True)
                page.locator("#mode-tree").click()
            check("390 px: no sideways scroll and 44 px targets", phone)

            def quiet():
                assert not errors, errors
                assert hosts == {"127.0.0.1:%d" % PORT}, hosts
            check("no console error and no request to another host", quiet)
            b.close()
    finally:
        proc.terminate()
        proc.wait(timeout=5)
    failed = [r for r in results if not r[1]]
    print("\n%d checks, %d failed. Screenshots and fixtures: %s" % (len(results), len(failed), OUT))
    return len(failed)


if __name__ == "__main__":
    import urllib.error  # noqa: E402
    sys.exit(main())
