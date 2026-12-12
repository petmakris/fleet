"use strict";
// Accounts side by side (GET /api/accounts, fleet_accounts.py): one column per Claude account of this computer, one
// row per plugin, MCP server and skill, and the rows whose accounts do not agree marked. Read-only. It reads when its
// view first opens and on Refresh; nothing polls. Loaded after kit.js and skills.js, so el(), $(), getJSON() and
// flash() are there. Every value reaches the page through textContent, never as markup.

(() => {
const AC = { data: null, loading: false, only: true, mode: "tree" };
try { AC.mode = localStorage.getItem("fleet-skills-mode") || "tree"; AC.only = localStorage.getItem("fleet-accounts-only") !== "all"; } catch (e) { /* private mode */ }
const GROUPS = [["plugin", "Plugins", "Installed for the account, and on or off in its settings."],
  ["mcp", "MCP servers", "What claude mcp list reports for the account, with the servers its settings deny."],
  ["skill", "Skills", "How each skill loads for the account."]];
// word -> tone: ok (has it), mid (has it, but limited), warn (listed but not working), off (lacks it)
const TONE = { "on": "ok", "connected": "ok", "every session": "ok", "name only": "mid", "typed only": "mid",
  "needs sign-in": "warn", "failed": "warn", "warning": "warn", "unknown": "warn",
  "off": "off", "denied": "off", "absent": "off", "not installed": "off" };

function setMode(m) {
  AC.mode = m === "accounts" ? "accounts" : "tree";
  try { localStorage.setItem("fleet-skills-mode", AC.mode); } catch (e) { /* private mode */ }
  $("mode-tree").setAttribute("aria-pressed", String(AC.mode === "tree"));
  $("mode-accounts").setAttribute("aria-pressed", String(AC.mode === "accounts"));
  $("sk-main").hidden = AC.mode !== "tree";
  $("ac-card").hidden = AC.mode !== "accounts";
  if (AC.mode === "accounts" && !AC.data && !$("view-skills").hidden) load();
}

function onlyButtons() {
  const box = $("ac-only");
  box.replaceChildren(...[[true, "Only differences"], [false, "Everything"]].map(([v, label]) => {
    const b = el("button", { type: "button", "aria-pressed": String(AC.only === v) }, label);
    b.addEventListener("click", () => {
      AC.only = v;
      try { localStorage.setItem("fleet-accounts-only", v ? "diff" : "all"); } catch (e) { /* private mode */ }
      onlyButtons(); render();
    });
    return b;
  }));
}

const cell = (word) => el("td", { class: "ac-cell" }, el("span", { class: "ac-tag ac-" + (TONE[word] || "mid") }, word));

function render() {
  const d = AC.data, body = $("ac-body");
  if (!d) return;
  $("n-differ").textContent = d.differ + (d.differ === 1 ? " difference" : " differences");
  $("ac-notes").replaceChildren(...(d.notes || []).map((n) => el("p", { class: "dim" }, n)));
  const accts = d.accounts || [];
  const head = el("tr", {}, el("th", { class: "ac-name", scope: "col" }, "Name"),
    ...accts.map((a) => el("th", { scope: "col", title: a.shared.length ? "Same settings as " + a.shared.join(", ") : a.name },
      el("div", { class: "ac-acct" }, a.name), a.shared.length ? el("div", { class: "ac-also dim" }, "settings shared with " + a.shared.join(", ")) : null)));
  const blocks = [];
  for (const [g, label, hint] of GROUPS) {
    const all = (d.rows || []).filter((r) => r.group === g);
    const rows = AC.only ? all.filter((r) => r.differs) : all;
    const n = all.filter((r) => r.differs).length;
    const tbl = el("table", { class: "ac-table", "aria-label": label, style: "min-width:" + (220 + 150 * accts.length) + "px" }, el("thead", {}, head.cloneNode(true)),
      el("tbody", {}, ...rows.map((r) => el("tr", { class: r.differs ? "ac-diff" : "" },
        el("th", { class: "ac-name", scope: "row" }, el("div", { class: "ac-t" }, r.label), r.sub ? el("div", { class: "ac-sub dim" }, r.sub) : null),
        ...accts.map((a) => cell(r.cells[a.name] || "unknown"))))));
    blocks.push(el("section", { class: "ac-group", id: "ac-" + g },
      el("div", { class: "ac-ghead" }, el("h4", {}, label), el("span", { class: "dim" }, n + " of " + all.length + " differ")),
      el("p", { class: "ac-hint dim" }, hint),
      rows.length ? el("div", { class: "ac-scroll" }, tbl) : el("p", { class: "ac-none dim" }, all.length ? "Every account agrees." : "None.")));
  }
  body.replaceChildren(...blocks);
}

async function load() {
  if (AC.loading) return;
  AC.loading = true;
  $("ac-body").replaceChildren(el("p", { class: "ac-none dim" }, "Reading every account (claude plugin list and claude mcp list for each; a few seconds)…"));
  try {
    AC.data = await getJSON("/api/accounts");
    render();
  } catch (e) {
    $("ac-body").replaceChildren(el("p", { class: "ac-none bad" }, "Could not read the accounts: " + e.message));
  } finally {
    AC.loading = false;
  }
}

$("mode-tree").addEventListener("click", () => setMode("tree"));
$("mode-accounts").addEventListener("click", () => setMode("accounts"));
$("ac-refresh").addEventListener("click", load);
onlyButtons();
setMode(AC.mode);
// The Skills tab's opening (app.js calls window.loadSkills) also reads the accounts when this view is the one shown.
const skillsLoad = window.loadSkills;
window.loadSkills = function () {
  if (typeof skillsLoad === "function") skillsLoad.apply(this, arguments);
  if (AC.mode === "accounts" && !AC.data) load();
};
})();
