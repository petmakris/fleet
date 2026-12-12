"use strict";
// This computer's fleet page: a Clusters view, a live Sessions list, and the Profiles and Skills views (profiles.js,
// skills.js, kit.js), served by `fleet ui` (fleet_page.py).
// It reads on open, on focus and after an action, never on a timer, and writes only through POSTs that name a
// session or a cluster member (never a command). Every value reaches the page through textContent.

function el(tag, attrs, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") n.className = v;
    else if (typeof v === "function") n.addEventListener(k.replace(/^on/, ""), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) n.append(c.nodeType ? c : String(c));
  return n;
}
const $ = (id) => document.getElementById(id);

// ---------------------------------------------------------------- state words

// One state class and label from what `claude agents --json` and the cluster list call a state.
const STATES = {
  working: ["work", "working"], busy: ["work", "working"],
  blocked: ["you", "waits on you"], waiting: ["you", "waits on you"], "waits on you": ["you", "waits on you"],
  done: ["done", "done"], failed: ["bad", "failed"], idle: ["idle", "idle"], gone: ["gone", "gone"],
};
function stateOf(s) { return STATES[String(s || "").toLowerCase()] || ["idle", String(s || "unknown")]; }
const clock = (epoch) => new Date(epoch * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });

// ---------------------------------------------------------------- talking to the server

async function call(path, body) {
  const opts = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, Object.assign({ credentials: "same-origin" }, opts));
  let data = {};
  try { data = await r.json(); } catch (e) { /* a non-JSON answer is reported by its status */ }
  if (!r.ok) throw new Error(data.error || ("request failed (" + r.status + ")"));
  return data;
}

function toast(id, text, bad) {
  const n = $(id);
  n.textContent = text || "";
  n.className = text ? "toast on" + (bad ? " bad" : "") : "toast";
}

// ---------------------------------------------------------------- Clusters

const asks = new Map(); // cluster name -> {text, at, sent}: what was asked here and when the server sent it

async function openMember(cluster, short) {
  try {
    const r = await call("/api/open", { cluster, member: short });
    toast("c-msg", r.message || (r.action ? r.action + " " + cluster + "/" + short : "opened " + cluster + "/" + short));
  } catch (e) { toast("c-msg", e.message, true); }
}

function reportCell(m) {
  if (m.owes) return el("span", { class: "owes" }, "owes");
  if (m.reported_at) return el("span", { class: "in" }, "in, " + clock(m.reported_at));
  return el("span", { class: "dim" }, "—");
}

function memberRow(c, m) {
  const [cls, label] = stateOf(m.state);
  const quiet = m.state === "working" && m.quiet_min >= 5 ? " (quiet " + Math.round(m.quiet_min) + " min)" : "";
  return el("div", { class: "m-grid m-row" + (m.role === "manager" ? " mgr" : ""), "data-member": m.short },
    el("span", { class: "m-name" }, m.short),
    el("span", { class: "st " + cls }, label),
    el("span", { class: "m-doing", title: m.doing || "" }, (m.doing || "") + quiet),
    el("span", { class: "m-cell mono dim hide-n", title: m.folder || "" }, m.branch || m.folder || "—"),
    el("span", { class: "m-cell hide-n" }, m.ticket || "—"),
    el("span", { class: "m-cell mono dim hide-n", title: m.account || "" }, m.account || "—"),
    el("span", { class: "m-cell hide-n" }, reportCell(m)),
    el("span", { class: "m-act" }, el("button", { class: "act", type: "button", "data-open": m.short, onclick: () => openMember(c.name, m.short) }, "Open")));
}

function overlapBlock(c) {
  const list = c.overlaps || [];
  const body = list.length ? list.map((o) => el("div", { class: "ov", "data-kind": o.kind },
    el("span", { class: "mark", "aria-hidden": "true" }, "!"),
    el("h5", null, o.what),
    el("div", { class: "sides" }, (o.members || []).map((s) =>
      el("button", { class: "act", type: "button", onclick: () => openMember(c.name, s) }, "Open " + s)))))
    : [el("div", { class: "ov-none" }, "No overlaps.")];
  return [el("div", { class: "card-head" }, el("h3", null, "Overlaps"), el("span", { class: "count" }, list.length)), ...body];
}

