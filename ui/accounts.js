"use strict";
// Accounts side by side (GET /api/accounts, fleet_accounts.py and fleet_cleanup.py): one column per Claude login of
// this computer, one row per plugin, MCP server and skill, the rows whose logins do not agree marked, and the
// clean-ups: a "needs sign-in" or "failed" label is a button with what can be done about it, the suggested clean-ups
// sit in a card above, and every change waits in a bar until Save (POST /api/accounts/save). It reads when its view
// first opens, on Refresh and after a Save; nothing polls. Loaded after kit.js and skills.js, so el(), $(), getJSON(),
// post() and flash() are there. Every value reaches the page through textContent, never as markup.

(() => {
const AC = { data: null, loading: false, filter: null, mode: "tree", staged: new Map(), busy: false, open: new Set(), ticks: new Map() };
try { AC.mode = localStorage.getItem("fleet-skills-mode") || "tree"; } catch (e) { /* private mode */ }
const GROUPS = [["plugin", "Plugins", "Installed for the login, and on or off in its settings."],
  ["mcp", "MCP servers", "What claude mcp list reports for the login, with the servers its settings deny. Press a yellow or red label to fix that one entry."],
  ["skill", "Skills", "How each skill loads for the login."]];
// word -> tone: ok (has it), mid (has it, but limited), warn (listed but not working), off (lacks it)
const TONE = { "on": "ok", "connected": "ok", "every session": "ok", "name only": "mid", "typed only": "mid",
  "needs sign-in": "warn", "failed": "warn", "warning": "warn", "unknown": "warn",
  "off": "off", "denied": "off", "absent": "off", "not installed": "off" };
const BAD = (w) => w === "needs sign-in" || w === "failed";

// ---- facts about a cell

const D = () => AC.data || {};
const cmdOf = (login) => (D().commands || {})[login] || login;
const profiles = () => D().profiles || [];
const prefOf = (login) => profiles().filter((p) => p.login === login);
const entryOf = (login, server) => ((D().entries || {})[login] || {})[server];
const isConnector = (server) => server.startsWith("claude.ai ");
const sugg = () => D().suggestions || [];
const signFor = (server, login) => sugg().find((s) => s.kind === "sign-in" && s.server === server && s.login === login);
const removeFor = (server, login) => sugg().find((s) => s.kind === "remove-many" && s.server === server && s.logins.includes(login));
const keepOf = (profile, server) => { const k = (D().keep || {})[profile]; return k && k.names.includes(server) ? (k.why || "it is on the keep list") : ""; };
const hiddenIn = (server) => profiles().filter((p) => p.hidden.includes(server)).map((p) => p.name);
// hidden for a login: hidden in a profile whose preferred start command uses that login
const hiddenFor = (server, login) => prefOf(login).filter((p) => p.hidden.includes(server)).map((p) => p.name);
const key = (c) => c.kind === "addback" ? "addback|" + c.id : c.kind === "remove" ? "remove|" + c.login + "|" + c.server : c.kind + "|" + c.profile + "|" + c.server;
const staged = (c) => AC.staged.has(key(c));

function stage(...cs) {
  for (const c of cs) {
    const opposite = c.kind === "hide" ? { ...c, kind: "show" } : c.kind === "show" ? { ...c, kind: "hide" } : null;
    if (opposite && AC.staged.has(key(opposite))) AC.staged.delete(key(opposite)); else AC.staged.set(key(c), c);
  }
  render();
}

// ---- what a label can do

function actions(r, login) {
  const w = r.cells[login], s = r.label, out = [], ent = entryOf(login, s), pref = prefOf(login);
  if (ent && ent.local) out.push({ info: true, t: "Leave it", l: "It is a server on this computer. It answers only while its app runs." });
  const sign = signFor(s, login);
  if (w === "needs sign-in") {
    const kept = pref.map((p) => keepOf(p.name, s)).find(Boolean);
    out.push({ kind: "how", t: "Sign in…", l: isConnector(s) ? "Shows how to connect it on claude.ai. Fleet cannot sign in for you." : "Shows how to sign in with /mcp. Fleet cannot sign in for you.",
      rec: sign ? sign.why : kept ? kept.charAt(0).toUpperCase() + kept.slice(1) + "." : "" });
  }
  const ordered = pref.concat(profiles().filter((p) => !pref.includes(p)));
  for (const p of ordered) {
    if (p.hidden.includes(s)) continue;
    const rec = pref.includes(p) && w === "needs sign-in" && !sign && !keepOf(p.name, s) && !(ent && ent.local)
      ? "Nobody signed in to it, so it gives no tools in sessions of profile " + p.name + "." : "";
    out.push({ kind: "hide", profile: p.name, t: "Hide in profile " + p.name, l: "Sessions in profile " + p.name + " stop listing it. The login keeps it.", rec });
  }
  if (ent) {
    const rm = removeFor(s, login);
    out.push({ kind: "remove", t: "Remove from this login", l: "Deletes the entry from " + login + ", so every folder loses it. Fleet keeps a copy for Add back.",
      rec: rm && !ent.local ? rm.why.split(". ")[0] + "." : "" });
  }
  return out.sort((a, b) => (b.info ? 2 : b.rec ? 1 : 0) - (a.info ? 2 : a.rec ? 1 : 0));
}

function howSteps(server, login) {
  const cmd = cmdOf(login), start = cmd.startsWith("@") ? cmd : "CLAUDE_CONFIG_DIR=" + login + " claude";
  if (isConnector(server)) return ["Open claude.ai in a browser signed in to the account of " + cmd + ".",
    "Go to Settings, then Connectors, and connect " + server.slice("claude.ai ".length) + ".", "Come back here and press Refresh."];
  return ["Start Claude with " + start + ".", "Type /mcp, pick " + server + " and press Enter.",
    "Your browser opens the sign-in. When it says done, press Refresh here."];
}

// ---- the menu on a label

function closeMenu() { const m = $("ac-menu"); if (m) m.remove(); }
document.addEventListener("mousedown", (e) => { if (!e.target.closest("#ac-menu") && !e.target.closest(".ac-btn")) closeMenu(); });

function placeMenu(m, btn) {
  const rc = btn.getBoundingClientRect(), mw = m.offsetWidth, mh = m.offsetHeight;
  m.style.left = Math.max(8, Math.min(rc.left, innerWidth - mw - 8)) + "px";
  m.style.top = (rc.bottom + mh + 8 < innerHeight ? rc.bottom + 4 : Math.max(8, rc.top - mh - 4)) + "px";
}

function menuKeys(m, btn) {
  m.addEventListener("keydown", (e) => {
    const bs = [...m.querySelectorAll("button")], i = bs.indexOf(document.activeElement);
    if (e.key === "Escape") { e.preventDefault(); closeMenu(); btn.focus(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); bs[(i + 1) % bs.length].focus(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); bs[(i - 1 + bs.length) % bs.length].focus(); }
    else if (e.key === "Tab") closeMenu();
  });
}

function openMenu(btn, head, items) {
  closeMenu();
  const m = el("div", { class: "ac-menu", id: "ac-menu", role: "menu", "aria-label": head }, el("div", { class: "ac-menu-h" }, head), ...items);
  document.body.append(m);
  placeMenu(m, btn);
  menuKeys(m, btn);
  const first = m.querySelector("button"); if (first) first.focus();
}

function item(a, onPick) {
  const kids = [el("b", {}, a.t, a.rec ? el("span", { class: "ac-rec" }, "Recommended") : null), el("span", { class: "ac-l" }, a.l)];
  if (a.rec) kids.push(el("span", { class: "ac-l ac-why" }, "Why: " + a.rec));
  if (a.info) return el("div", { class: "ac-mi ac-info" }, ...kids);
  return el("button", { type: "button", class: "ac-mi", role: "menuitem", click: () => onPick(a) }, ...kids);
}

function cellMenu(btn, r, login) {
  const head = r.label + " · " + cmdOf(login);
  openMenu(btn, head, actions(r, login).map((a) => item(a, (x) => {
    if (x.kind === "how") return showHow(btn, r.label, login);
    closeMenu();
    if (x.kind === "hide") stage({ kind: "hide", profile: x.profile, server: r.label });
    else if (x.kind === "remove") stage({ kind: "remove", login, server: r.label });
  })));
}

function showHow(btn, server, login) {
  closeMenu();
  const close = el("button", { type: "button", class: "act", click: () => { closeMenu(); btn.focus(); } }, "Close");
  const m = el("div", { class: "ac-menu", id: "ac-menu", role: "dialog", "aria-label": "How to sign in to " + server },
    el("div", { class: "ac-menu-h" }, "Sign in to " + server + " for " + cmdOf(login)),
    el("p", { class: "ac-how-lead" }, "You do this step, once. Fleet cannot sign in for you."),
    el("ol", { class: "ac-how" }, ...howSteps(server, login).map((t) => el("li", {}, t))), el("div", { class: "ac-menu-btns" }, close));
  document.body.append(m);
  placeMenu(m, btn);
  menuKeys(m, btn);
  close.focus();
}

function hiddenMenu(btn, r, profile) {
  openMenu(btn, r.label + " · hidden in profile " + profile, [item(
    { kind: "show", t: "Show again", l: "Sessions in profile " + profile + " list it again. Its line goes from the profile's off list." },
    () => { closeMenu(); stage({ kind: "show", profile, server: r.label }); })]);
}

// ---- cells

const tag = (word, cls) => el("span", { class: "ac-tag " + (cls || "ac-" + (TONE[word] || "mid")) }, word);

function mcpCell(r, login) {
  const w = r.cells[login] || "unknown", s = r.label;
  const pend = [...AC.staged.values()].find((c) => c.server === s && ((c.kind === "remove" && c.login === login) || (c.kind === "hide" && prefOf(login).some((p) => p.name === c.profile))));
  if (pend) return el("td", { class: "ac-cell" }, tag(pend.kind === "hide" ? "will hide" : "will remove", "ac-staged"), el("span", { class: "ac-was" }, w));
  const hid = hiddenFor(s, login);
  if (hid.length && w !== "absent") {
    const showing = AC.staged.has(key({ kind: "show", profile: hid[0], server: s }));
    if (showing) return el("td", { class: "ac-cell" }, tag("will show again", "ac-staged"), el("span", { class: "ac-was" }, "hidden in " + hid[0]));
    const b = el("button", { type: "button", class: "ac-tag ac-off ac-btn", "aria-haspopup": "menu", "aria-label": "hidden in profile " + hid[0] + ": " + s + " for " + login + ". Open actions" }, "hidden");
    b.addEventListener("click", () => hiddenMenu(b, r, hid[0]));
    return el("td", { class: "ac-cell" }, b, el("span", { class: "ac-was" }, w + " · profile " + hid[0]));
  }
  if (!BAD(w)) return el("td", { class: "ac-cell" }, tag(w));
  const b = el("button", { type: "button", class: "ac-tag ac-" + (TONE[w] || "mid") + " ac-btn", "aria-haspopup": "menu", "aria-label": w + ": " + s + " for " + login + ". Open actions" }, w);
  b.addEventListener("click", () => cellMenu(b, r, login));
  return el("td", { class: "ac-cell" }, b);
}

const cell = (word) => el("td", { class: "ac-cell" }, tag(word));

// ---- rows and filters

const logins = () => (D().accounts || []).map((a) => a.name);
const needsAttention = (r) => r.group === "mcp" && logins().some((l) => BAD(r.cells[l]) && !hiddenFor(r.label, l).length);
const isHidden = (r) => r.group === "mcp" && hiddenIn(r.label).length > 0;

function filterButtons() {
  const rows = D().rows || [], att = rows.filter(needsAttention).length, hid = rows.filter(isHidden).length;
  const opts = [["attention", "Needs attention (" + att + ")"]];
  if (hid) opts.push(["hidden", "Hidden (" + hid + ")"]);
  opts.push(["diff", "Only differences"], ["all", "Everything"]);
  if (AC.filter === "hidden" && !hid) AC.filter = "diff";
  $("ac-only").replaceChildren(...opts.map(([v, label]) => el("button", { type: "button", "aria-pressed": String(AC.filter === v),
    click: () => { AC.filter = v; render(); } }, label)));
}

function table(g, label, rows, accts) {
  const head = el("tr", {}, el("th", { class: "ac-name", scope: "col" }, "Name"),
    ...accts.map((a) => {
      const p = prefOf(a.name).map((x) => "profile " + x.name).join(", ");
      return el("th", { scope: "col", title: a.shared.length ? "Same settings as " + a.shared.join(", ") : a.name },
        el("div", { class: "ac-acct" }, cmdOf(a.name)), el("div", { class: "ac-also dim" }, a.name + (p ? " · " + p : "")),
        a.shared.length ? el("div", { class: "ac-also dim" }, "settings shared with " + a.shared.join(", ")) : null);
    }));
  return el("table", { class: "ac-table", "aria-label": label, style: "min-width:" + (220 + 150 * accts.length) + "px" }, el("thead", {}, head),
    el("tbody", {}, ...rows.map((r) => {
      const hid = g === "mcp" ? hiddenIn(r.label) : [];
      return el("tr", { class: r.differs ? "ac-diff" : "", "data-row": r.label },
        el("th", { class: "ac-name", scope: "row" }, el("div", { class: "ac-t" }, r.label),
          r.sub ? el("div", { class: "ac-sub dim" }, r.sub) : null,
          hid.length ? el("div", { class: "ac-sub dim" }, "hidden in profile " + hid.join(", ")) : null),
        ...accts.map((a) => g === "mcp" ? mcpCell(r, a.name) : cell(r.cells[a.name] || "unknown")));
    })));
}

function render() {
  const d = AC.data, body = $("ac-body");
  if (!d) return;
  if (!AC.filter) AC.filter = (d.rows || []).some(needsAttention) ? "attention" : "diff";
  filterButtons();
  $("n-differ").textContent = d.differ + (d.differ === 1 ? " difference" : " differences");
  $("ac-notes").replaceChildren(...(d.notes || []).map((n) => el("p", { class: "dim" }, n)));
  const accts = d.accounts || [], blocks = [];
  for (const [g, label, hint] of GROUPS) {
    const all = (d.rows || []).filter((r) => r.group === g);
    if ((AC.filter === "attention" || AC.filter === "hidden") && g !== "mcp") continue;
    const rows = AC.filter === "attention" ? all.filter(needsAttention) : AC.filter === "hidden" ? all.filter(isHidden)
      : AC.filter === "diff" ? all.filter((r) => r.differs) : all;
    const n = all.filter((r) => r.differs).length;
    blocks.push(el("section", { class: "ac-group", id: "ac-" + g },
      el("div", { class: "ac-ghead" }, el("h4", {}, label), el("span", { class: "dim" }, AC.filter === "attention" || AC.filter === "hidden" ? rows.length + " shown" : n + " of " + all.length + " differ")),
      el("p", { class: "ac-hint dim" }, hint),
      rows.length ? el("div", { class: "ac-scroll" }, table(g, label, rows, accts))
        : el("p", { class: "ac-none dim" }, AC.filter === "attention" ? "Nothing needs attention." : all.length ? "Every login agrees." : "None.")));
  }
  if (AC.filter === "attention" || AC.filter === "hidden")
    blocks.push(el("p", { class: "ac-none dim" }, "Plugins and skills have nothing to fix here: press Only differences or Everything to compare them."));
  body.replaceChildren(...blocks);
  renderSuggestions();
  renderBar();
}

// ---- the suggested clean-ups

function rec(why) { return el("div", { class: "cu-why" }, el("b", {}, "Why: "), why); }

function hideMany(s) {
  if (!AC.ticks.has(s.id)) AC.ticks.set(s.id, new Map(s.items.map((i) => [i.name, !i.keep])));
  const ticks = AC.ticks.get(s.id), n = [...ticks.values()].filter(Boolean).length, isOpen = AC.open.has(s.id);
  const done = s.items.every((i) => !ticks.get(i.name) || staged({ kind: "hide", profile: s.profile, server: i.name })) && n > 0;
  const toggle = el("button", { type: "button", class: "act", "aria-expanded": String(isOpen), "data-pick": s.profile,
    click: () => { isOpen ? AC.open.delete(s.id) : AC.open.add(s.id); render(); } }, isOpen ? "Close the list" : "Choose which to hide…");
  const kids = [el("div", { class: "cu-acts" }, toggle, done ? el("span", { class: "dim" }, "Staged") : null)];
  if (isOpen) {
    const list = s.items.map((i) => {
      const cb = el("input", { type: "checkbox", "aria-label": i.name });
      cb.checked = !!ticks.get(i.name);
      cb.addEventListener("change", () => { ticks.set(i.name, cb.checked); render(); });
      return el("label", {}, cb, el("span", {}, i.name, i.keep ? el("span", { class: "cu-keep" }, "kept: " + (s.keepWhy || "on the keep list")) : null));
    });
    kids.push(el("div", { class: "cu-pick" },
      el("div", { class: "cu-pick-h" }, el("b", {}, "Hide in profile " + s.profile), el("span", { class: "dim" }, n + " of " + s.items.length + " ticked"), el("span", { class: "grow" }),
        el("button", { type: "button", class: "act", click: () => { for (const k of ticks.keys()) ticks.set(k, true); render(); } }, "Tick all"),
        el("button", { type: "button", class: "act primary", disabled: n === 0, "data-stage-hide": s.profile, click: () => {
          AC.open.delete(s.id);
          stage(...s.items.filter((i) => ticks.get(i.name) && !staged({ kind: "hide", profile: s.profile, server: i.name })).map((i) => ({ kind: "hide", profile: s.profile, server: i.name })));
        } }, "Stage " + n + " to hide")),
      el("div", { class: "cu-list" }, ...list)));
  }
  return kids;
}

function removeMany(s) {
  const cs = s.logins.map((l) => ({ kind: "remove", login: l, server: s.server })), done = cs.every(staged);
  return [el("div", { class: "cu-acts" }, el("button", { type: "button", class: "act", disabled: done, "data-stage-remove": s.server,
    click: () => stage(...cs.filter((c) => !staged(c))) }, done ? "Staged" : "Stage removing " + s.server + " from " + s.logins.length + (s.logins.length === 1 ? " login" : " logins")))];
}

function signIn(s) {
  const isOpen = AC.open.has(s.id);
  const kids = [el("div", { class: "cu-acts" }, el("button", { type: "button", class: "act", "aria-expanded": String(isOpen),
    click: () => { isOpen ? AC.open.delete(s.id) : AC.open.add(s.id); render(); } }, isOpen ? "Close" : "How to sign in"))];
  if (isOpen) kids.push(el("div", { class: "cu-how" }, el("b", {}, "You do this step, once. Fleet cannot sign in for you."),
    el("ol", {}, ...howSteps(s.server, s.login).map((t) => el("li", {}, t)))));
  return kids;
}

function renderSuggestions() {
  const card = $("cu-card"), d = AC.data, list = sugg(), gone = d.removed || [];
  if (!list.length && !gone.length) { card.hidden = true; return; }
  card.hidden = AC.mode !== "accounts";
  $("cu-n").textContent = String(list.length);
  const items = list.map((s, i) => el("div", { class: "cu-item", "data-kind": s.kind },
    el("span", { class: "cu-n" }, String(i + 1)),
    el("h5", {}, s.title, el("span", { class: "ac-rec" }, "Recommended")),
    el("p", {}, s.text), rec(s.why),
    ...(s.kind === "hide-many" ? hideMany(s) : s.kind === "remove-many" ? removeMany(s) : signIn(s))));
  if (gone.length) items.push(el("div", { class: "cu-item", id: "cu-removed" }, el("span", { class: "cu-n" }, "↶"),
    el("h5", {}, "Removed by Fleet"), el("p", {}, "Fleet keeps a copy of each entry it removed. Add back puts it back in its login."),
    el("ul", { class: "cu-gone" }, ...gone.map((g) => {
      const c = { kind: "addback", id: g.id, login: g.login, server: g.name }, on = staged(c);
      return el("li", {}, el("span", {}, el("b", {}, g.name), " from " + cmdOf(g.login) + (g.at ? ", " + new Date(g.at * 1000).toLocaleDateString() : "")),
        el("button", { type: "button", class: "act", disabled: on, "data-addback": g.name, click: () => stage(c) }, on ? "Staged" : "Add back"));
    }))));
  $("cu-body").replaceChildren(...items);
}

// ---- the staged-change bar, as on the Profiles tab

function describe(c) {
  if (c.kind === "hide") return [c.server + " is hidden in profile " + c.profile + ".",
    el("span", { class: "w" }, el("b", {}, "Writes: "), "{\"serverName\": \"" + c.server + "\"} into deniedMcpServers of profile " + c.profile + "'s settings, then a commit"),
    el("span", { class: "u" }, el("b", {}, "Undo: "), "pick Hidden above, press its “hidden” label and choose Show again")];
  if (c.kind === "show") return [c.server + " shows again in profile " + c.profile + ".",
    el("span", { class: "w" }, el("b", {}, "Writes: "), "its line goes from deniedMcpServers of profile " + c.profile + "'s settings, then a commit"),
    el("span", { class: "u" }, el("b", {}, "Undo: "), "hide it again from its label")];
  if (c.kind === "remove") return [c.server + " is removed from " + cmdOf(c.login) + ".",
    el("span", { class: "w" }, el("b", {}, "Writes: "), "claude mcp remove " + c.server + " -s user, for " + c.login + "; Fleet keeps a copy first"),
    el("span", { class: "u" }, el("b", {}, "Undo: "), "Add back, under Removed by Fleet")];
  return [c.server + " comes back in " + cmdOf(c.login) + ".", el("span", { class: "w" }, el("b", {}, "Writes: "), "the kept copy back into " + c.login + "/.claude.json"),
    el("span", { class: "u" }, el("b", {}, "Undo: "), "remove it again from its label")];
}

function renderBar() {
  const old = $("ac-bar");
  if (!AC.staged.size || AC.mode !== "accounts" || $("view-skills").hidden) { if (old) old.remove(); document.body.classList.remove("ac-has-bar"); roomForBar(); return; }
  const list = [...AC.staged.values()], items = [], byProf = {};
  for (const c of list) if (c.kind === "hide") (byProf[c.profile] = byProf[c.profile] || []).push(c);
  for (const [p, hs] of Object.entries(byProf)) {
    if (hs.length > 3) items.push(el("li", {}, hs.length + " servers are hidden in profile " + p + ": " + hs.map((c) => c.server).join(", ") + ".",
      el("span", { class: "w" }, el("b", {}, "Writes: "), hs.length + " lines into deniedMcpServers of profile " + p + "'s settings, then one commit"),
      el("span", { class: "u" }, el("b", {}, "Undo: "), "pick Hidden above, press a “hidden” label and choose Show again")));
    else items.push(...hs.map((c) => el("li", {}, ...describe(c))));
  }
  items.push(...list.filter((c) => c.kind !== "hide").map((c) => el("li", {}, ...describe(c))));
  const bar = el("div", { class: "st-bar" + (old ? "" : " st-new"), id: "ac-bar", role: "region", "aria-label": "Changes not saved" },
    el("div", { class: "grow" }, el("b", {}, AC.staged.size + (AC.staged.size === 1 ? " change" : " changes") + " not saved. Nothing has changed yet."), el("ul", {}, ...items)),
    el("div", { class: "bar-btns" }, el("button", { type: "button", class: "act", id: "ac-revert", disabled: AC.busy, click: () => { AC.staged.clear(); render(); } }, "Revert"),
      el("button", { type: "button", class: "act primary", id: "ac-save", disabled: AC.busy, click: save }, AC.busy ? "Saving…" : "Save")));
  if (old) old.replaceWith(bar); else document.body.append(bar);
  document.body.classList.add("ac-has-bar");
  roomForBar();
}

// The bar is fixed at the bottom: the page keeps that much room under its last row, and a row scrolled into view
// stops above the bar, so nothing under it is out of reach.
function roomForBar() {
  const bar = $("ac-bar"), h = bar ? bar.offsetHeight + 24 : 0;
  document.documentElement.style.scrollPaddingBottom = h ? h + "px" : "";
  document.body.style.setProperty("--ac-bar-room", h + "px");
}
addEventListener("resize", roomForBar);

async function save() {
  if (AC.busy || !AC.staged.size) return;
  AC.busy = true; renderBar();
  const changes = [...AC.staged.values()].map((c) => c.kind === "addback" ? { kind: "addback", id: c.id }
    : c.kind === "remove" ? { kind: "remove", login: c.login, server: c.server } : { kind: c.kind, profile: c.profile, server: c.server });
  try {
    const res = await post("/api/accounts/save", { changes });
    AC.staged.clear();
    const pushErr = (res.done || []).filter((x) => x.pushError).map((x) => "profile " + x.profile + " was committed but not pushed: " + x.pushError);
    const errs = (res.errors || []).concat(pushErr);
    flash("sk-msg", errs.length ? "Saved " + (res.done || []).length + ", not saved: " + errs.join("; ") : "Saved. Reading the logins again…", errs.length > 0);
    AC.busy = false;
    await load();
  } catch (e) {
    AC.busy = false;
    flash("sk-msg", "Nothing was saved: " + e.message, true);
    renderBar();
  }
}

// ---- reading and the view switch

function setMode(m) {
  AC.mode = m === "accounts" ? "accounts" : "tree";
  try { localStorage.setItem("fleet-skills-mode", AC.mode); } catch (e) { /* private mode */ }
  $("mode-tree").setAttribute("aria-pressed", String(AC.mode === "tree"));
  $("mode-accounts").setAttribute("aria-pressed", String(AC.mode === "accounts"));
  $("sk-main").hidden = AC.mode !== "tree";
  $("ac-card").hidden = AC.mode !== "accounts";
  $("cu-card").hidden = AC.mode !== "accounts" || !AC.data || (!sugg().length && !(AC.data.removed || []).length);
  closeMenu();
  renderBar();
  if (AC.mode === "accounts" && !AC.data && !$("view-skills").hidden) load();
}

async function load() {
  if (AC.loading) return;
  AC.loading = true;
  closeMenu();
  $("ac-body").replaceChildren(el("p", { class: "ac-none dim" }, "Reading every login (claude plugin list and claude mcp list for each; a few seconds)…"));
  try {
    AC.data = await getJSON("/api/accounts");
    AC.ticks.clear();
    render();
  } catch (e) {
    $("ac-body").replaceChildren(el("p", { class: "ac-none bad" }, "Could not read the logins: " + e.message));
  } finally {
    AC.loading = false;
  }
}

$("mode-tree").addEventListener("click", () => setMode("tree"));
$("mode-accounts").addEventListener("click", () => setMode("accounts"));
$("ac-refresh").addEventListener("click", load);
setMode(AC.mode);
// The Skills tab's opening (app.js calls window.loadSkills) also reads the logins when this view is the one shown.
const skillsLoad = window.loadSkills;
window.loadSkills = function () {
  if (typeof skillsLoad === "function") skillsLoad.apply(this, arguments);
  if (AC.mode === "accounts" && !AC.data) load();
  renderBar();
};
// Leaving the Skills tab takes the bar away; coming back brings it again. The staged changes stay.
new MutationObserver(() => renderBar()).observe($("view-skills"), { attributes: true, attributeFilter: ["hidden"] });
})();
