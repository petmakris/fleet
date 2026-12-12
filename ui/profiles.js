"use strict";
// Profiles: which launch profile each folder's new sessions get, and what each profile keeps (GET /api/profiles,
// fleet_profiles.py). Restored on 12 December 2026 from the fleet page of 7 December, for this computer only. The
// page reads when the tab opens and when Refresh is pressed; nothing polls. Writes: a folder's profile
// (POST /api/profiles/folder) and a profile's switches (POST /api/profiles/save, which commits and pushes the
// profile's two files). Loaded after app.js and kit.js. Every value reaches the page through textContent.

// ---------------------------------------------------------------- Profiles

// P.folder: a listed folder's absolute path, or null for every folder. P.editing: the profile whose switches show.
// P.draft: the switches as edited and not yet saved, or null. P.closed: tree nodes folded by hand (or by default).
const P = { data: null, folder: null, editing: null, draft: null, busy: false, closed: null };
const GROUPS = [
  { kind: "pluginDir", title: "Plugin folders", icon: "folder", note: "Loaded with --plugin-dir: skills, commands and hooks from a local checkout." },
  { kind: "mcp", title: "MCP servers", icon: "server", note: "Off means denied in the profile's settings." },
  { kind: "plugin", title: "Marketplace plugins", icon: "package", note: "Installed plugins; off means disabled for this profile." },
];
const pmsg = (text, bad) => flash("p-msg", text, bad);

const isOn = (d, t) => (t.kind === "pluginDir" ? d.pluginDirs.includes(t.id) : t.kind === "mcp" ? !d.denied.includes(t.id) : t.loginOff ? d.enabledPlugins.includes(t.id) : !d.disabledPlugins.includes(t.id));
const flip = (list, id) => (list.includes(id) ? list.filter((x) => x !== id) : list.concat([id]));
const draftOf = (p) => ({ pluginDirs: p.pluginDirs.slice(), denied: p.denied.slice(), disabledPlugins: p.disabledPlugins.slice(), enabledPlugins: (p.enabledPlugins || []).slice() });
const profileNamed = (name) => (P.data ? P.data.profiles.find((p) => p.name === name) || null : null);
const usersOf = (name) => P.data.folders.filter((f) => f.source.profile === name);

// The tools whose switch differs between the saved profile and the draft.
function changed() {
  const p = profileNamed(P.editing);
  if (!p || !P.draft) return [];
  return P.data.tools.filter((t) => isOn(p, t) !== isOn(P.draft, t));
}
const isDirty = () => changed().length > 0;

function leaveDraft() {
  if (!isDirty()) return true;
  if (!confirm("Discard unsaved changes to " + P.editing + "?")) return false;
  P.draft = null;
  return true;
}

function sourceLine(s) {
  if (s.kind === "here") return [el("span", {}, "New sessions here run"), chip(s.profile), el("span", { class: "dim" }, "set in this folder")];
  if (s.kind === "inherited" && s.profile) return [el("span", {}, "New sessions here run"), chip(s.profile), el("span", { class: "dim" }, "inherited from "), el("code", {}, s.from)];
  if (s.kind === "inherited") return [el("span", {}, "A hand-written file in "), el("code", {}, s.from), el("span", {}, " decides.")];
  if (s.kind === "custom") return [el("span", {}, "A hand-written .claude-launch in this folder decides its tools.")];
  return [el("span", {}, "No profile applies here, so new sessions get the launcher's defaults.")];
}

// ---- the folder tree: connector lines, a folder icon per row, the profile as a coloured chip

