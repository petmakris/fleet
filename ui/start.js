"use strict";
// Profiles, the first screen: where to start (GET /api/start, fleet_start.py). The server joins the start commands,
// the profiles and what each login has; this file only shows that answer and stages folder moves. Nothing here
// works out whether a tool is on. It reads when the tab opens and on "Read again"; nothing polls. A staged move
// is written only on Save, one POST /api/profiles/folder per folder. The old switches editor (profiles.js) opens
// from a profile's card. Loaded after app.js, kit.js and profiles.js. Every value reaches the page through
// textContent.

const ST = { data: null, need: new Set(), nq: "", who: "self", folder: null, cmd: null, showOn: false, staged: new Map(),
  added: [], open: {}, noprof: false, rest: false, tip: null, busy: false, barSeen: 0 };
const NONE = "";
// el() takes one level of lists; the parts here nest deeper.
const stEl = (tag, attrs, ...kids) => el(tag, attrs, ...kids.flat(Infinity));
const stPlural = (n, w) => n + " " + w + (n === 1 ? "" : "s");
const stOr = (xs) => (xs.length < 2 ? xs.join("") : xs.slice(0, -1).join(", ") + " or " + xs[xs.length - 1]);
const stAnd = (xs) => (xs.length < 2 ? xs.join("") : xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1]);
const stProfile = (name) => (name ? "profile " + name : "no profile");
const stChip = (name) => (name ? stEl("span", { class: "chip", style: "--h:" + hue(name) }, "profile " + name) : stEl("span", { class: "chip ghost" }, "no profile"));
const stIn = (p) => (p ? "a folder of profile " + p : "a folder without a profile");

// ---- the server's answer, read only

const stCmds = () => ST.data.commands.map((c) => c.name);
const stJobCmds = () => ST.data.commands.filter((c) => c.job).map((c) => c.name);
const stFolderProfiles = () => ST.data.profiles.filter((p) => !p.job).map((p) => p.name).concat([NONE]);
const stRes = (cmd, prof) => (ST.data.results[cmd] || {})[prof] || null;
// A tool whose forms count on their own (each) is one row per form where a form can be missing or needed.
const stSplit = (t) => (t.each ? t.forms.filter((f) => f.variant && f.reachable).map((f) => ({ id: "f:" + f.id, label: t.label + " " + f.variant, forms: [f], of: t.id })) : [t]);
const ST_RANK = ["on", "off-profile", "not-added", "sign-in", "down", "login-off", "no-login", "unknown"];
// What a result says of a tool (or of one form of it): the forms' words, best first.
function stEval(tool, res) {
  const cell = res ? res[tool.of || tool.id] : null;
  const all = tool.forms.map((f) => ({ f, w: cell ? cell.forms[f.id] || "unknown" : "unknown" })).sort((a, b) => ST_RANK.indexOf(a.w) - ST_RANK.indexOf(b.w));
  return { on: all[0].w === "on", w: all[0].w, all };
}
const stIsOn = (tool, cmd, prof) => stEval(tool, stRes(cmd, prof)).on;
const stNoun = (x, multi) => (!multi ? "it" : x.f.variant ? x.f.variant : x.f.kind === "connector" ? "the claude.ai tool" : x.f.via);
const stVia = (f) => (f.variant ? f.variant : f.kind === "dir" ? "" : "through " + f.via);

// "Yes, through ..." or "No; ...", one part per form. The login is named in the group's heading, not here.
function stSay(tool, r, prof) {
  const multi = tool.forms.length > 1, on = r.all.filter((x) => x.w === "on");
  if (on.length) {
    const skills = on.reduce((n, x) => n + x.f.skills, 0), how = on.filter((x) => multi || !x.f.variant).map((x) => stVia(x.f)).filter(Boolean);
    const rest = tool.each ? r.all.filter((x) => x.w !== "on" && x.f.variant) : [];
    return [stEl("span", { class: "st-yes" }, "Yes"), how.length ? ", " + stAnd(how) : "", skills ? ", " + stPlural(skills, "skill") : "", ".",
      rest.map((x) => " No " + x.f.variant + ": " + stPart(x, prof, false) + ".")];
  }
  const parts = r.all.filter((x) => !["no-login", "login-off", "unknown"].includes(x.w)).map((x) => stPart(x, prof, multi)).filter((x, i, all) => all.indexOf(x) === i);  // one clause once
  return [stEl("span", { class: "st-no" }, "No"), "; " + (parts.length ? parts.join(", and ") : stPart(r.all[0], prof, false)) + "."];
}
function stPart(x, prof, multi) {
  const it = stNoun(x, multi);
  if (x.w === "off-profile") return multi ? "profile " + prof + " turns off " + it : "profile " + prof + " turns it off";
  if (x.w === "not-added") return prof ? "profile " + prof + " does not add it" : "a folder without a profile does not get it";
  if (x.w === "sign-in") return it + " is not signed in";
  if (x.w === "down") return it + " is not answering right now";
  if (x.w === "login-off") return "it is installed but switched off in this login";
  if (x.w === "unknown") return "this login could not be read";
  return "this login does not have it";
}
// How to get a missing tool: another command here, another folder, or a sign-in. Every start it names was checked
// to give the tool (stIsOn), and for a profile's folders the profile's preferred command comes first.
const stPrefer = (prof) => (ST.data.profiles.find((p) => p.name === prof) || {}).prefer || "";
function stFix(tool, r, cmd, prof, job) {
  const first = (cs, p) => cs.slice().sort((a, b) => (b === stPrefer(p)) - (a === stPrefer(p)));
  const cmds = first((job ? stJobCmds() : stCmds()).filter((c) => c !== cmd && stIsOn(tool, c, prof)), prof);
  let s = "";
  if (cmds.length) s = job ? "A job on the login of " + stOr(cmds) + " gets it." : "Use " + (cmds[0] === stPrefer(prof) ? cmds[0] : stOr(cmds)) + " here.";
  else if (job) s = stFolderProfiles().some((p) => stIsOn(tool, cmd, p)) ? "A job that needs it must start with another profile." : "";
  else {
    const ways = stFolderProfiles().filter((p) => p !== prof).map((p) => ({ p, c: first([cmd].concat(stCmds().filter((c) => c !== cmd)), p).find((c) => stIsOn(tool, c, p)) })).filter((w) => w.c);
    const same = ways.filter((w) => w.c === cmd), w = same.length ? null : ways[0];
    if (same.length) s = "Start in " + stOr(same.map((x) => stIn(x.p))) + ".";
    else if (w) s = "Use " + w.c + " in " + stIn(w.p) + ".";
  }
  const si = r.all.find((x) => x.w === "sign-in");
  if (si) s += (s ? " Or sign in: " : "Sign in: ") + (si.f.kind === "connector" ? "open claude.ai → Settings → Connectors while signed in as this login." : "start a session with this command and type /mcp.");
  else if (r.all.some((x) => x.w === "down")) s += (s ? " Or check" : "Check") + " that the server runs.";
  return s;
}
// One plain line about a tool: the hint the computer's settings give its form, or how its several forms relate.
const ST_KIND = { plugin: "a plugin", connector: "claude.ai", server: "a local server", dir: "a plugin folder" };
function stHint(t) {
  const own = t.forms.map((f) => f.hint).filter(Boolean);
  if (own.length) return t.forms.length === 1 || !t.each ? own[0] : "";
  const kinds = t.forms.filter((f) => f.reachable).map((f) => ST_KIND[f.kind]).filter((x, i, all) => all.indexOf(x) === i);
  return !t.each && kinds.length > 1 ? "Comes through " + stOr(kinds) + ". One is enough." : "";
}