// The answer area: the question as asked here, "sent, waiting" until the manager's next answer is newer than it.
function answerBlock(c) {
  const ask = asks.get(c.name);
  const ans = c.answer;
  if (ask && !(ans && ans.at > ask.at)) {
    return el("div", { class: "answer", "data-ask": "waiting" },
      el("div", { class: "q" }, "You asked: " + ask.text),
      el("div", { class: "wait" }, ask.sent === "busy" ? "sent, waiting (the manager is busy and reads it at its next step)" : "sent, waiting"));
  }
  if (ans && ans.text) {
    return el("div", { class: "answer", "data-ask": "answered" },
      ask ? el("div", { class: "q" }, "You asked: " + ask.text) : null,
      el("div", { class: "a" }, ans.text));
  }
  return null;
}

function askForm(c) {
  const input = el("input", { type: "text", placeholder: "Ask the manager about any session", "aria-label": "Ask the manager", maxlength: "2000", autocomplete: "off" });
  const btn = el("button", { class: "act primary", type: "submit" }, "Ask");
  const form = el("form", { class: "ask" }, input, btn);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    btn.disabled = true;
    try {
      const r = await call("/api/clusters/brief", { cluster: c.name, text });
      asks.set(c.name, { text, at: r.at || Date.now() / 1000, sent: r.sent });
      input.value = "";
      toast("c-msg", "");
      paintClusters(lastClusters);
    } catch (e) { toast("c-msg", e.message, true); btn.disabled = false; }
  });
  return form;
}

function clusterBlock(c) {
  const ms = c.members || [];
  const n = (st) => ms.filter((m) => stateOf(m.state)[0] === st).length;
  const sum = el("span", { class: "sum" },
    [["work", "working"], ["you", "waits on you"], ["done", "done"]].map(([k, w]) => el("span", null, el("b", null, n(k)), " " + w)),
    el("span", null, el("b", null, ms.filter((m) => m.owes).length), " owe a report"));
  const members = el("section", { class: "card" },
    el("div", { class: "card-head" }, el("h4", null, c.name), sum),
    el("div", { class: "m-grid m-head" }, el("span", null, "Member"), el("span", null, "State"), el("span", null, "Doing now"),
      el("span", { class: "hide-n" }, "Folder"), el("span", { class: "hide-n" }, "Ticket"), el("span", { class: "hide-n" }, "Account"),
      el("span", { class: "hide-n" }, "Report"), el("span")),
    ms.map((m) => memberRow(c, m)));
  const side = el("section", { class: "card" }, overlapBlock(c), answerBlock(c), askForm(c));
  return el("div", { class: "two", "data-cluster": c.name }, members, side);
}

let lastClusters = [];
function paintClusters(list) {
  lastClusters = list;
  const box = $("clusters");
  const focused = document.activeElement && document.activeElement.closest && document.activeElement.closest(".ask");
  const typing = focused ? [...box.querySelectorAll(".ask input")].map((i) => i.value) : [];
  box.replaceChildren(...(list.length ? list.map(clusterBlock) : [el("div", { class: "card empty" }, "No clusters yet. Start one with `fleet cluster start`.")]));
  box.querySelectorAll(".ask input").forEach((i, k) => { if (typing[k]) i.value = typing[k]; });
}

// ---------------------------------------------------------------- Sessions

let allRows = [];
let stateFilter = "all";
const stopping = new Set(); // ids whose Stop button waits for its confirming second press

async function openSession(id) {
  try {
    const r = await call("/api/open", { id });
    toast("s-msg", r.message || ("opened " + id));
  } catch (e) { toast("s-msg", e.message, true); }
}

async function stopSession(id) {
  if (!stopping.has(id)) { stopping.add(id); paintSessions(); return; }
  stopping.delete(id);
  try {
    await call("/api/stop", { id });
    toast("s-msg", "stopped " + id);
    await load();
  } catch (e) { toast("s-msg", e.message, true); paintSessions(); }
}

