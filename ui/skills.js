"use strict";
// Skills: every Claude Code skill this computer can reach, as a tree of computer > source > skill > file > section >
// rule (GET /api/skills, fleet_skills.py). Restored on 12 December 2026 from the fleet page of 7 December, for this
// computer only. The page reads when the tab opens and when Refresh is pressed; nothing polls. Writes go through a
// preview first (POST /api/skills/op, fleet_skills_ctl.py): plugin and skill switches per account, a skill's
// description and files, undo and commit.
// Loaded after app.js, so el(), sicon(), ICONS, flash(), getJSON() and post() are there; it runs in its own scope.
// Every value reaches the page through textContent, never as markup.

(() => {
// Icons: Lucide 1.47.0 (ISC license), path data copied unchanged from lucide-react's icon files.
Object.assign(ICONS, {
  "zap": [["path", { d: "M15.914 4a1.5 1.5 0 00-2.474-1.561l-9 9A1.5 1.5 0 005.5 14h4.002a.5.5 0 01.471.666L8.086 20a1.5 1.5 0 002.475 1.56l9-9A1.5 1.5 0 0018.5 10h-3.997a.5.5 0 01-.472-.667z" }]],
  "file-text": [["path", { d: "M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z" }], ["path", { d: "M14 2v5a1 1 0 0 0 1 1h5" }], ["path", { d: "M10 9H8" }], ["path", { d: "M16 13H8" }], ["path", { d: "M16 17H8" }]],
  "file": [["path", { d: "M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z" }], ["path", { d: "M14 2v5a1 1 0 0 0 1 1h5" }]],
  "align-left": [["path", { d: "M21 5H3" }], ["path", { d: "M15 12H3" }], ["path", { d: "M17 19H3" }]],
  "table": [["path", { d: "M12 3v18" }], ["rect", { width: "18", height: "18", x: "3", y: "3", rx: "2" }], ["path", { d: "M3 9h18" }], ["path", { d: "M3 15h18" }]],
  "code": [["path", { d: "m16 18 6-6-6-6" }], ["path", { d: "m8 6-6 6 6 6" }]],
  "minus": [["path", { d: "M5 12h14" }]],
  "monitor": [["rect", { width: "20", height: "14", x: "2", y: "3", rx: "2" }], ["path", { d: "M8 21h8" }], ["path", { d: "M12 17v4" }]],
  "chevrons-up-down": [["path", { d: "m7 15 5 5 5-5" }], ["path", { d: "m7 9 5-5 5 5" }]],
  "chevrons-down-up": [["path", { d: "m7 20 5-5 5 5" }], ["path", { d: "m7 4 5 5 5-5" }]],
  "arrow-left": [["path", { d: "m12 19-7-7 7-7" }], ["path", { d: "M19 12H5" }]],
  "save": [["path", { d: "M15.2 3a2 2 0 0 1 1.4.6l3.8 3.8a2 2 0 0 1 .6 1.4V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z" }], ["path", { d: "M17 21v-7a1 1 0 0 0-1-1H8a1 1 0 0 0-1 1v7" }], ["path", { d: "M7 3v4a1 1 0 0 0 1 1h7" }]],
  "undo-2": [["path", { d: "M9 14 4 9l5-5" }], ["path", { d: "M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5a5.5 5.5 0 0 1-5.5 5.5H11" }]],
  "upload": [["path", { d: "M12 3v12" }], ["path", { d: "m17 8-5-5-5 5" }], ["path", { d: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" }]],
  "git-commit-horizontal": [["circle", { cx: "12", cy: "12", r: "3" }], ["path", { d: "M3 12h6" }], ["path", { d: "M15 12h6" }]],
  "package": [["path", { d: "M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z" }], ["path", { d: "M12 22V12" }], ["path", { d: "m3.3 7 7.703 4.734a2 2 0 0 0 1.994 0L20.7 7" }], ["path", { d: "m7.5 4.27 9 5.15" }]],
});

const KIND = {  // node kind -> icon, word
  machine: ["monitor", "Machine"], source: ["package", "Source"], skill: ["zap", "Skill"], file: ["file-text", "File"],
  sec: ["align-left", "Section"], rule: ["circle-dot", "Rule"], para: ["align-left", "Text"], table: ["table", "Table"],
  row: ["minus", "Row"], code: ["code", "Code"],
};
const SOURCE_WORD = { "plugin": "Plugin", "profile plugin dir": "Profile dir", "user skills": "User skills", "project skills": "Project skills" };
const SHOWN_MAX = 1500;
const SK = { data: null, nodes: [], byId: new Map(), open: new Set(), sel: null, q: "", loading: false, from: null,
  acct: "", launch: "default", pending: new Map(), prev: new Map(), prevBusy: false, said: null, edit: null };
const stored = (k, d) => { try { return localStorage.getItem(k) || d; } catch (e) { return d; } };
SK.acct = stored("fleet-skills-acct", "");
SK.launch = stored("fleet-skills-launch", "default");
SK.files = stored("fleet-skills-files", "skill");
SK.machine = stored("fleet-skills-machine", "");   // the one machine the tree shows
SK.mine = stored("fleet-skills-mine", "mine");      // "mine": sources you can change; "all": also installed copies of others' plugins  // "skill": a skill shows only its SKILL.md; "all": every file
let storedSel = "";
try { storedSel = localStorage.getItem("fleet-skills-sel") || ""; } catch (e) { /* private mode */ }
try { SK.open = new Set(JSON.parse(localStorage.getItem("fleet-skills-open2") || "[]")); } catch (e) { /* private mode */ }
let storedOpen = SK.open.size > 0;
const skmsg = (text, bad) => flash("sk-msg", text, bad);
const narrow = () => matchMedia("(max-width: 860px)").matches;
const saveOpen = () => { try { localStorage.setItem("fleet-skills-open2", JSON.stringify([...SK.open])); } catch (e) { /* private mode */ } };

function index(list, parent, depth) {
  const used = new Set();
  for (const n of list) {
    let id = (parent ? parent.id + "›" : "") + n.t;
    while (used.has(id)) id += "·";
    used.add(id);
    n.id = id; n.p = parent; n.d = depth; n.c = n.c || [];
    n.trail = (parent ? parent.trail : []).concat(n.t);
    n.hay = (n.t + " " + (n.x || "") + " " + (n.kind || "")).toLowerCase();
    SK.nodes.push(n); SK.byId.set(id, n);
    index(n.c, n, depth + 1);
  }
}
const total = (n) => (n.tot === undefined ? (n.tot = n.c.reduce((a, c) => a + 1 + total(c), 0)) : n.tot);
const skillCount = () => SK.nodes.filter((n) => n.k === "skill" && rootOf(n) === shownMachine() && !(SK.mine === "mine" && external(n.p))).length;

// ---- accounts, modes and cost: the numbers come from the machine's scan (fleet_skills.py), never from the page.
const MODE_WORD = { on: "Every session", name: "Name only", typed: "Typed only", off: "Off" };
const MODE_TAG = { on: ["Every session", "every", "Its description is in every session"], name: ["Name only", "name", "Only its name is in every session"],
  typed: ["Typed only", "typed", "Runs only when typed: its description is not in the session"], off: ["Off", "off", "Not in the session and not in the / menu"] };
const fmtTok = (n) => (n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n));
const isPlugin = (src) => src.kind === "plugin" || src.kind === "profile plugin dir";
const cfgOf = (m) => (m.configs || []).find((c) => c.name === SK.acct || (c.shared || []).includes(SK.acct)) || null;
const rootOf = (n) => { let a = n; while (a.p) a = a.p; return a; };
const pkey = (m, kind, cfg, what) => [m.t, kind, cfg, what].join("|");
function sourceOn(src, cfg) {  // pending value first
  const m = rootOf(src), pv = SK.pending.get(pkey(m, "plugin", cfg.name, src.pid));
  return pv ? pv.ch.on : src.on[cfg.name];
}
function modeOf(sk, cfg) {
  const m = rootOf(sk), pv = SK.pending.get(pkey(m, "mode", cfg.name, sk.path));
  return pv ? pv.ch.mode : sk.mode[cfg.name];
}
const loadedBy = (src, m) => {  // is this source in the chosen launch profile's plugin folders
  const l = (m.launches || []).find((x) => x.name === SK.launch);
  return !(src.kind === "profile plugin dir" && l && !l.dirs.includes(src.key)) && !(l && src.pinned && src.pinned.includes(l.name));
};
// Tokens a row adds to every session of the chosen account, as the scan computed them, with staged changes counted.
function tokensOf(n, cfgIn) {
  const m = rootOf(n), cfg = cfgIn || cfgOf(m);
  if (!cfg) return null;
  if (n.k === "skill") {
    const src = n.p;
    if (!sourceOn(src, cfg)) return 0;
    const md = modeOf(n, cfg);
    return md === "on" ? n.tl : md === "name" ? n.tn : 0;
  }
  if (n.k === "source") {
    if (n.kind === "project skills") return null;
    if (!loadedBy(n, m)) return null;
    return n.c.reduce((a, x) => a + tokensOf(x, cfg), 0);
  }
  if (n.k === "machine") {
    const t = (m.totals || {})[cfg.name];
    return t && t[SK.launch] !== undefined ? t[SK.launch] : null;
  }
  return null;
}
const tokText = (n) => { const t = tokensOf(n); return t === null ? "" : "~" + fmtTok(t); };
// A row adds nothing to a session of the chosen account and launch: its plugin is off, or the launch does not load it.
function quiet(n) {
  const m = rootOf(n), cfg = cfgOf(m);
  let src = n.k === "machine" ? null : n;
  while (src && src.k !== "source") src = src.p;
  if (!src || !cfg) return false;
  return (src.kind === "plugin" && !sourceOn(src, cfg)) || !loadedBy(src, m);
}
// A machine's sources in the order that answers "what fills my sessions": the ones that cost tokens first, the most
// first; then the ones that cost nothing in every session (project skills); plugins that are off or not loaded last.
function ordered(list) {
  if (!list.length || list[0].k !== "source") return list;
  const rank = (s) => (quiet(s) ? 2 : tokensOf(s) === null ? 1 : 0);
  return list.map((s, i) => [s, i, rank(s), tokensOf(s) || 0]).sort((a, b) => a[2] - b[2] || b[3] - a[3] || a[1] - b[1]).map((x) => x[0]);
}
// The share of the machine's total a row's tokens are, for the bar under the number (0 to 100).
function shareOf(n) {
  if (n.k !== "skill" && n.k !== "source") return 0;
  const src = n.k === "source" ? n : n.p;
  if (tokensOf(src) === null) return 0;  // project skills load only in their folder: not part of the machine's total
  const t = tokensOf(n), all = tokensOf(rootOf(n));
  return t && all ? Math.max(2, Math.round((100 * t) / all)) : 0;
}

// What Claude reads of a thing, and when.
function readTag(n) {
  const cfg = cfgOf(rootOf(n));
  if (n.k === "skill") {
    if (cfg && !sourceOn(n.p, cfg)) return ["Plugin off", "off", "The plugin is off for this account, so the description is not in a session"];
    if (cfg) return MODE_TAG[modeOf(n, cfg)];
    return n.typed ? MODE_TAG.typed : MODE_TAG.on;
  }
  if (n.k === "file") {
    if (n.load === "called") return ["When called", "called", "Read when the skill is called"];
    if (n.load === "opened") return ["When pointed to", "opened", "Read when the skill points to it"];
    return ["Script or asset", "file", "Not read as instructions"];
  }
  if (n.k === "source") {
    if (n.kind === "profile plugin dir") return ["Profile: " + (n.profiles || []).join(", "), "opened", "Loaded by the launch profile " + (n.profiles || []).join(", ")];
    if (n.kind === "project skills") return ["In that folder", "opened", "Listed only in sessions started in that folder"];
    if (n.kind === "user skills") return ["Your skills", "every", "Loaded in every session of the accounts that use this folder"];
    if (n.kind === "plugin") return cfg ? (sourceOn(n, cfg) ? ["Enabled", "every", "The plugin is enabled for this account"] : ["Disabled", "off", "The plugin is installed and disabled for this account"]) : null;
  }
  return null;
}
const sizeText = (n) => {
  if (n.kb === undefined || (n.k !== "file" && n.k !== "skill")) return "";
  if (n.b !== undefined && n.b < 1024) return n.b + " B";  // a small file is not "0 KB"
  return n.kb === 0 ? "under 0.1 KB" : n.kb + " KB";
};
// **bold** and `code` in a row's text are shown as bold and code, built as elements, never as markup.
const inline = (text) => text.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/).map((p) => (p.length > 4 && p.startsWith("**") ? el("b", {}, p.slice(2, -2)) : p.length > 2 && p.startsWith("`") ? el("code", {}, p.slice(1, -1)) : p));
const kindWord = (n) => (n.k === "source" ? SOURCE_WORD[n.kind] || "Source" : KIND[n.k][1]);

// A row inside a skill's side file (anything but SKILL.md) is left out while the view shows SKILL.md only.
function hiddenFile(n) {
  if (SK.files === "all") return false;
  for (let a = n; a; a = a.p) if (a.k === "file") return a.t !== "SKILL.md";
  return false;
}
// The machine the tree shows, and whether a source is someone else's plugin (an installed copy you cannot change).
const shownMachine = () => (SK.data ? SK.data.machines.find((m) => m.t === SK.machine) || SK.data.machines[0] : null);
const external = (src) => src.k === "source" && src.kind === "plugin" && (src.own === undefined ? !!src.ro : !src.own);
function shownList(list) {
  if (list.length && list[0].k === "machine") { const m = shownMachine(); return m ? m.c : []; }
  return list;
}
function filtered(list) {
  return ordered(shownList(list)).filter((x) => !(SK.mine === "mine" && external(x)));
}
function terms() { return SK.q.toLowerCase().split(/\s+/).filter(Boolean); }
function hl(text, words) {
  if (!words.length) return [text];
  const re = new RegExp("(" + words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")", "ig");
  return text.split(re).map((part, i) => (i % 2 ? el("mark", {}, part) : part));
}
const tag = (r) => (r ? el("span", { class: "sk-tag sk-" + r[1], title: r[2] }, r[0]) : null);
// When Claude reads a row, and the control that changes it in the same place: a plugin's switch with its word, a
// skill's menu with the words of its tag. A skill that cannot change here (its plugin is off, or it is a read-only
// copy) shows only its tag, so nothing looks like a control that is not one.
function stateCell(n) {
  const cfg = cfgOf(rootOf(n)), r = readTag(n);
  if (!cfg) return tag(r);
  if (n.k === "source" && isPlugin(n)) return el("span", { class: "sk-state" }, modeSelect(n, "sk-sw"), tag(r));
  if (n.k === "skill" && sourceOn(n.p, cfg) && !modeOptions(n).locked) return modeSelect(n, "sk-mode");
  return tag(r);
}

function rowEl(n, searching, words, stop) {
  const kids = n.c.some((c) => !hiddenFile(c)), isOpen = searching ? kids : SK.open.has(n.id);
  const k = KIND[n.k];
  const tog = el("span", { class: "sk-chev" + (kids ? "" : " none"), "data-t": "1" }, kids ? sicon(isOpen ? "chevron-down" : "chevron-right") : null);
  const name = el("span", { class: "sk-t" }, ...hl(n.t, words));
  const nm = el("div", { class: "sk-nm", style: "--d:" + Math.max(0, n.d - 1) }, tog, sicon(k[0], "sk-ic"), name, n.k === "source" && n.version ? el("span", { class: "sk-ver" }, n.version.slice(0, 12)) : null);
  const share = shareOf(n);
  const row = el("div", { class: "sk-row k-" + n.k + (SK.sel === n ? " sel" : "") + (quiet(n) ? " quiet" : ""), role: "treeitem", "data-id": n.id, "aria-level": n.d + 1, "aria-selected": SK.sel === n ? "true" : "false", "aria-expanded": kids ? String(isOpen) : null, tabindex: n === stop ? "0" : "-1" },
    nm, el("div", { class: "sk-kind" }, el("span", { class: "w" }, kindWord(n))), el("div", { class: "sk-read" }, stateCell(n)),
    el("div", { class: "sk-num sk-tok" + (share ? " bar" : ""), style: share ? "--share:" + share + "%" : null, title: share ? share + "% of what every session on " + rootOf(n).t + " loads from skills" : "" }, tokText(n)),
    el("div", { class: "sk-num" }, sizeText(n)), el("div", { class: "sk-num" }, kids ? String(total(n)) : ""));
  if (pendingOn(n)) row.classList.add("pending");
  return row;
}

function visibleRows() {
  const words = terms();
  if (words.length) {
    const hit = new Set();
    let n = 0;
    for (const x of SK.nodes) {
      if (rootOf(x) !== shownMachine() || x.k === "machine" || hiddenFile(x)) continue;
      let src = x; while (src.p && src.k !== "source") src = src.p;
      if (SK.mine === "mine" && external(src)) continue;
      if (words.every((w) => x.hay.includes(w))) { n++; for (let a = x; a; a = a.p) hit.add(a); }
    }
    const out = [];
    const walk = (list) => { for (const x of filtered(list)) { if (!hit.has(x)) continue; out.push(x); if (out.length > SHOWN_MAX) return; walk(x.c); } };
    walk(SK.data.machines);
    return { rows: out, searching: true, matches: n, words };
  }
  const out = [];
  const walk = (list) => { for (const x of filtered(list)) { if (hiddenFile(x)) continue; out.push(x); if (SK.open.has(x.id)) walk(x.c); } };
  walk(SK.data.machines);
  return { rows: out, searching: false, matches: 0, words };
}

// ---- staged changes: nothing is written until the review has been confirmed (POST /api/skills/op, fleet_skills_ctl.py)
function pendingOn(n) {
  const m = rootOf(n);
  for (const v of SK.pending.values()) {
    if (v.m !== m.t) continue;
    const c = v.ch;
    if (n.k === "source" && c.id === n.pid) return true;
    if (n.k === "skill" && c.kind === "setting" && c.id === n.p.pid && (n.uses || []).includes(c.key)) return true;
    if (n.k === "skill" && (c.skill === n.path || (c.kind === "file" && n.c.some((f) => f.path === c.path)))) return true;
    if (n.k === "file" && c.path === n.path) return true;
  }
  return false;
}
function modeOptions(s) {
  const src = s.p;
  if (isPlugin(src)) return src.ro ? { locked: "Installed copy of a plugin: Claude Code cannot switch one skill of a plugin (skillOverrides skips plugin skills), and the copy is replaced on update. Turn the plugin off instead. " + src.ro } : { opts: ["on", "typed"] };
  return { opts: ["on", "name", "typed", "off"].filter((o) => !(s.typed && src.ro && (o === "on" || o === "name"))) };
}
function modeSelect(n, cls, cfgIn) {
  const m = rootOf(n), cfg = cfgIn || cfgOf(m);
  if (!cfg || (n.k !== "skill" && !(n.k === "source" && n.kind === "plugin") && !(n.k === "source" && n.kind === "profile plugin dir"))) return null;
  let opts, val, locked = "", orig;
  if (n.k === "source") {  // a plugin is on or off: a switch, not a menu
    const on = sourceOn(n, cfg), was = !!n.on[cfg.name], word = "Plugin " + n.t + " for " + cfg.name;
    return toggleSwitch(word, on, (v) => stagePlugin(n, cfg, v), false, { cls: cls, changed: on !== was, stop: true, tip: on !== was ? "Staged: " + (on ? "on" : "off") : word + (on ? ": on" : ": off") });
  } else {
    const mo = modeOptions(n);
    locked = mo.locked || "";
    val = modeOf(n, cfg); orig = n.mode[cfg.name];
    opts = (mo.opts || [val]).map((o) => [o, MODE_WORD[o]]);
    if (!opts.some((o) => o[0] === val)) opts.unshift([val, MODE_WORD[val]]);
  }
  const word = (n.k === "source" ? "Plugin " : "Skill ") + n.t + " for " + cfg.name;
  const dot = el("span", { class: "sk-dot sk-" + (MODE_TAG[val] || MODE_TAG.on)[1] });
  const box = dropdown(word, val, opts.map((o) => ({ value: o[0], title: o[1], tip: (MODE_TAG[o[0]] || [])[2] })), (v) => (n.k === "source" ? stagePlugin(n, cfg, v === "on") : stageMode(n, cfg, v)),
    !!locked, dot, { cls: cls, changed: val !== orig, stop: true, tip: locked || (val !== orig ? "Staged: " + (MODE_WORD[val] || val) : (MODE_TAG[val] || [])[2] || word) });
  return box;
}
function stagePlugin(src, cfg, on) {
  const m = rootOf(src), key = pkey(m, "plugin", cfg.name, src.pid);
  if (src.on[cfg.name] === on) SK.pending.delete(key);
  else SK.pending.set(key, { m: m.t, ch: { kind: "plugin", cfg: cfg.name, id: src.pid, on } });
  changed();
}
function stageMode(sk, cfg, mode) {
  const m = rootOf(sk), key = pkey(m, "mode", cfg.name, sk.path);
  if (sk.mode[cfg.name] === mode) SK.pending.delete(key);
  else SK.pending.set(key, { m: m.t, ch: { kind: "mode", cfg: cfg.name, skill: sk.path, mode } });
  changed();
}
// A plugin setting's value for one account: what is staged, else what is saved, else nothing (the default applies).
const SET_SEP = "\t";
function settingNow(src, cfg, key) {
  const m = rootOf(src), pv = SK.pending.get(pkey(m, "setting", cfg.name, src.pid + SET_SEP + key));
  const saved = ((src.vals || {})[cfg.name] || {});
  if (pv) return { v: pv.ch.value, staged: true, saved: key in saved };
  return { v: key in saved ? saved[key] : null, staged: false, saved: key in saved };
}
function stageSetting(src, cfg, key, value) {
  const m = rootOf(src), k = pkey(m, "setting", cfg.name, src.pid + SET_SEP + key);
  const saved = ((src.vals || {})[cfg.name] || {}), was = key in saved ? saved[key] : null;
  if (value === was) SK.pending.delete(k);
  else SK.pending.set(k, { m: m.t, ch: { kind: "setting", cfg: cfg.name, id: src.pid, key, value } });
  changed();
}
function stageText(n, ch) {
  const m = rootOf(n), key = pkey(m, ch.kind, "", ch.path || ch.skill);
  SK.pending.set(key, { m: m.t, ch });
  SK.edit = null;
  changed();
}
function unstage(n) {
  const m = rootOf(n);
  for (const [k, v] of [...SK.pending]) if (v.m === m.t && (v.ch.skill === n.path || v.ch.path === n.path || v.ch.id === n.pid) && (v.ch.kind === "file" || v.ch.kind === "description")) SK.pending.delete(k);
  changed();
}
function changed() {
  renderTree(); refreshPane(); renderPend();
  SK.prev = new Map();
  clearTimeout(changed.t);
  if (SK.pending.size) changed.t = setTimeout(runPreview, 200);
}
function groupPending() {
  const by = new Map();
  for (const v of SK.pending.values()) { if (!by.has(v.m)) by.set(v.m, []); by.get(v.m).push(v.ch); }
  return by;
}
let prevRun = 0;
async function runPreview() {
  const run = ++prevRun, by = groupPending(), got = new Map();
  SK.prevBusy = true; renderPend();
  for (const [m, changes] of by) {
    try { got.set(m, { d: await post("/api/skills/op", { machine: m, op: "preview", changes }) }); } catch (e) { got.set(m, { err: e.message }); }
  }
  if (run !== prevRun) return;
  SK.prev = got; SK.prevBusy = false; renderPend();
  const rv = document.getElementById("sk-review");
  if (rv.open) renderReview();
}
const delta = (a, b) => (b === a ? "no change" : (b < a ? "−" : "+") + fmtTok(Math.abs(b - a)));
function costLine(d, cfgName) {
  const c = d.cost && d.cost[cfgName] && d.cost[cfgName][SK.launch];
  return c ? "~" + fmtTok(c[0]) + " → ~" + fmtTok(c[1]) + " (" + delta(c[0], c[1]) + ")" : "no change";
}
function renderPend() {
  const box = document.getElementById("sk-pend");
  if (!SK.pending.size) { box.hidden = true; box.replaceChildren(); return; }
  box.hidden = false;
  const lines = [];
  const by = groupPending();
  for (const m of by.keys()) {
    const node = SK.data.machines.find((x) => x.t === m), cfg = node && cfgOf(node), pv = SK.prev.get(m);
    let text = "working out the cost…", bad = false;
    if (pv && pv.err) { text = pv.err; bad = true; }
    else if (pv && cfg) text = "every session of " + cfg.name + ": " + costLine(pv.d, cfg.name);
    else if (pv) text = "this account is not on this machine";
    lines.push(el("span", { class: "sk-line" + (bad ? " bad" : "") }, el("b", {}, m + ": "), text));
  }
  const bad = [...SK.prev.values()].some((v) => v.err);
  const save = el("button", { type: "button", class: "act primary ic-btn", disabled: bad || SK.prev.size < by.size }, sicon("save"), el("span", {}, "Review and save"));
  save.addEventListener("click", openReview);
  const drop = el("button", { type: "button", class: "act ic-btn" }, sicon("x"), el("span", { class: "w" }, "Discard"));
  drop.title = "Drop every staged change";
  drop.addEventListener("click", () => { SK.pending.clear(); SK.edit = null; changed(); });
  box.replaceChildren(el("b", {}, SK.pending.size + (SK.pending.size === 1 ? " change staged" : " changes staged")), el("span", { class: "grow" }, ...lines), drop, save);
}
function diffBlock(text) {
  return el("div", { class: "sk-diff", role: "group", "aria-label": "Changes" }, ...text.split("\n").map((ln) => el("span", { class: ln.startsWith("+++") || ln.startsWith("---") || ln.startsWith("@@") ? "hunk" : ln[0] === "+" ? "add" : ln[0] === "-" ? "del" : "" }, ln || " ")));
}
function openReview() {
  const rv = document.getElementById("sk-review");
  renderReview();
  if (!rv.open) rv.showModal();
}
function renderReview() {
  const rv = document.getElementById("sk-review");
  const by = groupPending(), kids = [el("h2", {}, "Review before saving")];
  let ready = SK.prev.size === by.size && ![...SK.prev.values()].some((v) => v.err);
  for (const m of by.keys()) {
    const pv = SK.prev.get(m);
    kids.push(el("h4", {}, "Machine " + m));
    if (!pv) { kids.push(el("div", { class: "dim" }, "Working out what each change writes…")); continue; }
    if (pv.err) { kids.push(el("div", { class: "sk-warn" }, pv.err)); continue; }
    const d = pv.d;
    kids.push(el("ul", {}, ...d.items.map((i) => el("li", {}, i.label))));
    const cfgs = Object.keys(d.cost || {});
    if (cfgs.length) {
      const ls = [...new Set(cfgs.flatMap((c) => Object.keys(d.cost[c])))];
      kids.push(el("h4", {}, "What every session adds, estimated tokens"),
        el("table", { class: "sk-tot" }, el("tr", {}, el("th", {}, "Account"), ...ls.map((l) => el("th", {}, l))),
          ...cfgs.map((c) => el("tr", {}, el("td", {}, c), ...ls.map((l) => el("td", {}, d.cost[c][l] ? fmtTok(d.cost[c][l][0]) + " → " + fmtTok(d.cost[c][l][1]) : "–"))))));
    } else kids.push(el("div", { class: "dim" }, "No change to what every session adds."));
    for (const w of d.warnings) kids.push(el("div", { class: "sk-warn" }, w));
    for (const f of d.settings) kids.push(el("h4", {}, "Setting file " + f.path), diffBlock(f.diff));
    for (const f of d.files) kids.push(el("h4", {}, "File " + f.path + (f.repo ? ", in the git checkout " + f.repo + " (" + f.branch + ")" : ", not in a git checkout")), diffBlock(f.diff));
  }
  const cancel = el("button", { type: "button", class: "act ic-btn" }, sicon("arrow-left"), el("span", {}, "Back"));
  cancel.addEventListener("click", () => rv.close());
  const go = el("button", { type: "button", class: "act primary ic-btn", disabled: !ready }, sicon("save"), el("span", {}, "Save"));
  go.addEventListener("click", () => applyAll(go, rv));
  kids.push(el("div", { class: "sk-msgbox", id: "sk-rv-msg", role: "status" }), el("div", { class: "row" }, cancel, go));
  rv.replaceChildren(...kids);
}
async function applyAll(btn, rv) {
  btn.disabled = true;
  const msg = document.getElementById("sk-rv-msg"), by = groupPending(), said = [];
  for (const [m, changes] of by) {
    try {
      const r = await post("/api/skills/op", { machine: m, op: "apply", changes, token: SK.prev.get(m).d.token });
      said.push({ m, r });
      for (const k of [...SK.pending.keys()]) if (SK.pending.get(k).m === m) SK.pending.delete(k);
    } catch (e) {
      msg.replaceChildren(el("div", { class: "sk-warn" }, m + ": " + e.message));
      if (said.length) SK.said = said;
      btn.disabled = false;
      return;
    }
  }
  SK.said = said; SK.prev = new Map(); SK.edit = null;
  rv.close(); renderPend();
  await loadSkills(true);
}
const clock = (t) => new Date(t * 1000).toLocaleTimeString();
function renderDone() {
  const box = document.getElementById("sk-done");
  const rows = [];
  for (const x of SK.said || []) {
    const ok = x.r.all_ok;
    rows.push(el("div", { class: "sk-lastrow" }, el("b", {}, "Saved on " + x.m + ". "), "Read back from disk at " + clock(x.r.read_at) + ": " + x.r.confirmed.filter((c) => c.ok).length + " of " + x.r.confirmed.length + " confirmed" + (ok ? "." : ", the rest differ."),
      " Running sessions keep their old list until /reload-plugins or a new session."));
  }
  for (const m of SK.data ? SK.data.machines : []) if (m.last) rows.push(lastRow(m));
  box.hidden = !rows.length;
  box.className = "sk-done" + ((SK.said || []).some((x) => !x.r.all_ok) ? " bad" : "");
  box.replaceChildren(...rows);
}
function lastRow(m) {
  const l = m.last;
  const undo = el("button", { type: "button", class: "act ic-btn" }, sicon("undo-2"), el("span", { class: "w" }, "Undo"));
  undo.title = "Put back what this change wrote";
  undo.addEventListener("click", async () => {
    undo.disabled = true;
    try {
      const r = await post("/api/skills/op", { machine: m.t, op: "undo", id: l.id });
      SK.said = [{ m: m.t, r: { all_ok: r.confirmed.every((c) => c.ok), read_at: r.read_at, confirmed: r.confirmed } }];
      await loadSkills(true);
      skmsg("Undone on " + m.t + ": " + r.label);
    } catch (e) { skmsg(e.message, true); undo.disabled = false; }
  });
  const can = (l.files || []).filter((f) => f.repo && f.clean_before && !f.committed);
  const done = (l.files || []).filter((f) => f.committed);
  const kids = [el("span", { class: "grow" }, el("b", {}, m.t + ", last change " + clock(l.at) + ": "), l.label), undo];
  if (can.length) {
    const input = el("input", { type: "text", class: "sk-msgline", value: ("skills: " + l.label).slice(0, 120), "aria-label": "Commit message, one line", maxlength: "200" });
    const mk = (push) => {
      const b = el("button", { type: "button", class: "act ic-btn" }, sicon(push ? "upload" : "git-commit-horizontal"), el("span", { class: "w" }, push ? "Commit and push" : "Commit"));
      b.title = (push ? "Commit and push " : "Commit ") + can.map((f) => f.shown).join(", ") + " only";
      b.addEventListener("click", async () => {
        b.disabled = true;
        try {
          const r = await post("/api/skills/op", { machine: m.t, op: "commit", id: l.id, message: input.value, push });
          await loadSkills(true);
          skmsg("Committed " + r.commits.map((c) => c.commit + " in " + c.repo + (c.pushed ? ", pushed" : c.push_error ? ", push failed: " + c.push_error : "")).join("; "), r.commits.some((c) => c.push_error));
        } catch (e) { skmsg(e.message, true); b.disabled = false; }
      });
      return b;
    };
    kids.push(input, mk(false), mk(true));
  } else if (done.length) kids.push(el("span", { class: "dim" }, "Committed " + done[0].committed + " in " + done[0].repo));
  else if ((l.files || []).length) kids.push(el("span", { class: "dim" }, "Left uncommitted: its file already had other changes, or is outside git."));
  return el("div", { class: "sk-lastrow sk-lastflex" }, ...kids);
}

function renderTree() {
  const tree = document.getElementById("sk-tree");
  if (!SK.data) return;
  const v = visibleRows();
  const head = el("div", { class: "sk-row sk-head", role: "presentation" }, el("div", {}, "Name"), el("div", { class: "sk-kind" }, el("span", { class: "w" }, "Kind")),
    el("div", { title: "When Claude reads it, for the chosen account; a menu or a switch changes it" }, "When read"), el("div", { class: "sk-num sk-tok-h", title: "Estimated tokens added to every session of the chosen account" }, "Tokens"),
    el("div", { class: "sk-num" }, "Size"), el("div", { class: "sk-num", title: "Rows inside: files, sections, rules and text" }, "Rows"));
  const shown = v.rows.slice(0, SHOWN_MAX);
  const stop = shown.includes(SK.sel) ? SK.sel : shown[0];
  const rows = shown.map((n) => rowEl(n, v.searching, v.words, stop));
  if (!rows.length) rows.push(el("div", { class: "tt-empty" }, v.searching ? "Nothing matches." : "No skills found."));
  if (v.rows.length > SHOWN_MAX) rows.push(el("div", { class: "sk-more dim" }, "Showing the first " + SHOWN_MAX + " rows: narrow the search."));
  const keep = tree.scrollTop;
  tree.replaceChildren(head, ...rows);
  tree.scrollTop = keep;
  document.getElementById("sk-stat").textContent = v.searching ? v.matches + (v.matches === 1 ? " match" : " matches") : skillCount() + " skills";
}

function focusRow(id) {
  const r = [...document.querySelectorAll("#sk-tree .sk-row[data-id]")].find((x) => x.dataset.id === id);
  if (r) { r.focus(); r.scrollIntoView({ block: "nearest" }); }
  return r;
}

// The full text of a row, for the reading pane and for a question about it.
function textOf(n) {
  if (n.k === "skill") {
    const md = n.c.find((f) => f.t === "SKILL.md");
    return [n.x, md ? textOf(md) : "", "Files: " + n.c.map((f) => f.t).join(", ")].filter(Boolean).join("\n\n");
  }
  const own = n.k === "sec" ? "# " + n.t : n.x || "";
  return [own, ...n.c.map(textOf)].filter(Boolean).join("\n");
}
const skillOf = (n) => { for (let a = n; a; a = a.p) if (a.k === "skill") return a; return null; };

// Whether a skill's description is in a session, which readTag already knows: the heading must not say it is when it is not.
function descHeading(n) {
  const r = readTag(n);
  if (r && r[1] === "typed") return "Description, not in a session: the skill runs only when typed";
  if (r && r[1] === "off") return "Description, not in a session: the plugin is off or the skill is off";
  if (r && r[1] === "name") return "Description, not in a session: only the name is";
  return "Description, the line every session sees";
}

// Compare machines: the same skill or source (matched by name) on every other machine, and for a machine what only one side has.
const machineOf = (n) => { let a = n; while (a.p) a = a.p; return a; };
const rowsOf = (n) => total(n);
const sameThing = (a, b) => (a.k === "source" ? a.version === b.version && rowsOf(a) === rowsOf(b) : a.x === b.x && a.kb === b.kb && rowsOf(a) === rowsOf(b));
const twinKey = (n) => (n.k === "skill" ? n.p.t + "/" + n.t : n.t);
function skillMap(m) {
  const out = new Map();
  for (const src of m.c) for (const sk of src.c) out.set(src.t + "/" + sk.t, sk);
  return out;
}
function nameList(keys) {
  if (!keys.length) return "";
  const shown = keys.slice(0, 40).join(", ");
  return keys.length > 40 ? shown + " and " + (keys.length - 40) + " more" : shown;
}
function compareFacts(n) {
  const ms = SK.data.machines, me = machineOf(n);
  if (ms.length < 2) return [];
  const out = [];
  for (const o of ms) {
    if (o === me) continue;
    if (n.k === "machine") {
      const mine = skillMap(me), theirs = skillMap(o);
      const only = [...mine.keys()].filter((k) => !theirs.has(k));
      const they = [...theirs.keys()].filter((k) => !mine.has(k));
      const diff = [...mine].filter(([k, sk]) => theirs.has(k) && !sameThing(sk, theirs.get(k))).map(([k]) => k);
      if (!only.length && !they.length && !diff.length) out.push(...fact("Against " + o.t, "The same skills"));
      out.push(...fact("Only here, not on " + o.t, nameList(only)), ...fact("Only on " + o.t, nameList(they)), ...fact("Differs on " + o.t, nameList(diff)));
    } else if (n.k === "source" || n.k === "skill") {
      let twin = null;
      const key = twinKey(n);
      if (n.k === "source") twin = o.c.find((x) => twinKey(x) === key);
      else { const src = o.c.find((x) => x.t === n.p.t); twin = src && src.c.find((x) => x.t === n.t); }
      out.push(...fact("On " + o.t, !twin ? "Not there" : sameThing(n, twin) ? "The same" : "Differs: " + rowsOf(n) + " rows on " + me.t + ", " + rowsOf(twin) + " on " + o.t + (n.k === "source" && n.version !== twin.version ? " (version " + (n.version || "none") + " on " + me.t + ", " + (twin.version || "none") + " on " + o.t + ")" : "")));
    }
  }
  return out;
}

function fact(label, value) { return value ? [el("dt", {}, label), el("dd", {}, value)] : []; }

function stagedText(n) {
  const m = rootOf(n);
  for (const v of SK.pending.values()) if (v.m === m.t && v.ch.kind === "description" && v.ch.skill === n.path) return v.ch.text;
  return null;
}

// The controls of a row, for every account of its machine: this is where a switch is made on a phone.
function controlBlock(n) {
  const m = rootOf(n), out = [];
  if (n.k === "machine") {
    const ls = (n.launches || []).map((l) => l.name), cs = n.configs || [];
    if (cs.length) out.push(el("h4", {}, "What every session adds, estimated tokens"),
      el("table", { class: "sk-tot" }, el("tr", {}, el("th", {}, "Account"), ...ls.map((l) => el("th", {}, l))),
        ...cs.map((c) => el("tr", {}, el("td", {}, c.name + ((c.shared || []).length ? " (also " + c.shared.join(", ") + ")" : "")), ...ls.map((l) => el("td", {}, "~" + fmtTok((n.totals[c.name] || {})[l] || 0)))))),
      el("div", { class: "dim sk-foot" }, "One token is about 3 characters; the real count is in /context. A launch profile adds its own plugin folders."));
    return out;
  }
  const cfg = cfgOf(m);
  if (n.k === "source" && isPlugin(n) && cfg) {
    out.push(el("div", { class: "sk-list" }, listRow("Plugin", "On or off for " + cfg.name, modeSelect(n, "sk-sw", cfg), tokText(n)), elsewhere(n, (c) => (sourceOn(n, c) ? "on" : "off"))));
    if (n.ro) out.push(el("div", { class: "sk-note sk-detail" }, "Read only. " + n.ro));
    if (n.pinned && n.pinned.length) out.push(el("div", { class: "sk-note" }, "The launch profile " + n.pinned.join(", ") + " switches this plugin off in its own sessions, whatever the account says."));
  } else if (n.k === "source") {
    out.push(el("div", { class: "sk-note" }, n.kind === "project skills" ? "Project skills are listed only in sessions started in that folder; each skill's mode is set by name for the account." : "These skills load in every session of the accounts that use this folder."));
    if (n.ro) out.push(el("div", { class: "sk-note sk-detail" }, "Read only. " + n.ro));
  }
  if (n.k === "skill") {
    const src = n.p, mo = modeOptions(n);
    if (cfg) out.push(el("div", { class: "sk-list" }, listRow("When read", "For " + cfg.name, mo.locked || (cfg && !sourceOn(src, cfg)) ? tag(readTag(n)) : modeSelect(n, "sk-acct-sel", cfg), tokText(n)),
      elsewhere(n, (c) => (MODE_WORD[modeOf(n, c)] || "").toLowerCase())));
    out.push(el("dl", { class: "tt-facts sk-facts sk-detail" }, ...fact("Every session", "~" + fmtTok(n.tl) + " tokens as loaded by itself, ~" + fmtTok(n.tn) + " as name only"),
      ...fact("When called", "~" + fmtTok(n.tc) + " tokens, the body of SKILL.md"), ...fact("Side files", "read only when the skill points to them")));
    if (mo.locked) out.push(el("div", { class: "sk-note sk-detail" }, mo.locked));
    else if (isPlugin(src)) out.push(el("div", { class: "sk-note sk-detail" }, "Every session or typed only is written in this skill's SKILL.md, so it holds for every account on this machine."));
    else if (n.typed && src.ro) out.push(el("div", { class: "sk-note sk-detail" }, "Typed only is written in its SKILL.md, which this page cannot change."));
  }
  return out;
}
// One row of a grouped list, as System Settings draws one: what it is on the left, its control on the right.
function listRow(title, sub, control, aside, revert) {
  return el("div", { class: "sk-li" }, el("div", { class: "sk-li-t" }, el("div", { class: "sk-li-title" }, title), sub ? el("div", { class: "sk-li-sub" }, sub) : null),
    el("div", { class: "sk-li-c" }, control || null, aside ? el("span", { class: "sk-li-aside" }, aside) : null, revert || null));
}
// The other accounts of the machine, said only where they differ from the account in the bar.
function elsewhere(n, word) {
  const m = rootOf(n), cfg = cfgOf(m), mine = cfg ? word(cfg) : "";
  const diff = (m.configs || []).filter((c) => c !== cfg && word(c) !== mine).map((c) => c.name + ": " + word(c));
  return diff.length ? el("div", { class: "sk-li-note" }, "Different for " + diff.join("; ")) : null;
}
function acctRow(n, c) {
  const cur = cfgOf(rootOf(n)) === c;
  const t = tokensOf(n, c);
  return el("div", { class: "sk-acctrow" + (cur ? " cur" : "") }, el("span", { class: "sk-t", title: (c.shared || []).length ? "Shares its settings with " + c.shared.join(", ") : "" }, c.name),
    modeSelect(n, "sk-acct-sel", c) || el("span", {}), el("span", { class: "sk-num" }, t === null ? "" : "~" + fmtTok(t)));
}

// Plugin settings (userConfig): a skill's pane shows the settings its text uses, a plugin's pane all of them, each with a
// control per account. A change is staged like every other and saved after the review; Reset goes back to the default.
const showVal = (d, v) => (v === null || v === undefined ? "" : d.type === "boolean" ? (v ? "on" : "off") : String(v));
const pathLike = (d) => d.type === "directory" || d.type === "file" || /(_dir|_home|_folder|_path|_file|_history)$/.test(d.key);
function settingControl(src, cfg, d) {
  const now = settingNow(src, cfg, d.key), cur = now.v === null ? d.default : now.v, word = d.title + " for " + cfg.name;
  const stop = (e) => e.stopPropagation();
  if (d.sensitive) return el("span", { class: "dim sk-secret" }, "A secret: change it in /config");
  if (d.type === "boolean")
    return toggleSwitch(word, !!cur, (v) => stageSetting(src, cfg, d.key, v === !!d.default && !now.saved ? null : v), false, { changed: now.staged, stop: true });
  const opts = d.options || [];
  if (opts.length && opts.length <= 4) {
    const seg = el("div", { class: "s-seg sk-optseg" + (now.staged ? " changed" : ""), role: "group", "aria-label": word });
    for (const o of opts) {
      const b = el("button", { type: "button", "aria-pressed": String(o === cur) }, String(o) + (o === d.default ? " · default" : ""));
      b.addEventListener("click", (e) => { stop(e); stageSetting(src, cfg, d.key, o === d.default && !now.saved ? null : o); });
      seg.append(b);
    }
    return seg;
  }
  if (opts.length)
    return dropdown(word, cur, opts.map((o) => ({ value: o, title: String(o) + (o === d.default ? " · default" : "") })),
      (v) => stageSetting(src, cfg, d.key, v === d.default && !now.saved ? null : v), false, null, { cls: "sk-acct-sel", changed: now.staged, stop: true });
  const input = el("input", { type: d.type === "number" ? "number" : "text", class: "sk-setin" + (pathLike(d) ? " mono" : "") + (now.staged ? " changed" : ""),
    value: showVal(d, now.v), placeholder: d.default !== undefined && d.default !== "" ? String(d.default) : "",
    "aria-label": word, min: d.min, max: d.max, spellcheck: "false", autocomplete: "off" });
  for (const t of ["click", "keydown"]) input.addEventListener(t, stop);
  input.addEventListener("change", () => {
    const raw = input.value.trim();
    if (raw === "") { stageSetting(src, cfg, d.key, null); return; }
    const v = d.type === "number" ? Number(raw) : raw;
    if (d.type === "number" && !Number.isFinite(v)) { skmsg(d.title + " must be a number", true); return; }
    stageSetting(src, cfg, d.key, v);
  });
  return input;
}
function settingRow(src, d, m) {
  const cfg = cfgOf(m);
  if (!cfg) return null;
  const now = settingNow(src, cfg, d.key);
  let revert = null;
  if (now.saved || now.staged) {
    revert = el("button", { type: "button", class: "sk-revert", title: "Back to the default" + (d.default !== undefined ? " (" + showVal(d, d.default) + ")" : ""), "aria-label": "Back to the default for " + d.title }, sicon("undo-2"));
    revert.addEventListener("click", (e) => { e.stopPropagation(); stageSetting(src, cfg, d.key, null); });
  }
  const word = (c) => { const v = settingNow(src, c, d.key).v; return showVal(d, v === null ? d.default : v) || "empty"; };
  return el("div", { class: "sk-li-wrap" + (now.staged ? " staged" : "") }, listRow(d.title, d.description, settingControl(src, cfg, d), null, revert), elsewhere(src, word));
}
function settingCard(src, d, m) {
  const users = src.c.filter((sk) => (sk.uses || []).includes(d.key)).map((sk) => sk.t);
  const rows = (m.configs || []).map((c) => {
    const now = settingNow(src, c, d.key);
    const reset = el("button", { type: "button", class: "act ic-btn sk-reset", title: now.saved || now.staged ? "Remove the saved value, so the default applies" : "Nothing saved: the default applies", disabled: !now.saved && !now.staged }, el("span", {}, "Reset"));
    reset.addEventListener("click", (e) => { e.stopPropagation(); stageSetting(src, c, d.key, null); });
    return el("div", { class: "sk-setrow" + (cfgOf(m) === c ? " cur" : "") }, el("span", { class: "sk-t", title: (c.shared || []).length ? "Shares its settings with " + c.shared.join(", ") : "" }, c.name),
      settingControl(src, c, d), reset);
  });
  return el("div", { class: "sk-setting" }, el("div", { class: "sk-sethead" }, el("b", {}, d.title), el("code", {}, d.key)),
    d.description ? el("div", { class: "sk-setdesc" }, d.description) : null,
    users.length && SK.sel && SK.sel.k === "source" ? el("div", { class: "dim sk-setuse" }, "Used by " + users.join(", ")) : null,
    el("div", { class: "sk-ctl" }, ...rows));
}
function settingsBlock(n) {
  const src = n.k === "skill" ? n.p : n.k === "source" ? n : null;
  if (!src || !(src.settings || []).length) return [];
  const m = rootOf(n), list = n.k === "skill" ? src.settings.filter((d) => (n.uses || []).includes(d.key)) : src.settings;
  if (!list.length) return [];
  const cfg = cfgOf(m);
  return [el("h4", {}, "Settings" + (cfg ? " for " + cfg.name : "")), el("div", { class: "sk-list" }, ...list.map((d) => settingRow(src, d, m)))];
}

// Editing: the text of a file, or the description of a skill, in a box; Stage adds it to the changes, the review shows the diff.
function editBlock(n) {
  if (n.k !== "skill" && n.k !== "file") return null;
  const src = n.k === "skill" ? n.p : n.p.p;
  const staged = SK.pending.size && [...SK.pending.values()].find((v) => v.m === rootOf(n).t && (v.ch.path === n.path || (v.ch.kind === "description" && v.ch.skill === n.path)));
  if (src.ro) return el("div", { class: "sk-note" }, "Read only. " + src.ro);
  if (SK.edit && SK.edit.id === n.id) return SK.edit.box;
  const kids = [];
  if (staged) {
    const un = el("button", { type: "button", class: "act ic-btn" }, sicon("x"), el("span", {}, "Unstage"));
    un.addEventListener("click", () => unstage(n));
    kids.push(el("div", { class: "sk-note" }, "A change to this " + (n.k === "skill" ? "description" : "file") + " is staged. "), un);
  }
  const b = el("button", { type: "button", class: "act ic-btn" }, sicon("pencil"), el("span", {}, n.k === "skill" ? "Edit description" : "Edit file"));
  b.addEventListener("click", () => startEdit(n, src));
  kids.push(b);
  return el("div", { class: "sk-edit" }, ...kids);
}
async function startEdit(n, src) {
  const m = rootOf(n);
  const mk = (text, base, note) => {
    const ta = el("textarea", { class: n.k === "skill" ? "desc" : "", "aria-label": n.k === "skill" ? "Description" : "File text", spellcheck: "false" });
    ta.value = text;
    const stage = el("button", { type: "button", class: "act primary ic-btn" }, sicon("check"), el("span", {}, "Stage change"));
    const cancel = el("button", { type: "button", class: "act ic-btn" }, sicon("x"), el("span", {}, "Cancel"));
    cancel.addEventListener("click", () => { SK.edit = null; refreshPane(); });
    stage.addEventListener("click", () => {
      if (ta.value === text) { SK.edit = null; refreshPane(); return; }
      stageText(n, n.k === "skill" ? { kind: "description", skill: n.path, text: ta.value } : { kind: "file", path: n.path, text: ta.value, base });
    });
    const box = el("div", { class: "sk-edit" }, el("h4", {}, n.k === "skill" ? "Edit the description (a line of every session)" : "Edit " + n.path), note ? el("div", { class: "sk-note" }, note) : null, ta, el("div", { class: "row" }, stage, cancel));
    SK.edit = { id: n.id, box };
    refreshPane();
    ta.focus();
  };
  const gitNote = (d) => (d.repo ? "In the git checkout " + d.repo + " (" + d.branch + "). " + (d.dirty ? "This file already has uncommitted changes. " : "This file is clean. ") + (d.others ? d.others + " other uncommitted change" + (d.others === 1 ? "" : "s") + " in the checkout stay untouched." : "") : "Not in a git checkout.");
  try {
    const path = n.k === "skill" ? n.c.find((f) => f.t === "SKILL.md").path : n.path;
    const d = await post("/api/skills/op", { machine: m.t, op: "file", path });
    mk(n.k === "skill" ? stagedText(n) ?? n.x : d.text, d.base, gitNote(d));
  } catch (e) { skmsg(e.message, true); }
}

// Path, comparisons with other machines, token counts and read-only notes: true, but rarely what one came for.
function detailsBox(facts, extra) {
  if (!facts.length && !extra.length) return null;
  const d = el("details", { class: "sk-details" }, el("summary", {}, "Details"), facts.length ? el("dl", { class: "tt-facts sk-facts" }, ...facts) : null, ...extra);
  d.open = !!SK.detailsOpen;
  d.addEventListener("toggle", () => { SK.detailsOpen = d.open; });
  return d;
}
function detailNodes(n) {
  const r = readTag(n);
  const text = n.k === "skill" ? (stagedText(n) ?? n.x) || "(no description)" : n.x;
  const body = text ? (n.k === "code" || n.k === "table" ? el("pre", { class: "sk-body code" }, text) : el("div", { class: "sk-body" }, ...inline(text))) : null;
  const kids = n.c.length
    ? el("div", { class: "sk-kids" }, el("h4", {}, "Inside, " + n.c.length),
      ...n.c.slice(0, 200).map((c) => el("button", { type: "button", class: "sk-kid", "data-id": c.id }, sicon(KIND[c.k][0], "sk-ic"), el("span", { class: "sk-kt" }, c.t), el("span", { class: "sk-kk dim" }, c.c.length ? String(total(c)) : ""))),
      n.c.length > 200 ? el("div", { class: "dim" }, "and " + (n.c.length - 200) + " more") : null)
    : null;
  const facts = [];
  if (n.k === "machine") facts.push(...fact("Skills", String(n.c.reduce((a, s) => a + s.c.length, 0))), ...fact("Read", n.as_of ? new Date(n.as_of * 1000).toLocaleString() : ""));
  if (n.k === "source") {
    facts.push(...fact("Kind", SOURCE_WORD[n.kind] || n.kind), ...fact("Folder", n.path ? el("code", {}, n.path) : ""), ...fact("Marketplace", n.sub),
      ...fact("Version", n.version), ...fact("Scope", n.scope), ...fact("Profiles", (n.profiles || []).join(", ")),
      ...fact("Installed", n.versions > 1 ? n.versions + " versions, this one is in use" : ""));
  }
  if (n.k === "skill" || n.k === "file") facts.push(...fact("Path", n.path ? el("code", {}, n.path) : ""));
  if (n.k === "skill" && n.hidden) facts.push(...fact("Not listed", n.hidden + " more files are not listed: only the first " + n.c.length + " are"));
  if (n.k === "machine" || n.k === "source" || n.k === "skill") facts.push(...compareFacts(n));
  return [
    el("div", { class: "sk-crumb" }, ...n.trail.slice(0, -1).map((p) => el("span", {}, p))),
    el("h2", {}, el("span", { class: "sk-kindic" }, sicon(KIND[n.k][0])), n.t),
    el("div", { class: "sk-tags" }, el("span", { class: "sk-tag sk-opened" }, kindWord(n)), tag(r), sizeText(n) ? el("span", { class: "sk-tag sk-opened" }, sizeText(n)) : null),
    ...controlBlock(n).filter((x) => !x.classList || !x.classList.contains("sk-detail")),
    ...settingsBlock(n),
    n.k === "skill" ? el("h4", { class: "sk-deschead" }, descHeading(n)) : null,
    body, editBlock(n), kids,
    detailsBox(facts, controlBlock(n).filter((x) => x.classList && x.classList.contains("sk-detail"))),
  ];
}

// With no row picked, the pane shows where each machine's tokens go: the skills that cost the most in every session.
const TOP_N = 8;
function overviewNodes() {
  const out = [el("h2", {}, "The skills that fill every session")];
  for (const m of [shownMachine()].filter(Boolean)) {
    const all = tokensOf(m);
    if (all === null) { out.push(el("h4", {}, m.t + ": the account " + SK.acct + " is not on this machine")); continue; }
    const top = m.c.filter((s) => !quiet(s) && tokensOf(s) !== null && !(SK.mine === "mine" && external(s))).flatMap((s) => s.c).map((sk) => [sk, tokensOf(sk) || 0]).filter((x) => x[1] > 0)
      .sort((a, b) => b[1] - a[1]).slice(0, TOP_N);
    out.push(el("h4", {}, "~" + fmtTok(all) + " tokens in every session on " + m.t));
    out.push(el("div", { class: "sk-kids sk-top" }, ...top.map(([sk, t]) => el("button", { type: "button", class: "sk-kid sk-topk", "data-id": sk.id },
      sicon("zap", "sk-ic"), el("span", { class: "sk-kt" }, sk.t), el("span", { class: "sk-kk dim sk-src" }, sk.p.t),
      el("span", { class: "sk-kk sk-tok bar", style: "--share:" + Math.max(2, Math.round((100 * t) / all)) + "%" }, "~" + fmtTok(t))))));
  }
  out.push(el("div", { class: "dim sk-foot" }, "Account " + SK.acct + ", launch " + SK.launch + ". A typed-only skill adds nothing until it is typed."));
  return out;
}
function renderPane() {
  const n = SK.sel;
  const pane = document.getElementById("sk-pane");
  if (!n) { pane.replaceChildren(...(SK.data ? overviewNodes() : [el("div", { class: "tt-empty" }, "Pick a row to read it here.")])); return; }
  if (narrow()) { openCard(n); return; }
  const back = el("button", { type: "button", class: "act ic-btn sk-back" }, sicon("arrow-left"), el("span", {}, "Top skills"));
  back.title = "Back to the skills that fill every session";
  back.addEventListener("click", () => { SK.sel = null; try { localStorage.removeItem("fleet-skills-sel"); } catch (e) { /* private mode */ } renderTree(); renderPane(); });
  pane.replaceChildren(back, ...detailNodes(n).filter(Boolean));
  pane.scrollTop = 0;
}

function refreshPane() {
  const dlg = document.getElementById("sk-card");
  if (narrow()) { if (dlg.open && SK.sel) { const top = dlg.scrollTop; fillCard(SK.sel); dlg.scrollTop = top; } return; }
  if (!SK.sel && SK.data) { renderPane(); return; }
  if (SK.sel) { const pane = document.getElementById("sk-pane"), top = pane.scrollTop; renderPane(); pane.scrollTop = top; }
}
function fillCard(n) {
  const dlg = document.getElementById("sk-card");
  const close = el("button", { type: "button", class: "act ic-btn", "aria-label": "Back" }, sicon("arrow-left"), el("span", {}, "Back"));
  close.addEventListener("click", () => dlg.close());
  dlg.replaceChildren(el("div", { class: "sk-card-head" }, close), ...detailNodes(n).filter(Boolean));
  return close;
}
function openCard(n) {
  const dlg = document.getElementById("sk-card");
  const close = fillCard(n);
  dlg.scrollTop = 0;
  if (!dlg.open) dlg.showModal();
  close.focus();
}

function select(n, reveal) {
  if (reveal) { for (let a = n.p; a; a = a.p) SK.open.add(a.id); saveOpen(); }
  SK.sel = n;
  try { localStorage.setItem("fleet-skills-sel", n.id); } catch (e) { /* private mode */ }
  renderTree();
  renderPane();
  if (reveal) focusRowSoft(n.id);
}
function focusRowSoft(id) {
  const r = [...document.querySelectorAll("#sk-tree .sk-row[data-id]")].find((x) => x.dataset.id === id);
  if (r) r.scrollIntoView({ block: "center" });
}

function toggle(n) {
  if (SK.open.has(n.id)) SK.open.delete(n.id); else SK.open.add(n.id);
  saveOpen();
  renderTree();
  focusRow(n.id);
}

function onTreeClick(e) {
  const r = e.target.closest(".sk-row[data-id]");
  if (!r) return;
  const n = SK.byId.get(r.dataset.id);
  if (!n) return;
  const has = n.c.some((c) => !hiddenFile(c));
  if (e.target.closest("[data-t]") && has && !SK.q) { toggle(n); return; }
  SK.from = r;
  if (has && !SK.q && !narrow()) { if (SK.open.has(n.id) && SK.sel === n) SK.open.delete(n.id); else SK.open.add(n.id); saveOpen(); }
  select(n, false);
  focusRow(n.id);
}

function onTreeKey(e) {
  const r = e.target.closest(".sk-row[data-id]");
  if (!r) return;
  const n = SK.byId.get(r.dataset.id);
  const rows = [...document.querySelectorAll("#sk-tree .sk-row[data-id]")];
  const at = rows.indexOf(r);
  const go = (x) => { if (x) { e.preventDefault(); x.focus(); } };
  if (e.key === "ArrowDown") go(rows[at + 1]);
  else if (e.key === "ArrowUp") go(rows[at - 1]);
  else if (e.key === "Home") go(rows[0]);
  else if (e.key === "End") go(rows[rows.length - 1]);
  else if (e.key === "ArrowRight" && n.c.length && !SK.q) { e.preventDefault(); if (!SK.open.has(n.id)) toggle(n); else go(rows[at + 1]); }
  else if (e.key === "ArrowLeft" && !SK.q) { e.preventDefault(); if (SK.open.has(n.id)) toggle(n); else if (n.p) focusRow(n.p.id); }
  else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); r.click(); }
}

function fillPickers() {
  const accts = [], launches = [];
  for (const m of SK.data.machines) {
    for (const c of m.configs || []) for (const nm of [c.name, ...(c.shared || [])]) if (!accts.includes(nm)) accts.push(nm);
    for (const l of m.launches || []) if (!launches.includes(l.name)) launches.push(l.name);
  }
  if (!accts.includes(SK.acct)) SK.acct = accts[0] || "";
  if (!launches.includes(SK.launch)) SK.launch = launches[0] || "default";
  const mk = (id, label, values, cur, field, key) => document.getElementById(id).replaceChildren(
    dropdown(label, cur, values.map((x) => ({ value: x, title: x })), (v) => {
      SK[field] = v;
      try { localStorage.setItem(key, v); } catch (err) { /* private mode */ }
      fillPickers(); renderTree(); refreshPane(); renderPend();
      if (SK.pending.size) runPreview();
    }, false, null, { cls: "sk-picker" }));
  mk("sk-acct", "Account whose settings the rows show and change", accts, SK.acct, "acct", "fleet-skills-acct");
  mk("sk-launch", "Launch profile whose plugin folders the totals count", launches, SK.launch, "launch", "fleet-skills-launch");
}

function renderNotices() {
  const box = document.getElementById("sk-notices");
  box.replaceChildren(...((SK.data && SK.data.notices) || []).map((x) => el("div", { class: "notice" }, x.text)));
}

function prepare(data) {
  SK.nodes = []; SK.byId = new Map();
  index(data.machines, null, 0);
  SK.data = data;
  SK.sel = SK.sel ? SK.byId.get(SK.sel.id) || null : null;
  if (!SK.sel && storedSel) {  // after a reload: the row that was selected, with its parents open
    SK.sel = SK.byId.get(storedSel) || null;
    storedSel = "";
    for (let a = SK.sel && SK.sel.p; a; a = a.p) SK.open.add(a.id);
    if (SK.sel) saveOpen();
  }
  if (!storedOpen) {  // first visit: machines and the sources that load open, with the account settled first (quiet() needs it)
    const accts = data.machines.flatMap((m) => (m.configs || []).flatMap((c) => [c.name, ...(c.shared || [])]));
    if (!accts.includes(SK.acct)) SK.acct = accts[0] || "";
    for (const n of SK.nodes) if (n.k === "machine" || (n.k === "source" && !quiet(n))) SK.open.add(n.id);
    storedOpen = true; saveOpen();
  }
}

async function loadSkills(fresh) {
  if (SK.loading || (SK.data && !fresh)) return;
  SK.loading = true;
  const btn = document.getElementById("sk-refresh");
  btn.disabled = true;
  if (!SK.data) document.getElementById("sk-stat").textContent = "Reading the skills…";
  try {
    const data = await getJSON("/api/skills" + (fresh ? "?fresh=1" : ""));
    prepare(data);
    fillPickers();
    window.skMachines();
    renderNotices(); renderTree(); renderDone(); renderPend();
    if (!narrow()) renderPane();
    if (SK.sel && !narrow()) focusRowSoft(SK.sel.id);
    document.getElementById("n-skills").replaceChildren(el("span", { class: "n" }, String(skillCount())));
    if (fresh) skmsg("Read again.");
  } catch (e) {
    skmsg("Cannot read the skills: " + e.message, true);
    if (!SK.data) document.getElementById("sk-stat").textContent = "";
  } finally {
    SK.loading = false;
    btn.disabled = false;
  }
}

function initSkills() {
  const tree = document.getElementById("sk-tree"), dlg = document.getElementById("sk-card");
  tree.addEventListener("click", onTreeClick);
  tree.addEventListener("keydown", onTreeKey);
  const pick = (e) => {
    const k = e.target.closest(".sk-kid");
    if (!k) return;
    const n = SK.byId.get(k.dataset.id);
    if (n) select(n, true);
  };
  document.getElementById("sk-pane").addEventListener("click", pick);
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); else pick(e); });
  dlg.addEventListener("close", () => { if (SK.sel && SK.from && SK.from.isConnected) SK.from.focus(); });
  const q = document.getElementById("sk-q");
  let timer;
  q.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { SK.q = q.value.trim(); renderTree(); }, 150); });
  document.getElementById("sk-bar").addEventListener("submit", (e) => e.preventDefault());
  const toggles = (box, field, key, items, after) => {
    box.replaceChildren(...items.map(([v, word, tip]) => {
      const b = el("button", { type: "button", "aria-pressed": String(SK[field] === v), title: tip || "" }, word);
      b.addEventListener("click", () => {
        SK[field] = v;
        try { localStorage.setItem(key, v); } catch (e) { /* private mode */ }
        for (const x of box.children) x.setAttribute("aria-pressed", String(x === b));
        if (after) after();
        renderTree(); renderPane();
        const c = document.getElementById("n-skills"); if (c && SK.data) c.replaceChildren(el("span", { class: "n" }, String(skillCount())));
      });
      return b;
    }));
  };
  window.skMachines = () => {
    if (!SK.data) return;
    if (!SK.data.machines.some((m) => m.t === SK.machine)) SK.machine = SK.data.machines.length ? SK.data.machines[0].t : "";
    toggles(document.getElementById("sk-machine"), "machine", "fleet-skills-machine", SK.data.machines.map((m) => [m.t, m.t, "Show the skills of " + m.t]),
      () => { if (SK.sel && rootOf(SK.sel) !== shownMachine()) SK.sel = null; });
  };
  toggles(document.getElementById("sk-mine"), "mine", "fleet-skills-mine", [["mine", "Mine", "Only sources you can change: your plugins and your own skills"],
    ["all", "All sources", "Also the plugins installed from others' marketplaces"]], () => { if (SK.sel && SK.mine === "mine") { let a = SK.sel; while (a.p && a.k !== "source") a = a.p; if (external(a)) SK.sel = null; } });
  const seg = document.getElementById("sk-files");
  const segBtn = (v, word, tip) => {
    const b = el("button", { type: "button", "aria-pressed": String(SK.files === v), title: tip }, word);
    b.addEventListener("click", () => {
      SK.files = v;
      try { localStorage.setItem("fleet-skills-files", v); } catch (e) { /* private mode */ }
      for (const x of seg.children) x.setAttribute("aria-pressed", String(x === b));
      if (SK.sel && hiddenFile(SK.sel)) SK.sel = null;
      renderTree(); renderPane();
    });
    return b;
  };
  seg.replaceChildren(segBtn("skill", "SKILL.md", "Show only each skill's SKILL.md"), segBtn("all", "All files", "Show every file of each skill: scripts, references, assets"));
  const openAll = document.getElementById("sk-open"), closeAll = document.getElementById("sk-close"), refresh = document.getElementById("sk-refresh");
  openAll.replaceChildren(sicon("chevrons-up-down"), el("span", { class: "w" }, "Open skills")); openAll.title = "Open every source and skill";
  closeAll.replaceChildren(sicon("chevrons-down-up"), el("span", { class: "w" }, "Close all")); closeAll.title = "Close every row";
  refresh.replaceChildren(sicon("refresh-cw"), el("span", { class: "w" }, "Refresh")); refresh.title = "Read the skills again";
  openAll.addEventListener("click", () => { if (!SK.data) return; for (const n of SK.nodes) if (n.k === "machine" || n.k === "source" || n.k === "skill") SK.open.add(n.id); saveOpen(); renderTree(); });
  closeAll.addEventListener("click", () => { SK.open.clear(); saveOpen(); renderTree(); });
  refresh.addEventListener("click", () => loadSkills(true));
}
window.loadSkills = loadSkills;  // app.js opens the tab through it
initSkills();
})();