// ---- folders, with the staged moves laid over what the server said

const stOrig = (path) => ST.data.folders.concat(ST.added).find((f) => f.path === path);
function stFolders() {
  const rows = ST.data.folders.concat(ST.added).map((f) => Object.assign({}, f));
  for (const f of rows) if (ST.staged.has(f.path)) { const p = ST.staged.get(f.path); if (p) { f.kind = "here"; f.profile = p; f.from = null; } else f.kind = "none"; }
  const own = new Map(rows.filter((f) => f.kind === "here" || f.kind === "custom").map((f) => [f.path, f]));
  for (const f of rows) {
    if (own.has(f.path)) continue;
    let p = f.path, up = null;
    while (p.lastIndexOf("/") > 0) { p = p.slice(0, p.lastIndexOf("/")); if (own.has(p)) { up = own.get(p); break; } }
    const o = stOrig(f.path);
    if (up) { f.kind = "inherited"; f.profile = up.kind === "custom" ? NONE : up.profile; f.from = up.display; }
    else if (o.kind === "inherited" && !ST.data.folders.some((x) => x.display === o.from)) { f.kind = "inherited"; f.profile = o.profile; f.from = o.from; }
    else { f.kind = "none"; f.profile = NONE; f.from = null; }
  }
  return rows;
}
const stNow = (path) => stFolders().find((f) => f.path === path);
const stSavedProfile = (path) => stOrig(path).profile;
function stMove(path, prof) {
  const o = stOrig(path), same = prof ? o.kind === "here" && o.profile === prof : o.kind !== "here";
  if (same) ST.staged.delete(path); else ST.staged.set(path, prof);
  ST.open = {}; stDraw();
}
const stDeep = (f) => f.display.includes("/.");
function stRank(q, keep) {
  const item = (f) => ({ id: f.path, text: f.display, node: stEl("span", { class: "mono" }, f.display), right: stEl("span", { class: "st-r" }, f.sessions ? stPlural(f.sessions, "session") : "", stChip(f.profile)) });
  const fs = stFolders().filter((f) => !keep || keep(f));
  if (!q) return fs.filter((f) => !stDeep(f)).sort((a, b) => b.sessions - a.sessions).map(item);
  const score = (f) => { const p = f.display.toLowerCase(), segs = p.split("/"), last = segs[segs.length - 1]; return p === q || last === q ? 0 : last.startsWith(q) ? 1 : segs.includes(q) ? 2 : p.includes(q) ? 3 : 9; };
  const hit = fs.map((f) => ({ f, s: score(f) })).filter((x) => x.s < 9), plain = hit.filter((x) => q.includes(".") || !stDeep(x.f));
  return (plain.length ? plain : hit).sort((a, b) => a.s - b.s || b.f.sessions - a.f.sessions).map((x) => item(x.f));
}
const ST_FOOT = "Most used first. Folders inside a hidden folder show when you type their name.";

// ---- small parts: a note behind "?", a menu, a line to copy

const ST_HELP = {
  rule: "A login is one Claude account on this computer, with its own installs and sign-ins. A profile is a named set of changes for a group of folders. A running session keeps its tools. A change applies to the next session.",
  file: "A profile file is a small file named .claude-launch in a folder. It names the profile. Every folder below it follows it.",
  claudeai: "A tool through claude.ai is connected once in the claude.ai settings of a login. Claude Code calls it a connector.",
  server: "A local server is a tool that runs on this computer. Claude Code calls it an MCP server. Each login keeps its own list.",
  job: "A background job is unattended work that a tool starts for you. It gets the job profile whatever its folder, and nothing a start command adds.",
  rest: "Every start command and every profile was tried, background jobs too. These tools are not signed in, or are switched off or missing in every login.",
};
function stHelp(key, right) {
  const open = ST.tip === key;
  return stEl("span", { class: "st-help" + (right ? " right" : "") }, stEl("button", { type: "button", "aria-label": "Explain", "data-help": key, "aria-expanded": String(open), click: (e) => { e.stopPropagation(); ST.tip = open ? null : key; stDraw(); } }, "?"),
    open ? stEl("span", { class: "st-tip", role: "note" }, ST_HELP[key]) : null);
}
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && ST.tip) { ST.tip = null; stDraw(); } });
document.addEventListener("click", (e) => { if (ST.tip && !e.target.closest(".st-help")) { ST.tip = null; stDraw(); } });