function sessionRow(r) {
  const [cls, label] = stateOf(r.state);
  const confirming = stopping.has(r.id);
  return el("div", { class: "s-grid s-row", "data-id": r.id },
    el("span", { class: "s-dot " + cls, title: label }),
    el("span", { class: "s-c s-name", title: r.name || r.id }, r.name || r.id),
    el("span", { class: "s-c" }, label),
    el("span", { class: "s-c dim hide-n" }, r.where || "—"),
    el("span", { class: "s-c mono dim hide-n", title: r.cwd || "" }, r.cwd || "—"),
    el("span", { class: "s-c hide-n" }, r.cluster ? el("span", { class: "chip" }, r.cluster + (r.member ? "/" + r.member : "")) : ""),
    el("span", { class: "s-acts" },
      el("button", { class: "act", type: "button", "data-open": r.id, onclick: () => openSession(r.id) }, "Open"),
      r.kind === "bg" || r.kind === "background" ? el("button", { class: "act danger" + (confirming ? " confirming" : ""), type: "button", "data-stop": r.id, onclick: () => stopSession(r.id) }, confirming ? "Confirm" : "Stop") : null));
}

function paintSessions() {
  const present = [...new Set(allRows.map((r) => stateOf(r.state)[1]))];
  if (stateFilter !== "all" && !present.includes(stateFilter)) stateFilter = "all";
  const choices = ["all", ...present];
  $("s-filter").replaceChildren(...choices.map((s) => el("button", { type: "button", "aria-pressed": String(s === stateFilter),
    onclick: () => { stateFilter = s; paintSessions(); } }, s === "all" ? "All" : s)));
  const rows = allRows.filter((r) => stateFilter === "all" || stateOf(r.state)[1] === stateFilter);
  $("n-sessions").textContent = String(rows.length);
  $("s-rows").replaceChildren(
    el("div", { class: "s-grid s-head" }, el("span"), el("span", null, "Name"), el("span", null, "State"), el("span", { class: "hide-n" }, "Where"),
      el("span", { class: "hide-n" }, "Folder"), el("span", { class: "hide-n" }, "Cluster"), el("span")),
    ...(rows.length ? rows.map(sessionRow) : [el("div", { class: "empty" }, "No live sessions.")]));
}

// ---------------------------------------------------------------- loading

function notice(text) {
  const n = $("notices");
  if (!text) return n.replaceChildren();
  n.replaceChildren(el("div", { class: "notice" }, el("span", null, text), el("button", { class: "act", type: "button", onclick: () => load() }, "Retry")));
}

let loading = false, again = false;
async function load() {
  if (loading) { again = true; return; } // a load asked while one runs happens when that one ends
  loading = true;
  try {
    const [s, c] = await Promise.all([call("/api/sessions"), call("/api/clusters")]);
    allRows = s.rows || [];
    paintSessions();
    paintClusters(c.clusters || []);
    notice("");
    const stamp = $("stamp");
    stamp.className = "live";
    stamp.textContent = "updated " + clock(Date.now() / 1000);
  } catch (e) {
    const stamp = $("stamp");
    stamp.className = "down";
    stamp.textContent = "cannot read";
    notice("Cannot read this computer's sessions: " + e.message);
  } finally {
    loading = false;
    if (again) { again = false; load(); }
  }
}

const VIEWS = ["clusters", "sessions", "profiles", "skills"];
// Profiles and Skills (start.js, profiles.js, skills.js) read when their tab first opens and on their own Refresh.
function showView(name) {
  if (!VIEWS.includes(name)) name = "clusters";
  for (const v of VIEWS) {
    $("view-" + v).hidden = v !== name;
    $("tab-" + v).setAttribute("aria-selected", String(v === name));
  }
  if (name === "profiles" && typeof loadStart === "function" && !ST.data) loadStart();
  if (name === "skills" && typeof window.loadSkills === "function") window.loadSkills();
  if (location.hash.slice(1) !== name) history.replaceState(null, "", "#" + name);
}
for (const v of VIEWS) $("tab-" + v).addEventListener("click", () => showView(v));
addEventListener("DOMContentLoaded", () => { if (location.hash.length > 1) showView(location.hash.slice(1)); });
window.addEventListener("focus", load);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") load(); });
load();