function renderProfilesTree() {
  const box = document.getElementById("p-tree");
  const folders = P.data.folders;
  const byKey = new Map(folders.map((f) => [folderKey({ folder: f.path }), f]));
  const { top, base } = folderTree(folders.map((f) => ({ folder: f.path })));
  const used = (n) => folders.reduce((sum, x) => { const k = folderKey({ folder: x.path }); return sum + (k === n.path || k.startsWith(n.path + "/") ? x.sessions : 0); }, 0);
  const byUse = (list) => list.map((n) => [used(n), n]).sort((a, b) => b[0] - a[0] || a[1].seg.localeCompare(b[1].seg)).map((x) => x[1]);
  if (!P.closed) {  // a folder with many subfolders (a pile of scratch runs) starts folded
    P.closed = new Set();
    const walk = (n) => { if (n.kids.size > 8) P.closed.add(n.path); n.kids.forEach(walk); };
    walk(base);
  }
  const selKey = P.folder ? folderKey({ folder: P.folder }) : null;
  const pick = (f) => { if (!f || !leaveDraft()) return; P.folder = f.path; P.editing = f.source.profile; P.draft = null; renderProfiles(); };
  const item = (n) => {
    const f = byKey.get(n.path);
    const kids = byUse([...n.kids.values()]);
    const closed = P.closed.has(n.path) && !(selKey && selKey.startsWith(n.path + "/"));
    const onPath = selKey && (selKey === n.path || selKey.startsWith(n.path + "/"));
    const tog = kids.length ? el("button", { type: "button", class: "t-tog", "aria-label": (closed ? "Open " : "Fold ") + n.seg, "aria-expanded": closed ? "false" : "true" }, sicon(closed ? "chevron-right" : "chevron-down"))
      : el("span", { class: "t-tog t-none" });
    if (kids.length) tog.addEventListener("click", () => { P.closed.has(n.path) ? P.closed.delete(n.path) : P.closed.add(n.path); renderProfilesTree(); });
    const s = f ? f.source : null;
    const right = s && s.profile ? chip(s.profile, s.kind === "here" ? "" : "ghost") : kids.length && closed ? el("span", { class: "t-n" }, String(kids.length)) : null;
    const row = el("button", { type: "button", class: "t-row" + (f && P.folder === f.path ? " sel" : "") + (f ? "" : " pass"), disabled: !f, title: f ? f.display + (s.kind === "inherited" && s.profile ? ", inherits " + s.profile : "") : null, "aria-current": f && P.folder === f.path ? "true" : null },
      sicon("folder", "t-ic"), el("span", { class: "t-name" }, ...slashBreaks(n.seg)), right);
    row.addEventListener("click", () => pick(f));
    return el("li", { class: onPath ? "on-path" : "" }, el("div", { class: "t-line" }, tog, row), kids.length && !closed ? el("ul", {}, kids.map(item)) : null);
  };
  const all = el("button", { type: "button", class: "t-row t-all" + (P.folder === null ? " sel" : ""), "aria-current": P.folder === null ? "true" : null },
    sicon("layers", "t-ic"), el("span", { class: "t-name" }, "All folders"), el("span", { class: "t-n" }, P.data.profiles.length + " profiles"));
  all.addEventListener("click", () => { if (!leaveDraft()) return; P.folder = null; P.editing = null; P.draft = null; renderProfiles(); });
  const rootLabel = base.seg && base !== top ? el("div", { class: "t-root mono", title: base.seg }, base.seg.replace(/^\/?/, "")) : null;
  box.replaceChildren(all, ...(rootLabel ? [rootLabel] : []), el("ul", { class: "t-tree" }, byUse([...base.kids.values()]).map(item)));
}

// ---- writes

async function setFolderProfile(name) {
  if (P.busy) return;
  P.busy = true; pmsg("");
  try {
    const d = await post("/api/profiles/folder", { folder: P.folder, profile: name });
    const f = P.data.folders.find((x) => x.path === P.folder);
    pmsg((f ? f.display : P.folder) + (name ? " now uses " + name + "." : " now inherits."));
    P.editing = d.source.profile; P.draft = null;
  } catch (e) { pmsg(e.message, true); }
  P.busy = false;  // before the reload, which draws the select: drawn while busy, it would stay disabled
  await loadProfiles();
}

async function saveProfile(btn) {
  if (P.busy || !P.draft) return;
  const p = profileNamed(P.editing);
  P.busy = true; btn.disabled = true; btn.textContent = "Saving"; pmsg("");
  try {
    const tools = P.data.tools;
    const r = await post("/api/profiles/save", { name: p.name, denied: P.draft.denied, disabledPlugins: P.draft.disabledPlugins, enabledPlugins: P.draft.enabledPlugins,
      pluginDirs: tools.filter((t) => t.kind === "pluginDir" && isOn(P.draft, t)).map((t) => t.id).concat(P.draft.pluginDirs.filter((d) => !tools.some((t) => t.id === d))) });
    if (!r.committed) pmsg("No change to save.");
    else if (r.pushed) pmsg("Saved and pushed: " + r.message);
    else if (!r.hasRemote) pmsg("Saved and committed " + r.commit + ". The repository has no remote to push to.");
    else pmsg("Committed " + r.commit + ", but the push failed: " + r.pushError, true);
    P.draft = null;
    P.busy = false;
    await loadProfiles();
  } catch (e) { pmsg(e.message, true); btn.disabled = false; btn.textContent = "Save and push"; } finally { P.busy = false; }
}

// ---- the right-hand side