// A list that opens under its button, in the page's own look: a tick on the current item, arrows, Enter, Escape,
// and a filter when `rank` is given (rank(text) answers the items to show, in order).
function stMenu(o) {
  const wrap = stEl("div", { class: "st-menu " + (o.cls || "") });
  const btn = stEl("button", { type: "button", class: "st-menu-btn", "aria-haspopup": "listbox", "aria-expanded": "false", title: o.title || null, "aria-label": o.title || null }, o.label, sicon("chevron-down"));
  let pop = null, at = 0, shown = [];
  const away = (e) => { if (!wrap.contains(e.target)) close(); };
  function close(focus) { if (!pop) return; pop.remove(); pop = null; btn.setAttribute("aria-expanded", "false"); document.removeEventListener("mousedown", away); if (focus) btn.focus(); }
  const pick = (it) => { if (it.disabled) return; close(true); o.onPick(it.id, it); };
  function draw(list) {
    list.replaceChildren(...shown.map((it, i) => stEl("div", { class: "st-item" + (i === at ? " cur" : "") + (it.disabled ? " off" : ""), role: "option", title: it.title || null, "aria-disabled": it.disabled ? "true" : null, "aria-selected": String(it.id === o.current),
      mousedown: (e) => { e.preventDefault(); pick(it); } }, stEl("span", { class: "st-ck" }, it.id === o.current ? sicon("check") : null), it.node, it.right || null)));
    if (list.children[at]) list.children[at].scrollIntoView({ block: "nearest" });
  }
  function open() {
    if (pop) return close(true);
    const list = stEl("div", { class: "st-list", role: "listbox", tabindex: o.rank ? null : "0" });
    const input = o.rank ? stEl("input", { type: "text", placeholder: o.placeholder || "Filter", "aria-label": o.placeholder || "Filter" }) : null;
    const fill = () => { shown = o.rank ? o.rank(input.value.trim().toLowerCase(), input.value.trim()) : o.items; at = Math.max(0, shown.findIndex((i) => i.id === o.current)); draw(list); };
    if (input) input.addEventListener("input", () => { fill(); at = 0; draw(list); });
    pop = stEl("div", { class: "st-pop", keydown: (e) => {
      if (e.key === "Escape") { e.preventDefault(); close(true); }
      else if (e.key === "ArrowDown") { e.preventDefault(); at = Math.min(shown.length - 1, at + 1); draw(list); }
      else if (e.key === "ArrowUp") { e.preventDefault(); at = Math.max(0, at - 1); draw(list); }
      else if (e.key === "Enter" && shown[at]) { e.preventDefault(); pick(shown[at]); } } }, input, list, o.foot ? stEl("p", { class: "st-foot" }, o.foot) : null);
    wrap.append(pop); fill(); btn.setAttribute("aria-expanded", "true"); (input || list).focus(); document.addEventListener("mousedown", away);
  }
  btn.addEventListener("click", open); wrap.append(btn); return wrap;
}
function stCode(text) {
  const b = stEl("button", { type: "button", class: "st-copy", "data-icon": "copy", "aria-label": "Copy", title: "Copy" }, icon("copy"));
  b.addEventListener("click", () => copy(text, b));
  return stEl("div", { class: "st-code" }, stEl("span", { "data-line": "1" }, text), b);
}
const stSeg = (items, cur, onPick, label, cls) => stEl("div", { class: "seg " + (cls || ""), role: "group", "aria-label": label }, items.map((it) => stEl("button", { type: "button", "aria-pressed": String(it.id === cur), click: () => onPick(it.id) }, it.label)));
const stCard = (id, icon, title, ...body) => stEl("section", { class: "card st-card", id }, stEl("div", { class: "card-head" }, icon ? sicon(icon) : null, stEl("h3", {}, title)), stEl("div", { class: "st-body" }, body));

// ---- 2. what do you need: tick tools, get a start line

