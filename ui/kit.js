"use strict";
// Shared parts of the Profiles and Skills views (restored on 12 December 2026 from the fleet page of 7 December):
// icons, a notice line, JSON reads and writes, the folder tree, profile chips, the custom select and the switch.
// Loaded after app.js (which defines el() and $()), before profiles.js and skills.js. Every value reaches the page
// through textContent, never as markup.

// Icons: Lucide 0.460.0 (ISC license), 24 px grid, stroke 2, path data copied unchanged from lucide-static. Built with createElementNS, no markup strings.
const ICONS = {
  "message-square": [["path", { d: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" }]],
  "message-circle-question": [["path", { d: "M7.9 20A9 9 0 1 0 4 16.1L2 22Z" }], ["path", { d: "M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" }], ["path", { d: "M12 17h.01" }]],
  "circle-stop": [["circle", { cx: "12", cy: "12", r: "10" }], ["rect", { x: "9", y: "9", width: "6", height: "6", rx: "1" }]],
  "rotate-ccw": [["path", { d: "M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" }], ["path", { d: "M3 3v5h5" }]],
  "terminal": [["polyline", { points: "4 17 10 11 4 5" }], ["line", { x1: "12", x2: "20", y1: "19", y2: "19" }]],
  "pencil": [["path", { d: "M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z" }], ["path", { d: "m15 5 4 4" }]],
  "copy": [["rect", { width: "14", height: "14", x: "8", y: "8", rx: "2", ry: "2" }], ["path", { d: "M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" }]],
  "trash-2": [["path", { d: "M3 6h18" }], ["path", { d: "M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6" }], ["path", { d: "M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2" }], ["line", { x1: "10", x2: "10", y1: "11", y2: "17" }], ["line", { x1: "14", x2: "14", y1: "11", y2: "17" }]],
  "reply": [["polyline", { points: "9 17 4 12 9 7" }], ["path", { d: "M20 18v-2a4 4 0 0 0-4-4H4" }]],
  "x": [["path", { d: "M18 6 6 18" }], ["path", { d: "m6 6 12 12" }]],
  "circle-dot": [["circle", { cx: "12", cy: "12", r: "10" }], ["circle", { cx: "12", cy: "12", r: "1" }]],
  "check": [["path", { d: "M20 6 9 17l-5-5" }]],
};
const SVG_NS = "http:" + "//www.w3.org/2000/svg";  // an XML namespace name, not a fetched address
function icon(name) {
  const svg = document.createElementNS(SVG_NS, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", width: "18", height: "18", fill: "none", stroke: "currentColor", "stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", focusable: "false" })) svg.setAttribute(k, v);
  for (const [tag, attrs] of ICONS[name]) {
    const p = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) p.setAttribute(k, v);
    svg.append(p);
  }
  return svg;
}
// A square icon button; the name is both the accessible name and the tooltip. cls: "danger-hover", "primary".
Object.assign(ICONS, {
  "users": [["path", { d: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" }], ["circle", { cx: "9", cy: "7", r: "4" }], ["path", { d: "M22 21v-2a4 4 0 0 0-3-3.87" }], ["path", { d: "M16 3.13a4 4 0 0 1 0 7.75" }]],
  "inbox": [["polyline", { points: "22 12 16 12 14 15 10 15 8 12 2 12" }], ["path", { d: "M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" }]],
  "history": [["path", { d: "M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" }], ["path", { d: "M3 3v5h5" }], ["path", { d: "M12 7v5l4 2" }]],
  "settings-2": [["path", { d: "M20 7h-9" }], ["path", { d: "M14 17H5" }], ["circle", { cx: "17", cy: "17", r: "3" }], ["circle", { cx: "7", cy: "7", r: "3" }]],
  "list-todo": [["rect", { x: "3", y: "5", width: "6", height: "6", rx: "1" }], ["path", { d: "m3 17 2 2 4-4" }], ["path", { d: "M13 6h8" }], ["path", { d: "M13 12h8" }], ["path", { d: "M13 18h8" }]],
  "messages-square": [["path", { d: "M14 9a2 2 0 0 1-2 2H6l-4 4V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2z" }], ["path", { d: "M18 9h2a2 2 0 0 1 2 2v11l-4-4h-6a2 2 0 0 1-2-2v-1" }]],
  "search": [["circle", { cx: "11", cy: "11", r: "8" }], ["path", { d: "m21 21-4.3-4.3" }]],
  "plus": [["path", { d: "M5 12h14" }], ["path", { d: "M12 5v14" }]],
  "send": [["path", { d: "M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 0-.024.937l7.93 3.18a2 2 0 0 1 1.112 1.11z" }], ["path", { d: "m21.854 2.147-10.94 10.939" }]],
  "log-out": [["path", { d: "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" }], ["polyline", { points: "16 17 21 12 16 7" }], ["line", { x1: "21", x2: "9", y1: "12", y2: "12" }]],
  "chevron-down": [["path", { d: "m6 9 6 6 6-6" }]],
  "moon": [["path", { d: "M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" }]],
});
// The Tools tab's icons (Lucide 1.47.0, ISC; the rest of its icons are in tools.js).
Object.assign(ICONS, {
  "book-open": [["path", { d: "M12 7v14" }], ["path", { d: "M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z" }]],
  "wrench": [["path", { d: "M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.106-3.105c.32-.322.863-.22.983.218a6 6 0 0 1-8.259 7.057l-7.91 7.91a1 1 0 0 1-2.999-3l7.91-7.91a6 6 0 0 1 7.057-8.259c.438.12.54.662.219.984z" }]],
  "triangle-alert": [["path", { d: "m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3" }], ["path", { d: "M12 9v4" }], ["path", { d: "M12 17h.01" }]],
});
const sicon = (name, cls) => { const s = icon(name); s.setAttribute("class", "ic" + (cls ? " " + cls : "")); return s; };
const when = (t) => (t ? new Date(t * 1000).toLocaleString() : "");
const empty = (ic, text) => el("div", { class: "empty-box" }, sicon(ic, "empty-ic"), el("p", {}, text));

function copy(text, btn) {
  const name = btn.dataset.icon, label = btn.getAttribute("aria-label");
  const flash = (ic, tip) => { btn.replaceChildren(icon(ic)); btn.title = tip; setTimeout(() => { btn.replaceChildren(icon(name)); btn.title = label; }, 1500); };
  const done = () => flash("check", "Copied");
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text).then(done, () => fallback());
  fallback();
  function fallback() {
    const ta = el("textarea", { readonly: true, style: "position:fixed;opacity:0" });
    ta.value = text; document.body.append(ta); ta.select();
    try { document.execCommand("copy"); done(); } catch (e) { flash("x", "Copy failed"); }
    ta.remove();
  }
}

// A notice above a view. A success fades after 6 s; an error stays until the next notice or a successful reload.
const FLASH = {};
function flash(id, text, bad) {
  const m = document.getElementById(id);
  clearTimeout(FLASH[id]);
  m.className = "h-msg toast" + (bad ? " bad" : "") + (text ? " on" : "");
  m.textContent = text || "";
  if (text && !bad) FLASH[id] = setTimeout(() => { if (m.textContent === text) flash(id, ""); }, 6000);
}

const H = { home: "" };  // the serving machine's home folder, shown as ~

async function post(path, body) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  let data = {};
  try { data = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error(data.error || path + " " + r.status);
  return data;
}

const tilde = (p) => (H.home && (p === H.home || p.startsWith(H.home.replace(/\/+$/, "") + "/")) ? "~" + p.slice(H.home.replace(/\/+$/, "").length) : p);

// A tree of folders: one node per path segment, a chain of single-child folders with no sessions of its own is
// shown as one node ("work/shop/api"), and a count is every session at or below the node.
const folderParts = (r) => (r.folder ? tilde(r.folder) : "(no folder)").split("/").filter(Boolean);
const folderKey = (r) => "/" + folderParts(r).join("/");

function folderTree(rows) {
  const root = { seg: "", path: "", kids: new Map(), own: 0, count: 0 };
  for (const r of rows) {
    let n = root;
    n.count++;
    let path = "";
    for (const seg of folderParts(r)) {
      path += "/" + seg;
      if (!n.kids.has(seg)) n.kids.set(seg, { seg, path, kids: new Map(), own: 0, count: 0 });
      n = n.kids.get(seg); n.count++;
    }
    n.own++;
  }
  const merge = (n) => {
    n.kids = new Map([...n.kids.values()].map((k) => { const m = merge(k); return [m.seg, m]; }));
    while (n.kids.size === 1 && n.own === 0 && n.seg) {
      const [k] = n.kids.values();
      n = { seg: n.seg + "/" + k.seg, path: k.path, kids: k.kids, own: k.own, count: k.count };
    }
    return n;
  };
  const top = merge(root);
  // the shared leading folders (the home folder, say) are not worth a node of their own
  let n = top;
  while (n.kids.size === 1 && n.own === 0) { const [k] = n.kids.values(); n = { seg: (n.seg ? n.seg + "/" : "") + k.seg, path: k.path, kids: k.kids, own: k.own, count: k.count }; }
  return { top, base: n };
}

// Text with a break opportunity after each slash, so a path wraps between segments and never inside one.
function slashBreaks(text) {
  const out = [];
  text.split("/").forEach((part, i, all) => { out.push(part + (i < all.length - 1 ? "/" : "")); if (i < all.length - 1) out.push(document.createElement("wbr")); });
  return out;
}

// Lucide 0.460.0 (ISC) path data, as the icons above.
Object.assign(ICONS, {
  "folder": [["path", { d: "M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z" }]],
  "chevron-down": [["path", { d: "m6 9 6 6 6-6" }]],
  "chevron-right": [["path", { d: "m9 18 6-6-6-6" }]],
  "lock": [["rect", { width: "18", height: "11", x: "3", y: "11", rx: "2", ry: "2" }], ["path", { d: "M7 11V7a5 5 0 0 1 10 0v4" }]],
  "server": [["rect", { width: "20", height: "8", x: "2", y: "2", rx: "2", ry: "2" }], ["rect", { width: "20", height: "8", x: "2", y: "14", rx: "2", ry: "2" }], ["line", { x1: "6", x2: "6.01", y1: "6", y2: "6" }], ["line", { x1: "6", x2: "6.01", y1: "18", y2: "18" }]],
  "package": [["path", { d: "M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z" }], ["path", { d: "M12 22V12" }], ["path", { d: "m3.3 7 7.703 4.734a2 2 0 0 0 1.994 0L20.7 7" }], ["path", { d: "m7.5 4.27 9 5.15" }]],
  "layers": [["path", { d: "m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z" }], ["path", { d: "m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65" }], ["path", { d: "m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65" }]],
  "refresh-cw": [["path", { d: "M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8" }], ["path", { d: "M21 3v5h-5" }], ["path", { d: "M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16" }], ["path", { d: "M8 16H3v5" }]],
});

// A profile's colour: a hue from its name, so "work" is the same colour everywhere and forever.
function hue(name) { let h = 0; for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0; return (h % 24) * 15; }
const chip = (name, cls) => el("span", { class: "chip" + (cls ? " " + cls : ""), style: "--h:" + hue(name) }, name);

// A select that is not the browser's: a button showing the choice, and a list that opens under it.
// options: [{ value, title, sub, chip, n }]; n is a count shown at the option's right. `lead` is a picture or icon
// at the start of the button. Arrow keys move, Enter or Space picks, Escape closes. The list is fixed to the window,
// under the button or above it when there is no room, and scrolls when long. `more`: { cls, tip, changed, stop } adds
// classes, a tooltip for the button, the staged mark, and keeps clicks and keys from reaching a row that holds it.
function dropdown(label, value, options, onPick, disabled, lead, more) {
  more = more || {};
  const box = el("div", { class: "dd" + (more.cls ? " " + more.cls : "") + (more.changed ? " changed" : "") });
  if (more.stop) for (const t of ["click", "keydown", "dblclick"]) box.addEventListener(t, (e) => e.stopPropagation());
  const cur = options.find((o) => o.value === value) || options[0];
  const face = (o) => [o.chip ? chip(o.chip) : el("span", { class: "dd-title" }, o.title), o.sub ? el("span", { class: "dd-sub" }, o.sub) : null];
  const btn = el("button", { type: "button", class: "dd-btn", "aria-haspopup": "listbox", "aria-expanded": "false", "aria-label": label + ": " + cur.title, title: more.tip || label, disabled }, lead || null, ...face(cur), sicon("chevron-down", "dd-chev"));
  const menu = el("ul", { class: "dd-menu", role: "listbox", "aria-label": label, hidden: true });
  const items = options.map((o) => {
    const li = el("li", { role: "option", tabindex: "-1", "aria-selected": o.value === value ? "true" : "false", "aria-disabled": o.disabled ? "true" : null, title: o.tip || null,
      class: (o.value === value ? "sel" : "") + (o.disabled ? " off" : "") },
      el("span", { class: "dd-check" }, o.value === value ? sicon("check") : null), el("span", { class: "dd-col" }, ...face(o)),
      o.n !== undefined ? el("span", { class: "fx-n dd-n" }, String(o.n)) : null);
    li.addEventListener("click", () => { if (o.disabled) return; close(); if (o.value !== value) onPick(o.value); });
    menu.append(li);
    return li;
  });
  const outside = (e) => { if (!box.contains(e.target)) close(); };
  const scrolled = (e) => {  // the list follows its button while the page moves under it, and goes when the button leaves the window
    if (menu.contains(e.target)) return;
    const r = btn.getBoundingClientRect();
    if (r.bottom < 0 || r.top > innerHeight) close(); else place();
  };
  function place() {
    const r = btn.getBoundingClientRect(), gap = 4, edge = 8;
    menu.style.maxHeight = ""; menu.style.minWidth = r.width + "px";
    const need = menu.offsetHeight, below = innerHeight - r.bottom - edge - gap, above = r.top - edge - gap;
    const down = need <= below || below >= above, room = Math.max(96, down ? below : above);
    menu.style.maxHeight = room + "px";
    const h = Math.min(need, room);
    menu.style.top = Math.max(edge, down ? r.bottom + gap : r.top - gap - h) + "px";
    menu.style.left = Math.max(edge, Math.min(r.left, innerWidth - menu.offsetWidth - edge)) + "px";
  }
  function open() {
    menu.hidden = false; btn.setAttribute("aria-expanded", "true"); box.classList.add("open");
    place();
    (items.find((li) => li.classList.contains("sel")) || items[0]).focus({ preventScroll: true });
    (items.find((li) => li.classList.contains("sel")) || items[0]).scrollIntoView({ block: "nearest" });
    document.addEventListener("mousedown", outside);
    document.addEventListener("scroll", scrolled, true);
    addEventListener("resize", close);
  }
  function close(focus) {
    menu.hidden = true; btn.setAttribute("aria-expanded", "false"); box.classList.remove("open");
    document.removeEventListener("mousedown", outside);
    document.removeEventListener("scroll", scrolled, true);
    removeEventListener("resize", close);
    if (focus) btn.focus();
  }
  btn.addEventListener("click", () => (menu.hidden ? open() : close()));
  btn.addEventListener("keydown", (e) => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); open(); } });
  menu.addEventListener("keydown", (e) => {
    const i = items.indexOf(document.activeElement);
    if (e.key === "ArrowDown") { e.preventDefault(); items[Math.min(items.length - 1, i + 1)].focus(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); items[Math.max(0, i - 1)].focus(); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); if (i >= 0) items[i].click(); }
    else if (e.key === "Escape") { e.preventDefault(); close(true); }
    else if (e.key === "Tab") close();
  });
  box.append(btn, menu);
  return box;
}

// A switch for a choice of two, on or off: a pill track and a round knob. A real control (role="switch", aria-checked): a click, Space or
// Enter flips it, a locked one shows its state and cannot move. `more`: { cls, tip, changed, stop }.
function toggleSwitch(label, on, onChange, disabled, more) {
  more = more || {};
  const btn = el("button", { type: "button", class: "tgl" + (more.cls ? " " + more.cls : "") + (more.changed ? " changed" : ""), role: "switch", "aria-checked": String(!!on),
    "aria-label": label, title: more.tip || label, disabled: !!disabled }, el("span", { class: "tgl-track" }, el("span", { class: "tgl-knob" })));
  btn.addEventListener("click", (e) => {
    if (more.stop) e.stopPropagation();
    if (btn.disabled) return;
    const home = btn.closest("#sk-tree, #sk-pane, #sk-card"), had = document.activeElement === btn;
    onChange(btn.getAttribute("aria-checked") !== "true");
    if (had && !btn.isConnected && home) {  // the list was drawn again: keep the keyboard on the same switch
      const again = [...home.querySelectorAll(".tgl")].find((x) => x.getAttribute("aria-label") === label);
      if (again) again.focus({ preventScroll: true });
    }
  });
  if (more.stop) for (const t of ["keydown", "dblclick"]) btn.addEventListener(t, (e) => e.stopPropagation());
  return btn;
}

function renderNotices(lists) {
  const seen = new Map();
  // A machine that does not answer already shows as a red dot on its filter button, with the reason in its
  // tooltip, so its "machine X: unreachable" notice is not repeated as a banner.
  const unreachable = (n) => n.machine && /^machine \S+: unreachable\b/.test(n.text || "");
  for (const l of lists) for (const n of (l && l.notices) || []) if (!unreachable(n)) seen.set(n.text, n);
  document.getElementById("notices").replaceChildren(...[...seen.values()].map((n) => el("div", { class: "notice" }, n.text)));
}

async function getJSON(path) {
  const r = await fetch(path, { cache: "no-store" });
  if (!r.ok) {
    let why = "";
    try { why = (await r.json()).error || ""; } catch (e) {}
    throw new Error(why || path + " " + r.status);
  }
  return r.json();
}