const profileOptions = () => P.data.profiles.map((p) => {
  const n = usersOf(p.name).length;
  return { value: p.name, title: p.name, chip: p.name, sub: p.repo + " · " + (n ? n + (n === 1 ? " folder" : " folders") : "no folder") };
});

function scopeCard() {
  const d = P.data;
  const f = P.folder ? d.folders.find((x) => x.path === P.folder) : null;
  if (!f) {
    const rows = d.profiles.map((p) => {
      const users = usersOf(p.name);
      const li = el("li", { class: "pl-row" + (P.editing === p.name ? " sel" : "") },
        el("button", { type: "button", class: "pl-pick", "aria-pressed": P.editing === p.name ? "true" : "false" },
          chip(p.name), el("code", { class: "pl-repo" }, p.repo),
          el("span", { class: "pl-n" }, users.length ? users.length + (users.length === 1 ? " folder" : " folders") : "unused")),
        users.length ? el("div", { class: "pl-users" }, users.map((u) => el("span", { class: "tag mono" }, u.display))) : null);
      li.querySelector("button").addEventListener("click", () => { if (!leaveDraft()) return; P.editing = p.name; P.draft = null; renderProfiles(); });
      return li;
    });
    return el("section", { class: "card" }, el("div", { class: "card-head" }, el("h3", {}, "Every profile"), el("span", { class: "dim" }, "Pick one to see and change its switches.")),
      el("ul", { class: "pl" }, rows));
  }
  const s = f.source;
  const crumbs = f.display.split("/").filter(Boolean);
  const head = el("div", { class: "card-head" }, el("h3", { class: "crumb mono" }, crumbs.map((c, i) => el("span", { class: i === crumbs.length - 1 ? "last" : "" }, (i ? "/" : "") + c))),
    el("span", { class: "dim" }, f.sessions ? f.sessions + (f.sessions === 1 ? " session" : " sessions") : "no session yet"));
  const body = el("div", { class: "src" }, el("div", { class: "src-line" }, sourceLine(s)));
  if (s.kind !== "custom") {
    const opts = [{ value: "", title: "inherit", sub: "use the profile of the nearest folder above" }].concat(profileOptions());
    body.append(el("div", { class: "src-set" }, el("span", { class: "dim" }, "Profile for this folder"),
      dropdown("Profile for this folder", s.kind === "here" ? s.profile : "", opts, (v) => { if (leaveDraft()) setFolderProfile(v || null); }, P.busy)));
  }
  if (s.content) body.append(el("pre", { class: "mono p-pre" }, s.content));
  return el("section", { class: "card" }, head, body);
}

function editorCard(p) {
  if (!P.draft) P.draft = draftOf(p);
  const users = usersOf(p.name);
  const head = el("div", { class: "card-head" }, el("h3", {}, "Switches of"),
    dropdown("Profile to edit", p.name, profileOptions(), (v) => { if (!leaveDraft()) return; P.editing = v; P.draft = null; renderProfiles(); }),
    el("span", { class: "dim" }, "kept in ", el("code", {}, p.repo)));
  const kids = [head];
  if (users.length > 1) kids.push(el("p", { class: "shared" }, "Shared by " + users.length + " folders: a change here applies to all of them."));
  const diff = new Set(changed().map((t) => t.id));
  for (const g of GROUPS) {
    const tools = P.data.tools.filter((t) => t.kind === g.kind);
    if (!tools.length) continue;
    const on = tools.filter((t) => isOn(P.draft, t)).length;
    const list = el("ul", { class: "tl" });
    for (const t of tools) {
      const v = isOn(P.draft, t);
      const sw = el("button", { type: "button", role: "switch", class: "sw" + (v ? " on" : ""), "aria-checked": v ? "true" : "false", "aria-label": t.label, disabled: t.locked },
        el("span", { class: "sw-track" }, el("span", { class: "sw-knob" })), el("span", { class: "sw-text" }, v ? "On" : "Off"));
      sw.addEventListener("click", () => {
        if (t.kind === "pluginDir") P.draft.pluginDirs = flip(P.draft.pluginDirs, t.id);
        else if (t.kind === "mcp") P.draft.denied = flip(P.draft.denied, t.id);
        else if (t.loginOff) P.draft.enabledPlugins = flip(P.draft.enabledPlugins, t.id);  // off in the login: the profile turns it on
        else P.draft.disabledPlugins = flip(P.draft.disabledPlugins, t.id);
        renderProfiles();
      });
      list.append(el("li", { class: "tl-row" + (v ? "" : " off") + (diff.has(t.id) ? " changed" : "") },
        el("span", { class: "tl-label" }, t.label),
        el("code", { class: "tl-id" }, t.id),
        t.locked ? el("span", { class: "badge-lock", title: "Always on" }, sicon("lock"), "always on") : diff.has(t.id) ? el("span", { class: "badge-chg" }, "changed") : t.loginOff ? el("span", { class: "badge-lock", title: "The login has this plugin switched off. It is on only where a profile turns it on." }, "off in the login") : el("span", {}),
        sw));
    }
    kids.push(el("div", { class: "tg" }, el("div", { class: "tg-head" }, sicon(g.icon, "tg-ic"), el("h4", {}, g.title), el("span", { class: "tg-n" }, on + " of " + tools.length + " on")),
      el("p", { class: "tg-note dim" }, g.note), list));
  }
  const n = diff.size;
  const revert = el("button", { type: "button", class: "act", disabled: !n }, "Revert");
  revert.addEventListener("click", () => { P.draft = null; renderProfiles(); });
  const save = el("button", { type: "button", class: "act primary", disabled: !n }, "Save and push");
  save.addEventListener("click", () => saveProfile(save));
  kids.push(el("div", { class: "savebar" + (n ? " dirty" : "") }, el("span", {}, n ? n + (n === 1 ? " unsaved change" : " unsaved changes") + " to " + p.name : "No unsaved changes"), el("span", { class: "grow" }), el("span", { class: "save-hint" }, "Saves the profile's files and pushes them to git."), revert, save));
  return el("section", { class: "card editor" }, kids);
}