function stBest(prof) { return ST.data.folders.filter((f) => f.profile === prof && f.kind !== "custom" && !stDeep(f)).sort((a, b) => b.sessions - a.sessions)[0] || null; }  // as saved, not as staged
function stNeed() {
  const d = ST.data, all = d.tools.filter((t) => t.reachable).flatMap(stSplit), picked = all.filter((t) => ST.need.has(t.id)), q = ST.nq.trim().toLowerCase();
  const chips = q ? all.filter((t) => t.label.toLowerCase().includes(q)).slice(0, 14) : all;
  const combos = [];
  stCmds().forEach((c, ci) => stFolderProfiles().forEach((p) => { const f = stBest(p); if (f) combos.push({ c, ci, p, f, pr: !stPrefer(p) ? 1 : stPrefer(p) === c ? 0 : 2, lacks: picked.filter((t) => !stIsOn(t, c, p)) }); }));
  // fewest missing, then the command the profile prefers (work on the work login), then the most used folder
  combos.sort((x, y) => x.lacks.length - y.lacks.length || x.pr - y.pr || y.f.sessions - x.f.sessions || x.ci - y.ci);
  const about = (c) => (d.commands.find((x) => x.name === c) || {}).about || "";
  const why = (c) => stEl("p", { class: "st-why" }, stEl("b", {}, "Why this one: "), (c.p ? "your most used folder of profile " + c.p : "your most used folder without a profile") + (c.pr === 0 ? ", with " + c.c + ", the command set for that profile." : ", with " + c.c + ".") + (about(c.c) ? " " + c.c + ": " + about(c.c) : ""));
  const ok = combos.filter((c) => !c.lacks.length), best = combos[0];
  const each = (c) => stEl("div", { class: "st-rows" }, picked.map((t) => { const r = stEval(t, stRes(c.c, c.p)); return stEl("div", { class: "st-row" }, stEl("span", { class: "st-nm" }, t.label), stEl("span", {}, stSay(t, r, c.p), r.on ? null : [" ", stEl("span", { class: "st-fix" }, stFix(t, r, c.c, c.p))])); }));
  const also = (c) => stEl("div", { class: "st-row st-also" }, stEl("span", { class: "mono st-nm" }, c.c), stEl("span", {}, "in " + stIn(c.p) + ", for example ", stEl("button", { type: "button", class: "st-link mono", title: "Check this folder below", click: () => stShow(c.f.path, c.c) }, c.f.display)));
  return stCard("st-need", "search", "What do you need?",
    stEl("label", { class: "st-search" }, sicon("search"), stEl("input", { id: "st-nq", type: "text", value: ST.nq, placeholder: "Find a tool by name", "aria-label": "Find a tool by name", input: (e) => { ST.nq = e.target.value; stDraw(); } })),
    stEl("div", { class: "st-ticks", role: "group", "aria-label": "Tools you need" }, chips.length ? chips.map((t) => stEl("button", { type: "button", class: "st-tick", "aria-pressed": String(ST.need.has(t.id)), click: () => { ST.need.has(t.id) ? ST.need.delete(t.id) : ST.need.add(t.id); ST.nq = ""; stDraw(); } }, ST.need.has(t.id) ? sicon("check") : null, stEl("span", { class: "st-tl" }, t.label, stHint(t) ? stEl("small", {}, stHint(t)) : null))) : stEl("span", { class: "dim" }, "No tool has that name.")),
    !picked.length ? stEl("div", { class: "st-wait" }, "Tick one tool or more. The answer is one line to paste.") : !best ? stEl("div", { class: "st-wait" }, "No folder is listed yet, so there is no line to give.") : ok.length ? [
      stEl("p", { class: "st-ans" }, "Start like this for " + stAnd(picked.map((t) => t.label)) + "."), stCode("cd " + best.f.display + " && " + best.c), why(best), each(best),
      ok.length > 1 ? [stEl("p", { class: "st-lab" }, "These starts work too"), stEl("div", { class: "st-rows" }, ok.slice(1, 4).map(also), ok.length > 4 ? stEl("div", { class: "st-row" }, stEl("span", { class: "dim" }, "And " + (ok.length - 4) + " more.")) : null)] : stEl("p", { class: "dim" }, "No other start gives all of them.")] : [
      stEl("p", { class: "st-ans" }, "No single start gives all of them today."), stEl("p", { class: "st-lab" }, "The closest start"), stCode("cd " + best.f.display + " && " + best.c), why(best), each(best)]);
}

// ---- 3. check a folder: a folder and a start command (or a background job) give a result

