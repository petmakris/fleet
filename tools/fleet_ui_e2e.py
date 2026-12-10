"""End-to-end browser check of the fleet page, in Playwright's headless Chromium, against fixture JSON.

The server is this checkout's fleet_page.py with FLEET_PAGE_FIXTURES pointing at a scratch copy of
ui/fixtures (sessions.json and clusters.json, the shapes `fleet sessions --json` and `fleet cluster show
--json` give), so nothing touches a real session or ~/.claude. A write is recorded in the folder's writes.json
instead of acting. It drives the Clusters view, Open, the ask box's "sent, waiting" state, the Sessions view and
its State filter, light also when the system is dark, and 390 px, printing each PASS or FAIL and the computed styles it measured. The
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