function renderProfiles() {
  const main = document.getElementById("p-main");
  const d = P.data;
  if (!d.configured) {
    document.getElementById("p-tree").replaceChildren();
    return main.replaceChildren(el("section", { class: "card" }, el("p", {}, d.notConfigured || "Profiles are not set up on this computer. Write profiles.json in the fleet's folder, for example:"),
      el("pre", { class: "mono p-pre" }, '{"roots": ["~/projects/my-env"], "default_dirs": [], "locked": {}, "hidden": []}'),
      el("p", { class: "dim" }, "roots are the repositories whose claude/profiles/ hold <name>.args and <name>.json.")));
  }
  document.getElementById("n-profiles").textContent = d.folders.length ? String(d.folders.length) : "";
  if (P.folder && !d.folders.some((x) => x.path === P.folder)) P.folder = null;
  if (!P.editing && !P.folder) P.editing = d.profiles.length ? d.profiles[0].name : null;
  renderProfilesTree();
  const kids = [el("div", { class: "p-bar" },
    el("span", { class: "dim" }, "Which tools new sessions get in each folder. Running sessions keep theirs until restarted."),
    d.auditFindings ? el("span", { class: "warn-chip" }, d.auditFindings + (d.auditFindings === 1 ? " cleanup finding" : " cleanup findings") + (d.auditHint ? ": run " + d.auditHint : "")) : null,
    el("span", { class: "grow" }))];  // one refresh for the whole tab: "Read again" on the overview
  if (d.toolsError) kids.push(el("p", { class: "h-msg bad" }, "MCP servers unavailable: " + d.toolsError));
  kids.push(scopeCard());
  const p = profileNamed(P.editing);
  if (p) kids.push(editorCard(p));
  else if (P.editing) kids.push(el("section", { class: "card" }, el("p", { class: "h-msg bad" }, "No " + P.editing + ".args was found in any root, so new sessions here fail to start until it exists.")));
  const focused = document.activeElement && document.activeElement.getAttribute("aria-label");
  main.replaceChildren(...kids);
  if (focused) { const again = [...main.querySelectorAll("[aria-label]")].find((x) => x.getAttribute("aria-label") === focused); if (again) again.focus(); }
}

async function loadProfiles(refresh) {
  const main = document.getElementById("p-main");
  if (!P.data) main.replaceChildren(el("p", { class: "dim" }, "Reading the profiles. The MCP server list can take a few seconds."));
  try {
    P.data = await getJSON("/api/profiles" + (refresh ? "?refresh=1" : ""));
    const shown = document.getElementById("p-msg");
    if (refresh && shown.classList.contains("bad")) pmsg("");  // a fresh tool list answers the old error
    if (!H.home) H.home = P.data.home;
    renderProfiles();
  } catch (e) { pmsg("Cannot load the profiles: " + e.message, true); }
}

function initProfiles() {
  addEventListener("beforeunload", (e) => { if (isDirty()) { e.preventDefault(); e.returnValue = ""; } });
}
initProfiles();