const stGroupOf = (w) => (w === "off-profile" || w === "not-added" ? "prof" : w === "sign-in" ? "signin" : w === "down" ? "down" : "lack");
function stOutcome(cmd, prof, job, folder) {
  const d = ST.data, res = stRes(cmd, prof), base = stRes(cmd, NONE), command = d.commands.find((c) => c.name === cmd);
  const tools = d.tools.filter((t) => t.reachable), on = (t, r) => stEval(t, r).on;
  const byCmd = (t) => command.adds.includes(t.label) && on(t, base);
  const has = tools.filter((t) => on(t, base) && !byCmd(t)), adds = job ? [] : tools.filter(byCmd), plus = tools.filter((t) => !on(t, base) && on(t, res)), minus = tools.filter((t) => on(t, base) && !byCmd(t) && !on(t, res)), got = tools.filter((t) => on(t, res));
  const miss = tools.flatMap(stSplit).map((t) => ({ t, r: stEval(t, res) })).filter((x) => !x.r.on);
  const names = (ts) => (ts.length ? ts.slice(0, 3).map((t) => t.label).join(", ") + (ts.length > 3 ? " and " + (ts.length - 3) + " more" : "") : "nothing");
  const skills = got.reduce((n, t) => n + stEval(t, res).all.filter((x) => x.w === "on").reduce((m, x) => m + x.f.skills, 0), 0);
  const box = (k, v, l, cls) => stEl("div", { class: "st-box " + (cls || "") }, stEl("div", { class: "st-k" }, k), stEl("div", { class: "st-v" }, v), stEl("div", { class: "st-l" }, l));
  const op = (c, n) => stEl("div", { class: "st-op", "aria-label": n }, c);
  const src = job ? ["A background job always gets this profile, whatever its folder. ", stHelp("job")] : folder.kind === "here" ? ["This folder has a profile file ", stHelp("file"), " that names it."]
    : folder.kind === "inherited" ? ["It follows ", stEl("span", { class: "mono" }, folder.from), ", the nearest folder above with a profile file ", stHelp("file"), "."] : folder.kind === "custom" ? ["A hand-written profile file ", stHelp("file"), " in this folder decides. Fleet does not read it."] : ["No profile file ", stHelp("file"), " is here or above."];
  const staged = folder && stNow(folder.path).profile !== folder.profile ? stEl("span", { class: "st-after" }, "will get " + stProfile(stNow(folder.path).profile) + " after Save") : null;
  const title = { prof: "The profile turns it off or does not add it", lack: cmd + " does not have it", signin: "Not signed in on " + cmd, down: "Not answering right now" };
  return [
    stEl("div", { class: "st-eq", role: "group", "aria-label": "How the tools add up" },
      box("The login has", stPlural(has.length, "tool"), "installed and signed in"), op("+", "plus"),
      box(job ? "A job adds" : "The command " + cmd + " adds", String(adds.length), job ? "nothing from a start command" : names(adds)), op("+", "plus"),
      box(prof ? "Profile " + prof + " adds" : "No profile adds", String(plus.length), names(plus)), op("−", "minus"),
      box(prof ? "Profile " + prof + " turns off" : "No profile turns off", String(minus.length), minus.length ? names(minus) : "nothing to turn off here"), op("=", "equals"),
      box("This session gets", stPlural(got.length, "tool"), stPlural(skills, "skill") + " in them", "st-sum")),
    stEl("p", { class: "st-ans2" }, job ? ["A background job on the login of ", stEl("span", { class: "mono" }, cmd), " gets "] : [stEl("span", { class: "mono" }, folder.display), " gets "], stChip(prof), ". ", stEl("span", { class: "dim" }, src), staged ? [" ", staged] : null),
    job ? null : stCode("cd " + folder.display + " && " + cmd),
    stEl("p", { class: "st-lab" }, miss.length ? stPlural(miss.length, "tool") + " another start can give you, and why not this one" : "Nothing is missing. Every tool a start can give is on."),
    Object.keys(title).map((g) => { const rows = miss.filter((x) => stGroupOf(x.r.w) === g); return rows.length ? [stEl("div", { class: "st-grp" }, stEl("span", { class: "st-dot " + g }), title[g], stEl("span", { class: "count" }, String(rows.length))),
      stEl("div", { class: "st-rows" }, rows.map((x) => stEl("div", { class: "st-row" }, stEl("span", { class: "st-nm" }, x.t.label), stEl("span", {}, stSay(x.t, x.r, prof), " ", stEl("span", { class: "st-fix" }, stFix(x.t, x.r, cmd, prof, job))))))] : null; }),
    stEl("div", { class: "st-legend" }, stEl("span", {}, "Words used here:"), stEl("span", {}, "through claude.ai", stHelp("claudeai")), stEl("span", {}, "local server", stHelp("server"))),
    stEl("button", { type: "button", class: "st-link", "aria-expanded": String(ST.showOn), click: () => { ST.showOn = !ST.showOn; stDraw(); } }, ST.showOn ? "Hide the tools that are on" : "Show the " + stPlural(got.length, "tool") + " that are on"),
    ST.showOn ? stEl("div", { class: "st-rows" }, got.map((t) => stEl("div", { class: "st-row" }, stEl("span", { class: "st-nm" }, t.label), stEl("span", {}, stSay(t, stEval(t, res), prof))))) : null];
}
function stCheck() {
  const d = ST.data, canJob = !!d.jobProfile && stJobCmds().length > 0, job = ST.who === "job" && canJob, cmds = job ? stJobCmds() : stCmds();
  if (job && !cmds.includes(ST.cmd)) ST.cmd = cmds[0];  // a job shows its result at once, for the first login
  const f = ST.folder ? stOrig(ST.folder) : null, ready = ST.cmd && (job || f);
  const waitFor = [!job && !f ? "a folder" : null, !ST.cmd ? "a start command" : null].filter(Boolean);
  return stCard("st-check", "terminal", "Check a folder",
    canJob ? stEl("div", { class: "st-step" }, stEl("b", {}, "Who starts it"), stEl("div", { class: "st-opts" }, stSeg([{ id: "self", label: "You, in a folder" }, { id: "job", label: "A background job" }], job ? "job" : "self", (id) => { if (id === "job" && ST.who !== "job") ST.cmd = stJobCmds()[0]; ST.who = id; stDraw(); }, "Who starts it"), stHelp("job"))) : null,
    job ? null : stEl("div", { class: "st-step" }, stEl("b", {}, f ? "Folder" : "Pick a folder"), stEl("div", { class: "st-opts" },
      stMenu({ label: f ? stEl("span", { class: "mono" }, f.display) : "Choose a folder", title: "Choose a folder", current: ST.folder, placeholder: "Type a folder name", rank: (q) => stRank(q), foot: ST_FOOT, onPick: (id) => { ST.folder = id; stDraw(); } }))),
    stEl("div", { class: "st-step" }, stEl("b", {}, job ? "Login" : ST.cmd ? "Start command" : "Pick a start command"), stEl("div", { class: "st-opts" }, stSeg(cmds.map((c) => ({ id: c, label: c })), ST.cmd, (id) => { ST.cmd = id; stDraw(); }, job ? "Login" : "Start command", "st-cmds"), job ? stEl("span", { class: "dim st-small" }, "A job runs on one of these logins.") : null)),
    ready ? stOutcome(ST.cmd, job ? d.jobProfile : f.profile, job, job ? null : f) : stEl("div", { class: "st-wait" }, "Pick " + waitFor.join(" and ") + ". The result shows here."));
}
function stShow(path, cmd) { ST.who = "self"; ST.folder = path; if (cmd) ST.cmd = cmd; stDraw(); const c = document.getElementById("st-check"); if (c) c.scrollIntoView({ block: "start" }); }

// ---- 4 and 6. the profiles with their folder trees, and the folders without a profile

function stTree(folders) {
  const root = { name: "", path: "", kids: new Map(), f: null };
  for (const f of folders) { let n = root, path = ""; for (const seg of f.display.split("/").filter(Boolean)) { path += "/" + seg; if (!n.kids.has(seg)) n.kids.set(seg, { name: seg, path, kids: new Map(), f: null }); n = n.kids.get(seg); } n.f = f; }
  const total = (n) => (n.f ? n.f.sessions : 0) + n.kids.reduce((s, k) => s + total(k), 0);
  const fix = (n) => { let kids = [...n.kids.values()].map(fix);
    kids = kids.map((k) => { while (!k.f && k.kids.length === 1) { const c = k.kids[0]; k = Object.assign({}, c, { name: k.name + "/" + c.name }); } return k; });
    const out = Object.assign({}, n, { kids }); out.kids.sort((a, b) => total(b) - total(a) || a.name.localeCompare(b.name)); return out; };
  return fix(root);
}
// A folder with many folders inside that hold nothing further starts closed, as one row "14 folders inside".
const ST_MANY = 6;
const stMany = (k, tree) => k.kids.length >= ST_MANY && k.kids.every((c) => !c.kids.length) && !(tree.kids.length === 1 && tree.kids[0] === k);
function stTreeView(id, folders) {
  const tree = stTree(folders);
  if (!ST.open[id]) { const s = new Set(); const walk = (n) => n.kids.forEach((k) => { if (!k.name.startsWith(".") && !k.name.includes("/.") && !stMany(k, tree)) s.add(k.path); walk(k); }); walk(tree); ST.open[id] = s; }
  const open = ST.open[id], names = ST.data.profiles.filter((p) => !p.job).map((p) => p.name);
  const move = (f) => { const inh = f.kind === "inherited", custom = f.kind === "custom";
    if (custom) return stEl("span", { class: "dim st-small", title: "A hand-written profile file decides here. Edit it by hand." }, "hand-written");
    return stMenu({ cls: "end st-mv", label: "Move to", title: "Move " + f.display + " to another profile", current: f.profile,
      items: names.map((n) => ({ id: n, node: stEl("span", {}, "profile " + n) })).concat([{ id: NONE, node: stEl("span", {}, "no profile"), disabled: inh, title: inh ? "It follows " + f.from + ". Move that folder." : null, right: inh ? stEl("span", { class: "st-small" }, "follows the folder above") : null }]),
      onPick: (p) => { if (p !== f.profile) stMove(f.path, p); } }); };
  const inside = (n) => (n.kids.length && !open.has(n.path) ? stEl("button", { type: "button", class: "st-link st-in", click: () => { open.add(n.path); stDraw(); } }, stPlural(n.kids.length, "folder") + " inside") : null);
  const row = (n) => { if (!n.f) return [stEl("span", { class: "st-tn dim" }, n.name), inside(n)];
    return [stEl("span", { class: "st-tn" }, stEl("button", { type: "button", title: "Check " + n.f.display + " above", click: () => stShow(n.f.path) }, n.name)), inside(n), ST.staged.has(n.f.path) || stSavedProfile(n.f.path) !== n.f.profile ? stEl("span", { class: "st-after" }, "after Save") : null,
      stEl("span", { class: "st-n" }, n.f.sessions ? stPlural(n.f.sessions, "session") : ""), move(n.f)]; };
  const view = (node, top) => stEl("ul", { class: top ? "st-tree" : "" }, node.kids.map((k) => { const kids = k.kids.length, isOpen = open.has(k.path);
    return stEl("li", {}, stEl("div", { class: "st-line" }, kids ? stEl("button", { type: "button", class: "st-tog", "aria-expanded": String(isOpen), "aria-label": (isOpen ? "Close " : "Open ") + k.name, click: () => { isOpen ? open.delete(k.path) : open.add(k.path); stDraw(); } }, sicon(isOpen ? "chevron-down" : "chevron-right")) : stEl("span", { class: "st-sp" }), row(k)),
      kids && isOpen ? view(k) : null); }));
  return stEl("div", { class: "st-tr" }, stEl("div", { class: "st-colhead" }, "sessions started here"), view(tree, true));
}
function stAddMenu(name) {
  return stMenu({ label: [sicon("plus"), "Add a folder"], title: "Add a folder to profile " + name, placeholder: "Type a folder name or a path", foot: ST_FOOT,
    rank: (q, typed) => { const items = stRank(q, (f) => !(f.kind === "here" && f.profile === name) && f.kind !== "custom");
      if ((typed.startsWith("/") || typed.startsWith("~/")) && !stFolders().some((f) => f.display === typed || f.path === typed)) items.unshift({ id: "new:" + typed, node: stEl("span", {}, "Add the folder ", stEl("span", { class: "mono" }, typed)) });
      return items; },
    onPick: (id) => { if (id.startsWith("new:")) { const typed = id.slice(4).replace(/\/+$/, ""), path = typed.startsWith("~/") ? ST.data.home + typed.slice(1) : typed; ST.added.push({ path, display: tilde(path), sessions: 0, kind: "none", profile: NONE, from: null }); stMove(path, name); } else stMove(id, name); } });
}
function stProfileCard(p) {
  const fs = stFolders().filter((f) => f.profile === p.name), saved = ST.data.folders.filter((f) => f.profile === p.name).length;
  const off = (p.claudeAiOff ? ["every tool through claude.ai"] : []).concat(p.turnsOff);
  return stEl("section", { class: "card st-pc", "data-profile": p.name }, stEl("div", { class: "card-head" }, stChip(p.name), stEl("span", { class: "grow" }), p.job ? [stEl("span", { class: "count" }, "background jobs"), stHelp("job", true)] : stEl("span", { class: "count" }, stPlural(saved, "folder"))),
    stEl("div", { class: "st-body" },
      p.job ? stEl("p", {}, "Used by background jobs, never by a folder. You do not start it yourself.") : null,
      stEl("dl", { class: "st-kv" }, stEl("dt", {}, "Adds"), stEl("dd", {}, p.adds.length ? p.adds.join(", ") : stEl("span", { class: "dim" }, "nothing")), stEl("dt", {}, "Turns off"), stEl("dd", {}, off.length ? off.join(", ") : stEl("span", { class: "dim" }, "nothing"))),
      p.emptyDirs && p.emptyDirs.length ? stEl("p", { class: "dim st-small" }, "It also names " + stAnd(p.emptyDirs) + ", where no skill was found.") : null,
      stEl("div", { class: "st-acts" }, p.job ? null : stAddMenu(p.name), stEl("button", { type: "button", class: "act", "data-edit": p.name, click: () => stSwitches(p.name) }, sicon("pencil"), "Edit this profile's switches"))),
    p.job ? null : fs.length ? stTreeView(p.name, fs) : stEl("p", { class: "st-none dim" }, "No folder uses it yet. Add one."));
}
function stSwitches(name) {  // the old editor of profiles.js, for a profile's own switches
  document.getElementById("st-main").hidden = true; document.getElementById("p-old").hidden = false;
  P.folder = null; P.editing = name; P.draft = null;
  if (P.data) renderProfiles(); else loadProfiles();
}

// ---- the save bar: staged moves, what each folder gains and loses, Revert and Save

function stChanges() {
  const d = ST.data, first = d.commands.length ? d.commands[0].name : null, now = stFolders(), out = [];
  for (const [path, prof] of ST.staged) {
    const f = now.find((x) => x.path === path), was = stSavedProfile(path);
    // counted with the start command the folder will be used with: the new profile's preferred one (work on the work login)
    const cmd = stPrefer(f.profile) || stPrefer(was) || first, below = now.filter((x) => x.path.startsWith(path + "/") && stSavedProfile(x.path) !== x.profile).length;
    let text = f.display + " will get " + stProfile(f.profile) + (below ? ", and so will " + stPlural(below, "folder") + " below it" : "") + ".";
    if (cmd && was !== f.profile) {
      const tools = d.tools.filter((t) => t.reachable).flatMap(stSplit), gain = tools.filter((t) => !stIsOn(t, cmd, was) && stIsOn(t, cmd, f.profile)).map((t) => t.label), lose = tools.filter((t) => stIsOn(t, cmd, was) && !stIsOn(t, cmd, f.profile)).map((t) => t.label);
      text += gain.length || lose.length ? " With " + cmd + " it will" + (gain.length ? " gain " + stAnd(gain) : "") + (gain.length && lose.length ? " and" : "") + (lose.length ? " lose " + stAnd(lose) : "") + "." : " Its tools stay the same with " + cmd + ".";
    }
    out.push(text);
  }
  return out;
}
async function stSave() {
  if (ST.busy) return;
  ST.busy = true; pmsg("");
  const failed = [];
  for (const [path, prof] of [...ST.staged]) {
    try { await post("/api/profiles/folder", { folder: path, profile: prof || null }); ST.staged.delete(path); }
    catch (e) { failed.push(tilde(path) + ": " + e.message); }
  }
  ST.busy = false; ST.added = ST.added.filter((f) => ST.staged.has(f.path)); ST.open = {};
  if (failed.length) pmsg("Not saved: " + failed.join(" "), true); else pmsg("Saved. New sessions in these folders use the new profile.");
  P.data = null;
  await loadStart();
}
function stBar() {
  const list = stChanges();
  const fresh = list.length > ST.barSeen; ST.barSeen = list.length;
  if (!list.length) return null;
  return stEl("div", { class: "st-bar" + (fresh ? " st-new" : ""), id: "st-bar", role: "status" }, stEl("div", { class: "grow" }, stEl("b", {}, stPlural(list.length, "move") + " not saved. Nothing has changed yet."), stEl("ul", {}, list.map((x) => stEl("li", {}, x)))),
    stEl("button", { type: "button", class: "act", id: "st-revert", click: () => { ST.staged.clear(); ST.added = []; ST.open = {}; stDraw(); } }, sicon("rotate-ccw"), "Revert"),
    stEl("button", { type: "button", class: "act primary", id: "st-save", disabled: ST.busy, click: stSave }, "Save"));
}

// ---- the page

function stDraw() {
  const main = document.getElementById("st-main"), d = ST.data;
  if (!d) return;
  if (!d.configured) return main.replaceChildren(stEl("section", { class: "card st-card" }, stEl("div", { class: "st-body" }, stEl("p", {}, d.notConfigured || "Profiles are not set up on this computer."))));
  const y = scrollY, active = document.activeElement, fq = active && active.id === "st-nq", pos = fq ? active.selectionStart : 0;
  const adds = d.commands.filter((c) => c.adds.length).map((c) => c.name + " also adds " + stAnd(c.adds));
  const none = stFolders().filter((f) => f.profile === NONE && f.kind !== "custom"), savedNone = d.folders.filter((f) => f.profile === NONE).length;
  const sugg = none.filter((f) => f.kind === "none" && f.suggest && d.profiles.some((p) => p.name === f.suggest.profile));
  const rest = d.tools.filter((t) => !t.reachable), bar = stBar(), first = d.commands.length ? d.commands[0].name : null;
  const refresh = stEl("button", { type: "button", class: "act", id: "st-refresh", title: "Read every login's plugins and servers again. It takes a few seconds.", click: async () => { refresh.disabled = true; await loadStart(true); } }, sicon("refresh-cw"), "Read again");
  main.className = "st-page" + (bar ? " has-bar" : "");
  main.replaceChildren(...[
    stEl("section", { class: "card st-rule" }, stEl("h2", {}, "The start command picks the login" + (adds.length ? ", and " + adds.join(", and ") : "") + ". The folder picks the profile, which adds some tools and turns others off."), stHelp("rule", true), stEl("span", { class: "grow" }), refresh),
    d.toolsError ? stEl("p", { class: "h-msg bad" }, "The server list could not be read: " + d.toolsError) : null,
    !d.hasCommands ? stEl("section", { class: "card st-card" }, stEl("div", { class: "st-body" }, stEl("p", {}, "No start command is set up yet. Add a \"commands\" list to profiles.json in the fleet's folder: for each command its name, its login folder, one sentence about it and the plugin folders it adds."))) : [stNeed(), stCheck()],
    stEl("div", { class: "st-sec" }, stEl("h2", {}, "Your profiles"), stEl("span", { class: "dim" }, stPlural(d.profiles.length, "profile") + ". The folder you start in picks one." + (d.jobProfile ? " Profile " + d.jobProfile + " is for background jobs." : ""))),
    stEl("div", { class: "st-profs" }, d.profiles.filter((p) => !p.job).sort((x, y) => y.folders - x.folders).concat(d.profiles.filter((p) => p.job)).map(stProfileCard)),
    d.hasCommands ? [stEl("div", { class: "st-sec" }, stEl("h2", {}, "Your start commands"), stEl("span", { class: "dim" }, "Each one is a login with its own installs and sign-ins." + (d.noCommand.length ? " " + (d.noCommand.length === 1 ? "One more login, " : "More logins, ") + d.noCommand.join(", ") + (d.noCommand.length === 1 ? ", has" : ", have") + " no start command." : ""))),
      stEl("div", { class: "st-cmds4" }, d.commands.map((c) => stEl("section", { class: "card st-cc" }, stEl("span", { class: "mono st-cn" }, c.name), stEl("span", { class: "st-about" }, c.about), c.adds.length ? stEl("span", { class: "dim st-small" }, "It always adds " + stAnd(c.adds) + ", wherever you start.") : null, c.known ? null : stEl("span", { class: "st-no st-small" }, "Its login folder " + c.dir + " was not found."))))] : null,
    stEl("section", { class: "card", id: "st-noprof" }, stEl("div", { class: "st-plain" }, stEl("h3", {}, "Folders without a profile (" + savedNone + ")"), stEl("span", { class: "dim grow" }, "Sessions here get everything the login has, which is often more than you want."),
      stEl("button", { type: "button", class: "act", "aria-expanded": String(ST.noprof), click: () => { ST.noprof = !ST.noprof; stDraw(); } }, sicon(ST.noprof ? "chevron-down" : "chevron-right"), ST.noprof ? "Hide the folders" : "Show and move the folders")),
      sugg.length ? stEl("div", { class: "st-sugg" }, stEl("p", { class: "st-lab" }, sugg.length === 1 ? "One of them looks like it belongs to a profile" : sugg.length + " of them look like they belong to a profile"),
        stEl("div", { class: "st-rows" }, sugg.map((f) => stEl("div", { class: "st-row" }, stEl("span", { class: "st-nm mono" }, f.display), stEl("span", {}, stEl("button", { type: "button", class: "act", "data-suggest": f.display, title: "Nothing changes until you press Save.", click: () => stMove(f.path, f.suggest.profile) }, "Move to profile " + f.suggest.profile), " ", stEl("span", { class: "st-fix" }, "Suggested because " + f.suggest.why + ".")))))) : null,
      ST.noprof ? stTreeView(NONE, none) : null),
    stEl("section", { class: "card", id: "st-rest" }, stEl("div", { class: "st-plain" }, stEl("h3", {}, stPlural(rest.length, "tool") + " that no start can turn on today"), stHelp("rest"), stEl("span", { class: "grow" }),
      stEl("button", { type: "button", class: "act", "aria-expanded": String(ST.rest), click: () => { ST.rest = !ST.rest; stDraw(); } }, sicon(ST.rest ? "chevron-down" : "chevron-right"), ST.rest ? "Hide them" : "Show them")),
      ST.rest && first ? stEl("div", { class: "st-hid" }, stEl("div", { class: "st-rows" }, rest.map((t) => { const best = stCmds().map((c) => stEval(t, stRes(c, NONE))).sort((a, b) => ST_RANK.indexOf(a.w) - ST_RANK.indexOf(b.w))[0];
        return stEl("div", { class: "st-row" }, stEl("span", { class: "st-nm" }, t.label), stEl("span", { class: "st-fix" }, t.forms[0].kind === "connector" ? "A tool through claude.ai. " : t.forms[0].kind === "plugin" ? "A plugin. " : "A local server. ", stSay(t, best, NONE))); }))) : null),
    bar].flat(Infinity).filter(Boolean));
  scrollTo(0, y);
  if (fq) { const q = document.getElementById("st-nq"); q.focus(); q.setSelectionRange(pos, pos); }
}

async function loadStart(refresh) {
  const main = document.getElementById("st-main");
  if (!ST.data) main.replaceChildren(stEl("p", { class: "dim" }, "Reading the profiles and every login. This takes a few seconds the first time."));
  try {
    ST.data = await getJSON("/api/start" + (refresh ? "?refresh=1" : ""));
    if (!H.home) H.home = ST.data.home;
    for (const path of [...ST.staged.keys()]) if (!stOrig(path)) ST.staged.delete(path);
    if (ST.folder && !stOrig(ST.folder)) ST.folder = null;
    if (ST.cmd && !stCmds().includes(ST.cmd)) ST.cmd = null;
    stDraw();
  } catch (e) { pmsg("Cannot load the profiles: " + e.message, true); }
}
document.getElementById("p-back").addEventListener("click", () => {
  if (typeof leaveDraft === "function" && !leaveDraft()) return;
  document.getElementById("p-old").hidden = true; document.getElementById("st-main").hidden = false;
  loadStart();
});
addEventListener("beforeunload", (e) => { if (ST.staged.size) { e.preventDefault(); e.returnValue = ""; } });
