/* ============================================================================
   CK-NEXUS v2 — client
   ========================================================================== */
"use strict";

/* ------------------------------------------------------------------ icons */
const ICONS = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  workflow: '<circle cx="6" cy="6" r="2.4"/><circle cx="18" cy="6" r="2.4"/><circle cx="18" cy="18" r="2.4"/><path d="M8.4 6h7.2M18 8.4v7.2"/>',
  play: '<path d="M7 4.5l12 7.5-12 7.5z"/>',
  check: '<path d="M20 6L9 17l-5-5"/>',
  shield: '<path d="M12 3l7 3v5.5c0 4.4-3 8.1-7 9.5-4-1.4-7-5.1-7-9.5V6z"/><path d="M9.2 12l2 2 3.6-4"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 1.5v3M15 1.5v3M9 19.5v3M15 19.5v3M1.5 9h3M1.5 15h3M19.5 9h3M19.5 15h3"/>',
  plug: '<path d="M9 2v5M15 2v5M6 7h12v4a6 6 0 0 1-12 0zM12 17v5"/>',
  scroll: '<path d="M6 3h11a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H6"/><path d="M6 3a2 2 0 0 0-2 2v2h2M6 21a2 2 0 0 1-2-2v-2h2"/><path d="M9 8h6M9 12h6M9 16h4"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1A1.7 1.7 0 0 0 8.9 19a1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1A1.7 1.7 0 0 0 5 8.9a1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  spark: '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M18.5 16l.9 2.1 2.1.9-2.1.9-.9 2.1-.9-2.1-2.1-.9 2.1-.9z"/>',
  bolt: '<path d="M13 2L4.5 13.5H11l-1 8.5L19.5 10H13z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
  alert: '<path d="M12 3l9.5 16.5H2.5z"/><path d="M12 9v4.5M12 17h.01"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4.3-4.3"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  chevron: '<path d="M9 6l6 6-6 6"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 5v6h-6"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>',
  filter: '<path d="M3 5h18l-7 8.5V21l-4-2v-5.5z"/>',
  pause: '<path d="M8 4v16M16 4v16"/>',
  dots: '<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',
  download: '<path d="M12 3v12M7 10l5 5 5-5M4 21h16"/>',
  logout: '<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 8l-4 4 4 4M6 12h11"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-6.5 8-6.5s8 2.5 8 6.5"/>',
  lock: '<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
  eye: '<path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="2.6"/>',
  tool: '<path d="M14.5 6.5a4 4 0 0 0 5 5L21 10l-7-7-1.5 1.5a4 4 0 0 0 2 2z"/><path d="M13 11L3.5 20.5"/>',
  branch: '<circle cx="6" cy="6" r="2.2"/><circle cx="6" cy="18" r="2.2"/><circle cx="18" cy="12" r="2.2"/><path d="M6 8.2v7.6M8.2 6h4.3a3 3 0 0 1 3 3v.8M8.2 18h3.3a4 4 0 0 0 4-4v-.8"/>',
  send: '<path d="M21 3L10.5 13.5M21 3l-6.8 18-3.7-7.5L3 9.8z"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
};
const icon = (n, s = 16, cls = "") =>
  `<svg class="${cls}" viewBox="0 0 24 24" width="${s}" height="${s}" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ICONS[n] || ICONS.grid}</svg>`;
const LOGO = `<svg class="logo" viewBox="0 0 40 40" fill="none"><defs><linearGradient id="lg" x1="0" y1="0" x2="40" y2="40"><stop stop-color="#5EEAD4"/><stop offset="1" stop-color="#22D3EE"/></linearGradient></defs><path d="M20 2.6l14.2 8.2v16.4L20 35.4 5.8 27.2V10.8L20 2.6z" stroke="url(#lg)" stroke-width="1.6"/><path d="M20 11.4l7 4v8l-7 4-7-4v-8l7-4z" fill="url(#lg)" fill-opacity=".18" stroke="url(#lg)" stroke-width="1.2"/><path d="M15.5 17.2l4.5 2.6 4.5-2.6M20 19.8v5" stroke="url(#lg)" stroke-width="1.2"/></svg>`;

/* ---------------------------------------------------------------- helpers */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const uid = (p = "id") => p + "_" + Math.random().toString(36).slice(2, 9);
const fmtInt = (n) => Number(n || 0).toLocaleString("en-US");
const fmtTok = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? (n / 1e3).toFixed(1) + "k" : String(n || 0));
const fmtMoney = (n) => "$" + Number(n || 0).toFixed(n < 1 ? 4 : 2);
const fmtDate = (ts) => { if (!ts) return "—"; const d = new Date(ts); return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short" }) + " " + d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }); };
const timeAgo = (ts) => {
  if (!ts) return "—";
  const s = Math.round((Date.now() - Date.parse(ts)) / 1000);
  if (s < 5) return "just now";
  if (s < 60) return s + "s ago";
  if (s < 3600) return Math.floor(s / 60) + "m ago";
  if (s < 86400) return Math.floor(s / 3600) + "h ago";
  return Math.floor(s / 86400) + "d ago";
};
const dur = (ms) => (ms == null ? "—" : ms < 1000 ? ms + "ms" : (ms / 1000).toFixed(1) + "s");
const initials = (s) => String(s || "?").split(/[\s@._-]+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");

const STATUS_CHIP = {
  succeeded: ["ok", "Succeeded"], done: ["ok", "Done"], approved: ["ok", "Approved"],
  running: ["run", "Running"], queued: ["idle", "Queued"], waiting_approval: ["wait", "Waiting"], waiting: ["wait", "Waiting"],
  pending: ["wait", "Pending"], halted: ["err", "Halted"], failed: ["err", "Failed"], rejected: ["err", "Rejected"],
  blocked: ["err", "Blocked"], paused: ["idle", "Paused"], idle: ["idle", "Idle"], working: ["run", "Working"],
  needs_input: ["wait", "Needs input"], error: ["err", "Error"], true: ["ok", "True"], false: ["idle", "False"],
};
const chip = (st, label) => { const [c, l] = STATUS_CHIP[st] || ["idle", st || "—"]; return `<span class="chip ${c}"><i class="d"></i>${esc(label || l)}</span>`; };

const NODE_META = {
  trigger: { name: "Trigger", icon: "bolt", desc: "Manual · webhook · schedule" },
  agent: { name: "AI Agent", icon: "spark", desc: "Reasoning step" },
  tool: { name: "Tool Call", icon: "tool", desc: "Real HTTP request" },
  approval: { name: "Approval Gate", icon: "shield", desc: "Human in the loop" },
  condition: { name: "Condition", icon: "branch", desc: "Branch on data" },
  delay: { name: "Delay", icon: "clock", desc: "Real wait" },
  notify: { name: "Notify", icon: "send", desc: "In-app or webhook" },
  publish: { name: "Publish", icon: "send", desc: "Deliver output" },
  transform: { name: "Transform", icon: "spark", desc: "Set variables" },
};

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "content-type": "application/json" },
    credentials: "same-origin",
    ...opts,
    body: opts.body && typeof opts.body !== "string" ? JSON.stringify(opts.body) : opts.body,
  });
  const ct = res.headers.get("content-type") || "";
  if (!res.ok) {
    const err = ct.includes("json") ? await res.json().catch(() => ({})) : {};
    throw new Error(err.error || `${res.status} ${res.statusText}`);
  }
  return ct.includes("json") ? res.json() : res.text();
}

function toast(msg, kind = "ok") {
  const host = $("#toasts");
  const el = document.createElement("div");
  el.className = "toast " + kind;
  el.innerHTML = `<span class="i">${kind === "err" ? "!" : kind === "warn" ? "!" : "✓"}</span><div>${esc(msg)}</div><button class="x">×</button>`;
  el.querySelector(".x").onclick = () => el.remove();
  host.appendChild(el);
  while (host.children.length > 3) host.removeChild(host.firstChild);
  setTimeout(() => el.remove(), 4800);
}

function modal({ title, sub, body, foot }) {
  const ov = document.createElement("div");
  ov.className = "overlay center";
  ov.innerHTML = `<div class="modal"><div class="modal-head"><h3>${esc(title)}</h3>${sub ? `<p>${esc(sub)}</p>` : ""}</div>
    <div class="modal-body">${body}</div><div class="modal-foot">${foot}</div></div>`;
  ov.addEventListener("click", (e) => { if (e.target === ov) ov.remove(); });
  $("#overlays").appendChild(ov);
  return ov;
}

/* ------------------------------------------------------------------ state */
const S = {
  user: null,
  route: "dashboard",
  data: {},
  ov: null,
  workflows: [],
  wf: null,
  graph: null,
  sel: null,
  zoom: 0.9,
  pan: { x: 40, y: 20 },
  run: null,
  live: false,
  feed: [],
  kill: false,
  halted: false,
  loading: false,
  sideTab: "library",
  apSel: null,
  runSel: null,
  dashRange: 14,
};

/* ------------------------------------------------------------------ login */
function renderLogin() {
  const box = $("#login");
  box.innerHTML = `
  <div class="login">
    <div class="login-art">
      <div class="mesh"></div><div class="orb"></div>
      ${loginMesh()}
      <div class="brand">${LOGO}<div><b>CK-NEXUS</b><span>AUTONOMOUS OPERATIONS</span></div></div>
      <div class="login-copy">
        <span class="eyebrow"><i style="width:5px;height:5px;border-radius:50%;background:currentColor"></i>Control plane v2</span>
        <h1>One loop from<br/><em>trigger to audit.</em></h1>
        <p>Design the workflow, execute it on a real engine, stop at human gates, deliver the result and prove every step with a hash-chained trail.</p>
        <div class="loop-strip">
          <i>Trigger</i><b>→</b><i>Agent</i><b>→</b><i>Tool call</i><b>→</b><i>Approval</i><b>→</b><i>Publish</i><b>→</b><i>Audit</i>
        </div>
      </div>
      <footer><span class="dot"></span> Engine online · executions run server-side
        <span style="margin-left:auto">v2.0.0</span></footer>
    </div>
    <div class="login-side">
      <form class="login-card" id="loginForm" autocomplete="on">
        <h2>Sign in</h2>
        <p class="sub">Continue to the CK-NEXUS control plane.</p>
        <div id="loginErr"></div>
        <div class="field"><label for="email">Work email</label>
          <input id="email" name="email" type="email" value="demo@cknexus.ai" autocomplete="username" required></div>
        <div class="field"><label for="password">Password</label>
          <div class="input-wrap"><input id="password" name="password" type="password" value="demo1234" autocomplete="current-password" required>
            <button type="button" class="eye" id="eye" aria-label="Show password">${icon("eye", 15)}</button></div>
        </div>
        <div class="row-between" style="margin:4px 0 16px">
          <label class="check"><input type="checkbox" id="remember" checked> Remember this device</label>
          <span class="dim" style="font-size:12px">Demo mode</span>
        </div>
        <button class="btn btn-primary btn-lg" style="width:100%" id="loginBtn" type="submit">Enter control plane ${icon("arrow", 15)}</button>
        <div class="divider">or</div>
        <div class="grid g2" style="gap:8px">
          <button type="button" class="btn btn-ghost" data-sso="google">Google Workspace</button>
          <button type="button" class="btn btn-ghost" data-sso="entra">Microsoft Entra</button>
        </div>
        <div class="login-foot">Demo credentials are pre-filled · any email + 4-char password works in demo mode</div>
        <div class="login-meta">Session cookie is HttpOnly · actions are written to the audit chain</div>
      </form>
    </div>
  </div>`;

  const form = $("#loginForm");
  $("#eye").onclick = () => {
    const p = $("#password");
    p.type = p.type === "password" ? "text" : "password";
    $("#eye").innerHTML = icon(p.type === "password" ? "eye" : "lock", 15);
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    const btn = $("#loginBtn");
    btn.disabled = true; btn.innerHTML = `${icon("refresh", 15, "spin")} Connecting…`;
    try {
      const out = await api("/api/auth/login", {
        method: "POST",
        body: { email: $("#email").value.trim(), password: $("#password").value, remember: $("#remember").checked },
      });
      S.user = out.user;
      await boot();
    } catch (err) {
      $("#loginErr").innerHTML = `<div class="alert">${icon("alert", 14)}<div>${esc(err.message)}</div></div>`;
      btn.disabled = false; btn.innerHTML = `Enter control plane ${icon("arrow", 15)}`;
    }
  };
  $$("[data-sso]").forEach((b) => (b.onclick = () => {
    $("#email").value = b.dataset.sso === "google" ? "demo@cknexus.ai" : "demo@cknexus.ai";
    $("#password").value = "demo1234";
    form.requestSubmit();
  }));
}

function loginMesh() {
  const nodes = [[110, 300], [250, 220], [260, 400], [400, 300], [520, 190], [540, 410]];
  const edges = [[0, 1], [0, 2], [1, 3], [2, 3], [3, 4], [3, 5]];
  return `<svg class="grid-nodes" viewBox="0 0 640 620" fill="none">
    ${edges.map(([a, b]) => `<path d="M${nodes[a][0]} ${nodes[a][1]} C ${(nodes[a][0] + nodes[b][0]) / 2} ${nodes[a][1]}, ${(nodes[a][0] + nodes[b][0]) / 2} ${nodes[b][1]}, ${nodes[b][0]} ${nodes[b][1]}" stroke="rgba(94,234,212,.20)" stroke-width="1"/>`).join("")}
    ${nodes.map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="${i === 3 ? 5 : 3.4}" fill="${i === 3 ? "#5EEAD4" : "rgba(94,234,212,.5)"}"/>`).join("")}
  </svg>`;
}

/* ------------------------------------------------------------------ shell */
const NAV = [
  { group: "Operate", items: [
    { id: "dashboard", label: "Mission Control", ic: "grid" },
    { id: "studio", label: "Workflow Studio", ic: "workflow" },
    { id: "runs", label: "Runs & Traces", ic: "play" },
  ]},
  { group: "Govern", items: [
    { id: "approvals", label: "Approvals", ic: "shield", badge: "approvals" },
    { id: "audit", label: "Audit Trail", ic: "scroll" },
  ]},
  { group: "Fleet", items: [
    { id: "agents", label: "Agents", ic: "cpu" },
    { id: "connectors", label: "Connectors", ic: "plug" },
  ]},
  { group: "System", items: [
    { id: "settings", label: "Settings", ic: "gear" },
  ]},
];
const ROUTE_META = {
  dashboard: ["Operate", "Mission Control"],
  studio: ["Operate", "Workflow Studio"],
  runs: ["Operate", "Runs & Traces"],
  approvals: ["Govern", "Approvals"],
  audit: ["Govern", "Audit Trail"],
  agents: ["Fleet", "Agents"],
  connectors: ["Fleet", "Connectors"],
  settings: ["System", "Settings"],
};

function renderShell() {
  $("#app").classList.add("on");
  const pending = S.ov?.kpi?.pending_approvals || 0;
  const total = S.ov?.kpi?.runs_total || 0;
  $("#rail").innerHTML = `
    <div title="CK-NEXUS">${LOGO}</div>
    ${NAV.flatMap((g) => g.items).map((it) => `
      <button class="rail-btn ${S.route === it.id ? "on" : ""}" data-go="${it.id}" title="${esc(it.label)}">
        ${icon(it.ic, 18)}${it.badge && pending ? `<span class="badge"></span>` : ""}
      </button>`).join("")}
    <div class="grow"></div>
    <button class="rail-btn" id="helpBtn" title="Shortcuts">${icon("info", 17)}</button>
    <button class="avatar" id="avatarBtn" title="${esc(S.user?.email || "")}">${esc(initials(S.user?.name || "OP"))}</button>`;

  $("#navpanel").innerHTML = `
    <div class="nav-head">
      <div class="ws"><span class="sq">CK</span><div><div>CK-NEXUS</div>
        <div style="font-size:10px;color:var(--dim);font-weight:400;margin-top:1px">Autonomous operations</div></div></div>
      <div class="plan"><span>${esc(S.user?.role || "member")} workspace</span><b>v2.0</b></div>
    </div>
    <div class="nav-scroll">
      ${NAV.map((g) => `<div class="nav-group"><span>${g.group}</span>
        ${g.items.map((it) => {
          const n = it.badge === "approvals" ? pending : it.id === "runs" ? total : 0;
          return `<button class="nav-item ${S.route === it.id ? "on" : ""}" data-go="${it.id}">
            ${icon(it.ic, 15)}<span>${it.label}</span>${n ? `<span class="n ${it.badge ? "hot" : ""}">${n}</span>` : ""}</button>`;
        }).join("")}</div>`).join("")}
    </div>
    <div class="nav-foot">
      <div class="health">
        <div class="row"><span>Engine</span><b style="color:${S.halted ? "var(--red)" : "var(--mint)"}">${S.halted ? "Halted" : "Operational"}</b></div>
        <div class="bar"><i style="width:${S.halted ? 12 : 98}%;${S.halted ? "background:#F87171" : ""}"></i></div>
        <div class="row" style="margin:7px 0 0"><span>${S.live ? "Live stream" : "Stream offline"}</span><span>${S.ov?.uptime_s ? Math.round(S.ov.uptime_s / 60) + "m up" : "—"}</span></div>
      </div>
    </div>`;
  $$("[data-go]").forEach((b) => (b.onclick = () => go(b.dataset.go)));
  $("#avatarBtn").onclick = () => userMenu();
  $("#helpBtn").onclick = shortcuts;
}

function renderTopbar() {
  const [g, name] = ROUTE_META[S.route] || ["", ""];
  const pending = S.ov?.kpi?.pending_approvals || 0;
  $("#topbar").innerHTML = `
    <div class="crumb"><span>${g}</span><span class="slash">/</span><b>${name}</b>
      ${S.route === "studio" && S.wf ? `<span class="slash">/</span><b style="color:var(--mint)">${esc(S.wf.name)}</b>` : ""}</div>
    <div class="grow"></div>
    <button class="searchbtn" id="palBtn">${icon("search", 14)}<span>Jump to anything…</span><kbd>⌘K</kbd></button>
    <div class="live ${S.live ? "" : "off"}"><span class="p"></span>${S.live ? "Live" : "Reconnecting"}</div>
    <button class="btn btn-danger-ghost btn-sm" id="killBtn" title="${S.halted ? "Resume all runs" : "Halt all runs"}">
      ${icon(S.halted ? "play" : "alert", 13)} ${S.halted ? "Resume" : "Kill Switch"}</button>
    <button class="btn-icon" id="bellBtn" title="Notifications" style="position:relative">
      ${icon("send", 15)}${pending ? `<span style="position:absolute;top:4px;right:4px;width:6px;height:6px;border-radius:50%;background:var(--amber);box-shadow:0 0 7px var(--amber)"></span>` : ""}
    </button>`;
  $("#palBtn").onclick = openPalette;
  $("#killBtn").onclick = killSwitch;
  $("#bellBtn").onclick = notificationsDrawer;
}

function renderStatusbar() {
  const k = S.ov?.kpi || {};
  $("#statusbar").innerHTML = `
    <span class="ok">● engine:${S.halted ? "halted" : "ready"}</span>
    <span>runs:${k.active_runs || 0} active</span>
    <span>approvals:${k.pending_approvals || 0} pending</span>
    <span>agents:${k.agents || 0}</span>
    <div class="grow"></div>
    <span>sse:${S.live ? "streaming" : "retry"}</span>
    <span>session:${esc(S.user?.email || "—")}</span>
    <span>v2.0.0</span>`;
}

function openWorkflow(id) {
  S.sel = null; S.run = null;
  history.replaceState(null, "", "?wf=" + id);
  if (S.route === "studio") renderView(); else go("studio");
}

function go(route) {
  S.route = route;
  if (route !== "studio") S.run = null;
  renderShell(); renderTopbar(); renderView(); renderStatusbar();
  if (location.hash !== "#" + route) history.replaceState(null, "", "#" + route);
}

/* ----------------------------------------------------------------- router */
async function renderView() {
  const v = $("#view");
  v.style.padding = S.route === "studio" ? "20px 22px" : "";
  const fn = { dashboard: viewDashboard, studio: viewStudio, runs: viewRuns, approvals: viewApprovals,
    agents: viewAgents, connectors: viewConnectors, audit: viewAudit, settings: viewSettings }[S.route] || viewDashboard;
  v.innerHTML = skeleton();
  try { await fn(v); } catch (e) { v.innerHTML = `<div class="card pad"><div class="alert">${icon("alert", 14)}<div>${esc(e.message)}</div></div></div>`; }
}

function skeleton() {
  return `<div style="display:grid;gap:14px">
    <div class="card" style="height:96px;opacity:.5"></div>
    <div class="grid g4">${Array(4).fill('<div class="card" style="height:104px;opacity:.4"></div>').join("")}</div>
    <div class="card" style="height:280px;opacity:.3"></div></div>`;
}

/* -------------------------------------------------------------- dashboard */
async function viewDashboard(v) {
  S.ov = await api("/api/overview");
  S.halted = !!S.ov.kpi.halted;
  if (!S._feedSeeded && S.ov.audit?.length) {
    S._feedSeeded = true;
    S.feed = S.ov.audit.slice(0, 10).map((a) => ({
      html: `<b>${esc(a.event)}</b> · ${esc(a.detail)}`,
      kind: a.type === "error" ? "e" : a.type === "approval" ? "b" : "a",
      ts: new Date(a.ts).toLocaleTimeString("en-GB", { hour12: false }),
    }));
  }
  const k = S.ov.kpi;
  const series = S.ov.series.slice(-S.dashRange);
  const maxRuns = Math.max(1, ...series.map((s) => s.runs));
  const notifs = S.ov.notifications || [];
  const pending = S.ov.approvals || [];

  v.innerHTML = `
  <div class="page-head">
    <div><h1>Good ${greeting()}, ${esc((S.user?.name || "operator").split(" ")[0])}</h1>
      <p>Everything running right now — executions, human gates, spend and the integrity of the audit chain.</p></div>
    <div class="actions">
      <div class="seg" id="rangeSeg">
        <button data-r="7" class="${S.dashRange === 7 ? "on" : ""}">7d</button>
        <button data-r="14" class="${S.dashRange === 14 ? "on" : ""}">14d</button>
      </div>
      <button class="btn btn-ghost btn-sm" id="dashRefresh">${icon("refresh", 13)} Refresh</button>
      <button class="btn btn-primary btn-sm" id="dashRun">${icon("play", 13)} Run workflow</button>
    </div>
  </div>

  <div class="grid g4" style="margin-bottom:14px">
    ${kpi("Executions", fmtInt(k.runs_total), `${k.runs_succeeded} succeeded`, spark(series.map((s) => s.runs), "#5EEAD4"))}
    ${kpi("Success rate", k.success_rate + "<small>%</small>", `${k.active_runs} in flight`, ring(k.success_rate))}
    ${kpi("Tokens processed", fmtTok(k.tokens), fmtMoney(k.cost) + " spend", spark(series.map((s) => s.tokens), "#8B5CF6"))}
    ${kpi("Awaiting humans", fmtInt(k.pending_approvals), k.pending_approvals ? "gates blocking runs" : "no gates open", ring(k.pending_approvals ? Math.min(100, k.pending_approvals * 18) : 0, "#F5B84C"))}
  </div>

  <div class="dash-grid">
    <div style="display:grid;gap:14px;min-width:0">
      <div class="card">
        <div class="card-head"><h3>Execution volume</h3>
          <span class="sub">${series[0]?.day || ""} → ${series[series.length - 1]?.day || ""}</span></div>
        <div class="card-body">
          <div class="bar-chart">
            ${series.map((s) => `<div class="bar" style="height:${Math.max(4, (s.runs / maxRuns) * 100)}%"
              title="${s.day}: ${s.runs} runs · ${fmtTok(s.tokens)} tokens"><span>${s.day.slice(8)}</span></div>`).join("")}
          </div>
          <div style="display:flex;gap:18px;margin-top:26px;font-size:11.5px;color:var(--muted)">
            <span><b style="color:var(--text)">${fmtInt(series.reduce((a, s) => a + s.runs, 0))}</b> runs</span>
            <span><b style="color:var(--text)">${fmtTok(series.reduce((a, s) => a + s.tokens, 0))}</b> tokens</span>
            <span><b style="color:var(--text)">${fmtMoney(series.reduce((a, s) => a + s.cost, 0))}</b> cost</span>
            <span style="margin-left:auto">Engine executes every step server-side</span>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-head"><h3>Latest executions</h3>
          <button class="btn btn-sm btn-ghost" style="margin-left:auto" data-go="runs">All runs ${icon("chevron", 12)}</button></div>
        <div style="overflow:auto"><table class="tbl">
          <thead><tr><th>Run</th><th>Workflow</th><th>Trigger</th><th>Tokens</th><th>Started</th><th>Status</th></tr></thead>
          <tbody>${(S.ov.runs || []).slice(0, 7).map((r) => `
            <tr class="click" data-run="${r.id}">
              <td class="mono">${esc(r.id.slice(0, 12))}</td>
              <td>${esc(r.workflow_name)}</td>
              <td><span class="tag">${esc(r.trigger)}</span></td>
              <td class="mono">${fmtTok(r.tokens)}</td>
              <td class="mono">${timeAgo(r.started_at)}</td>
              <td>${chip(r.status)}</td>
            </tr>`).join("") || `<tr><td colspan="6" class="empty">No executions yet</td></tr>`}</tbody>
        </table></div>
      </div>
    </div>

    <div style="display:grid;gap:14px;min-width:0">
      <div class="card">
        <div class="card-head"><h3>Live activity</h3><span class="sub" style="margin-left:auto">SSE</span></div>
        <div class="feed" id="feedBox">${feedHTML()}</div>
      </div>

      <div class="card">
        <div class="card-head"><h3>Needs a decision</h3>${pending.length ? `<span class="chip wait" style="margin-left:auto">${pending.length}</span>` : ""}</div>
        <div>${pending.length ? pending.map((a) => `
          <div class="notif">
            <div class="h">${icon("shield", 11)} ${esc(a.risk)} risk · ${timeAgo(a.created_at)}</div>
            <div class="b" style="color:var(--text)">${esc(a.title)}</div>
            <button class="btn btn-sm btn-soft" style="margin-top:7px" data-ap="${a.id}">Review gate ${icon("arrow", 11)}</button>
          </div>`).join("") : `<div class="empty"><b>No open gates</b>Every run that needed a human has an answer.</div>`}</div>
      </div>

      <div class="card">
        <div class="card-head"><h3>Fleet</h3><button class="btn btn-sm btn-ghost" style="margin-left:auto" data-go="agents">Manage</button></div>
        <div>${(S.ov.agents || []).slice(0, 4).map((a) => `
          <div class="agent-mini">
            <span class="av">${esc(initials(a.name))}</span>
            <div><div class="nm">${esc(a.name)}</div><div class="st">${esc(a.dept)}</div></div>
            <div class="progress"><i style="width:${Math.min(100, Math.round((a.used / Math.max(1, a.quota)) * 100))}%"></i></div>
          </div>`).join("")}</div>
      </div>

      ${notifs.length ? `<div class="card">
        <div class="card-head"><h3>Delivered output</h3><span class="sub" style="margin-left:auto">${notifs.length}</span></div>
        ${notifs.slice(0, 3).map((n) => `<div class="notif"><div class="h">${icon("send", 11)} ${timeAgo(n.ts)}</div>
          <div class="b">${esc(n.body)}</div></div>`).join("")}
      </div>` : ""}
    </div>
  </div>`;

  $$("[data-go]").forEach((b) => (b.onclick = () => go(b.dataset.go)));
  $$("[data-run]").forEach((tr) => (tr.onclick = () => openRun(tr.dataset.run)));
  $$("[data-ap]").forEach((b) => (b.onclick = () => { S.apSel = b.dataset.ap; go("approvals"); }));
  $$("#rangeSeg button").forEach((b) => (b.onclick = () => { S.dashRange = Number(b.dataset.r); renderView(); }));
  $("#dashRefresh").onclick = () => renderView();
  $("#dashRun").onclick = runPicker;
  renderFeedBox();
}

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "morning" : h < 18 ? "afternoon" : "evening";
}
function kpi(label, value, foot, art) {
  return `<div class="kpi"><div class="label">${label}</div><div class="value">${value}</div>
    <div class="foot">${foot}</div><div class="spark">${art}</div></div>`;
}
function spark(data, color) {
  const w = 108, h = 34, max = Math.max(1, ...data), min = Math.min(...data);
  const pts = data.map((d, i) => [ (i / Math.max(1, data.length - 1)) * w, h - ((d - min) / Math.max(1, max - min)) * (h - 6) - 3 ]);
  const path = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  return `<svg width="${w}" height="${h}" style="margin:2px 6px 6px 0">
    <path d="${path}" fill="none" stroke="${color}" stroke-width="1.5" opacity=".9"/>
    <path d="${path} L ${w} ${h} L 0 ${h} Z" fill="${color}" opacity=".08"/></svg>`;
}
function ring(pct, color = "#5EEAD4") {
  const r = 19, c = 2 * Math.PI * r, p = Math.max(0, Math.min(100, pct || 0));
  return `<div class="ring"><svg width="52" height="52"><circle cx="26" cy="26" r="${r}" stroke="#1c2531" stroke-width="4" fill="none"/>
    <circle cx="26" cy="26" r="${r}" stroke="${color}" stroke-width="4" fill="none" stroke-linecap="round"
      stroke-dasharray="${c}" stroke-dashoffset="${c - (p / 100) * c}"/></svg>
    <div class="lab"><b>${Math.round(p)}%</b></div></div>`;
}
function feedHTML() {
  if (!S.feed.length) return `<div class="empty"><b>Listening</b>Engine events appear here the moment they happen.</div>`;
  return S.feed.slice(0, 24).map((e) => `<div class="feed-item">
    <span class="ic ${e.kind}">${icon(e.kind === "e" ? "alert" : e.kind === "b" ? "spark" : "bolt", 11)}</span>
    <div class="t">${e.html}</div><span class="ts">${e.ts}</span></div>`).join("");
}
function renderFeedBox() { const b = $("#feedBox"); if (b) b.innerHTML = feedHTML(); }

/* ---------------------------------------------------------------- studio */
async function viewStudio(v) {
  S.workflows = await api("/api/workflows");
  if (!S.workflows.length) { v.innerHTML = `<div class="card pad empty"><b>No workflows</b>Create your first workflow to get started.</div>`; return; }
  const id = new URLSearchParams(location.search).get("wf") || S.wf?.id || S.workflows[0].id;
  const full = await api("/api/workflows/" + id);
  S.wf = full;
  S.graph = full.graph && full.graph.nodes ? full.graph : { nodes: [], edges: [] };
  S.sel = S.sel && S.graph.nodes.find((n) => n.id === S.sel) ? S.sel : null;
  if (S.run && S.run.workflow_id !== full.id) S.run = null;
  if (!S.run) {
    const savedRun = localStorage.getItem("ckn.run." + full.id);
    if (savedRun) {
      try {
        const r = await api("/api/runs/" + savedRun);
        if (r && r.workflow_id === full.id) S.run = r;
      } catch { localStorage.removeItem("ckn.run." + full.id); }
    }
  }

  v.innerHTML = `
  <div class="page-head" style="margin-bottom:14px">
    <div><h1>Workflow Studio</h1><p>Compose the loop, then execute it for real. Every node below is a server-side step.</p></div>
    <div class="actions">
      <select class="input" id="wfPick" style="height:32px;width:220px;font-size:12px">
        ${S.workflows.map((w) => `<option value="${w.id}" ${w.id === full.id ? "selected" : ""}>${esc(w.name)}</option>`).join("")}
      </select>
      <button class="btn btn-ghost btn-sm" id="newWf">${icon("plus", 13)} New</button>
      <button class="btn btn-ghost btn-sm" id="saveWf">${icon("download", 13)} Save</button>
      <button class="btn btn-primary btn-sm" id="runWf">${icon("play", 12)} Save & Run</button>
    </div>
  </div>

  <div class="studio">
    <div class="studio-main">
      <div class="studio-toolbar">
        <div class="name"><span class="dot"></span>${esc(full.name)}</div>
        <span class="chip ${full.enabled ? "ok" : "idle"}">${full.enabled ? "Enabled" : "Disabled"}</span>
        <span class="tag">${S.graph.nodes.length} nodes</span>
        <span class="tag">${S.graph.edges.length} edges</span>
        <div class="grow"></div>
        <button class="btn btn-sm btn-ghost" id="studioDocs">${icon("info", 12)} Contract</button>
        <button class="btn btn-sm btn-ghost" id="deployToggle" title="Toggle schedule">${icon("clock", 12)} ${full.schedule_minutes ? "Every " + full.schedule_minutes + "m" : "Manual"}</button>
      </div>
      <div class="canvas-wrap" id="cw">
        <div class="canvas" id="cv" style="transform:translate(${S.pan.x}px,${S.pan.y}px) scale(${S.zoom})">
          <svg class="edges" id="edgeLayer"></svg>
          <div id="nodeLayer"></div>
        </div>
        <div class="canvas-tools">
          <button id="zoomOut" title="Zoom out">−</button><span class="z" id="zoomLab">${Math.round(S.zoom * 100)}%</span>
          <button id="zoomIn" title="Zoom in">+</button>
          <button id="zoomFit" title="Fit">⤢</button>
        </div>
        <div class="minimap" id="minimap"></div>
        <div class="canvas-hint"><span>drag canvas to pan</span><span>drag port → node to connect</span><span>del removes node</span></div>
      </div>
      <div class="studio-foot">
        <span>engine: server-executed</span><span>·</span><span id="studioRunState">${S.run ? "run " + esc(S.run.id.slice(0, 12)) + " · " + esc(S.run.status) : "no active run"}</span>
        <span style="margin-left:auto">${esc(full.key)}</span>
      </div>
    </div>
    <aside class="studio-side">
      <div class="side-tabs">
        <button data-tab="library" class="${S.sideTab === "library" ? "on" : ""}">Node library</button>
        <button data-tab="inspect" class="${S.sideTab === "inspect" ? "on" : ""}">Inspector</button>
        <button data-tab="run" class="${S.sideTab === "run" ? "on" : ""}">Run</button>
      </div>
      <div class="side-body" id="sideBody"></div>
    </aside>
  </div>`;

  $("#wfPick").onchange = (e) => openWorkflow(e.target.value);
  $("#newWf").onclick = newWorkflowModal;
  $("#saveWf").onclick = () => saveGraph(true);
  $("#runWf").onclick = async () => { await saveGraph(false, true); startRun(); };
  $("#deployToggle").onclick = async () => {
    const next = full.schedule_minutes ? 0 : 60;
    await api("/api/workflows/" + full.id, { method: "PUT", body: { schedule_minutes: next } });
    toast(next ? "Scheduled every 60 minutes" : "Schedule removed, manual/webhook only");
    renderView();
  };
  $("#studioDocs").onclick = () => apiContract(full);
  $$(".side-tabs button").forEach((b) => (b.onclick = () => { S.sideTab = b.dataset.tab; $$(".side-tabs button").forEach((x) => x.classList.toggle("on", x === b)); renderSide(); }));
  $("#zoomIn").onclick = () => zoomBy(1.15);
  $("#zoomOut").onclick = () => zoomBy(1 / 1.15);
  $("#zoomFit").onclick = fitView;

  paintCanvas();
  renderSide();
  bindCanvas();
  if (S.run) refreshRunPanel();
  if (S._fittedFor !== full.id) { S._fittedFor = full.id; setTimeout(fitView, 80); }
}

function nodeStatusFor(nodeId) {
  if (!S.run || !S.run.steps) return "";
  const steps = S.run.steps.filter((s) => s.node_id === nodeId);
  if (!steps.length) return "";
  const last = steps[steps.length - 1];
  return last.status;
}

function paintCanvas() {
  const cv = $("#cv"); if (!cv) return;
  const layer = $("#nodeLayer");
  layer.innerHTML = S.graph.nodes.map((n) => {
    const st = nodeStatusFor(n.id);
    const meta = NODE_META[n.type] || NODE_META.agent;
    const cfg = n.config || {};
    const sub = { trigger: cfg.mode || "manual", agent: cfg.agent || "agent", tool: (cfg.method || "GET"),
      approval: cfg.risk || "gate", condition: "branch", delay: (cfg.seconds || 2) + "s", notify: cfg.channel || "in-app",
      transform: "vars" }[n.type] || meta.name;
    const detail = { agent: cfg.prompt, tool: cfg.url, approval: cfg.ask, condition: cfg.expr,
      notify: cfg.message, publish: cfg.message, delay: "wait " + (cfg.seconds || 2) + "s", trigger: cfg.mode || "manual" }[n.type] || meta.desc;
    const nx = Number(n.x) || 0, ny = Number(n.y) || 0;
    return `<div class="node ${S.sel === n.id ? "sel" : ""} ${esc(st)}" data-node="${esc(n.id)}" data-type="${esc(n.type)}" style="left:${nx}px;top:${ny}px">
      <span class="status-dot">${st === "failed" ? "!" : st === "waiting" ? "◷" : "✓"}</span>
      <div class="nhead"><span class="nico">${icon(meta.icon, 13)}</span>
        <div style="min-width:0"><div class="ntitle">${esc(n.label)}</div><div class="nsub">${esc(sub)}</div></div></div>
      <div class="nbody">${esc(String(detail || "").slice(0, 46) || meta.desc)}</div>
      <div class="nfoot">${st ? chip(st) : `<span>${esc(n.type)}</span>`}</div>
      <span class="port in" data-port="in" data-node="${esc(n.id)}"></span>
      <span class="port out" data-port="out" data-node="${esc(n.id)}"></span>
    </div>`;
  }).join("");
  paintEdges();
  paintMinimap();
  $("#zoomLab") && ($("#zoomLab").textContent = Math.round(S.zoom * 100) + "%");
}

function nodeById(id) { return S.graph.nodes.find((n) => n.id === id); }
function edgePath(a, b, isSelf) {
  const ax = a.x + 196, ay = a.y + 44, bx = b.x, by = b.y + 44;
  if (isSelf) return `M${ax} ${ay} C ${ax + 80} ${ay - 60}, ${bx - 80} ${by - 60}, ${bx} ${by}`;
  const dx = Math.max(40, Math.abs(bx - ax) * 0.5);
  return `M${ax} ${ay} C ${ax + dx} ${ay}, ${bx - dx} ${by}, ${bx} ${by}`;
}
function paintEdges(live) {
  const svg = $("#edgeLayer"); if (!svg) return;
  const runSteps = S.run?.steps || [];
  const doneIds = new Set(runSteps.filter((s) => s.status === "done").map((s) => s.node_id));
  const activeIds = new Set(runSteps.filter((s) => ["running", "waiting"].includes(s.status)).map((s) => s.node_id));
  svg.innerHTML = S.graph.edges.map((e) => {
    const a = nodeById(e.from), b = nodeById(e.to);
    if (!a || !b) return "";
    const active = live === e.id || (activeIds.has(e.from) && !doneIds.has(e.to));
    const done = doneIds.has(e.from) && doneIds.has(e.to);
    return `<path id="edge-${esc(e.id)}" class="edge ${active ? "active" : done ? "done" : ""} ${e.when ? "cond" : ""}"
      d="${edgePath(a, b)}" data-edge="${esc(e.id)}" marker-end="url(#arr)"/>`;
  }).join("") + `<defs><marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M0 0L8 4L0 8z" fill="#3a4757"/></marker></defs>`;
}

function paintMinimap() {
  const mm = $("#minimap"); if (!mm) return;
  if (!S.graph.nodes.length) { mm.innerHTML = ""; return; }
  const xs = S.graph.nodes.map((n) => n.x), ys = S.graph.nodes.map((n) => n.y);
  const minX = Math.min(...xs) - 40, minY = Math.min(...ys) - 40;
  const w = Math.max(...xs) + 240 - minX, h = Math.max(...ys) + 160 - minY;
  const sc = Math.min(140 / w, 82 / h);
  mm.innerHTML = `<div style="position:relative;width:100%;height:100%">
    ${S.graph.nodes.map((n) => `<span class="mm-node" style="left:${(n.x - minX) * sc}px;top:${(n.y - minY) * sc}px;width:${196 * sc}px;height:${80 * sc}px;background:${n.type === "approval" ? "#8B5CF6" : n.type === "trigger" ? "#F5B84C" : "#3f4c5e"}"></span>`).join("")}
  </div>`;
}

function bindCanvas() {
  const wrap = $("#cw"); if (!wrap) return;
  let panning = null, drag = null, connecting = null;

  wrap.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".canvas-tools") || e.target.closest(".minimap")) return;
    const port = e.target.closest(".port");
    const nodeEl = e.target.closest(".node");
    if (port) {
      e.preventDefault();
      if (port.dataset.port === "out") {
        const from = port.dataset.node;
        const a = nodeById(from);
        connecting = { from, ax: a.x + 196, ay: a.y + 44 };
        const r = wrap.getBoundingClientRect();
        connecting.x = (e.clientX - r.left - S.pan.x) / S.zoom;
        connecting.y = (e.clientY - r.top - S.pan.y) / S.zoom;
        paintTempReal(connecting);
      }
      return;
    }
    if (nodeEl) {
      const id = nodeEl.dataset.node;
      const n = nodeById(id);
      S.sel = id;
      $$(".node").forEach((x) => x.classList.toggle("sel", x.dataset.node === id));
      if (S.sideTab !== "inspect") { S.sideTab = "inspect"; $$(".side-tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === "inspect")); }
      renderSide();
      drag = { id, startX: e.clientX, startY: e.clientY, nx: n.x, ny: n.y, moved: false };
      nodeEl.setPointerCapture(e.pointerId);
      return;
    }
    panning = { x: e.clientX, y: e.clientY, px: S.pan.x, py: S.pan.y };
    wrap.classList.add("dragging");
  });

  wrap.addEventListener("pointermove", (e) => {
    if (panning) {
      S.pan = { x: panning.px + (e.clientX - panning.x), y: panning.py + (e.clientY - panning.y) };
      applyTransform();
    } else if (drag) {
      const n = nodeById(drag.id);
      n.x = Math.round(drag.nx + (e.clientX - drag.startX) / S.zoom);
      n.y = Math.round(drag.ny + (e.clientY - drag.startY) / S.zoom);
      drag.moved = true;
      const el = document.querySelector(`.node[data-node="${drag.id}"]`);
      el.style.left = n.x + "px"; el.style.top = n.y + "px";
      paintEdges(); paintMinimap();
    } else if (connecting) {
      const r = wrap.getBoundingClientRect();
      connecting.x = (e.clientX - r.left - S.pan.x) / S.zoom;
      connecting.y = (e.clientY - r.top - S.pan.y) / S.zoom;
      paintTempReal(connecting);
    }
  });

  const end = (e) => {
    if (panning) { panning = null; wrap.classList.remove("dragging"); }
    if (drag) { if (drag.moved) scheduleSave(); drag = null; }
    if (connecting) {
      const el = document.elementFromPoint(e.clientX, e.clientY);
      const target = el?.closest(".node");
      if (target && target.dataset.node !== connecting.from) addEdge(connecting.from, target.dataset.node);
      connecting = null;
      const tmp = $("#tmpEdge"); if (tmp) tmp.remove();
    }
  };
  wrap.addEventListener("pointerup", end);
  wrap.addEventListener("pointerleave", (e) => { if (connecting) { connecting = null; const t = $("#tmpEdge"); if (t) t.remove(); } });

  wrap.addEventListener("wheel", (e) => {
    if (e.ctrlKey || e.metaKey || true) {
      e.preventDefault();
      const r = wrap.getBoundingClientRect();
      const mx = e.clientX - r.left, my = e.clientY - r.top;
      const factor = e.deltaY < 0 ? 1.08 : 0.926;
      zoomAt(mx, my, factor);
    }
  }, { passive: false });

  document.onkeydown = (e) => {
    if (e.target.matches("input,textarea,select")) return;
    if ((e.key === "Delete" || e.key === "Backspace") && S.sel && S.route === "studio") {
      e.preventDefault(); deleteNode(S.sel);
    }
    if (e.key === "Escape") { closePalette(); }
  };
}

function paintTempReal(conn) {
  const svg = $("#edgeLayer"); if (!svg) return;
  let p = $("#tmpEdge");
  if (!p) { p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.id = "tmpEdge"; p.setAttribute("stroke", "#5EEAD4"); p.setAttribute("stroke-width", "1.8"); p.setAttribute("stroke-dasharray", "5 4"); p.setAttribute("fill", "none"); svg.appendChild(p); }
  const ax = conn.ax, ay = conn.ay, bx = conn.x, by = conn.y;
  const dx = Math.max(40, Math.abs(bx - ax) * 0.5);
  p.setAttribute("d", `M${ax} ${ay} C ${ax + dx} ${ay}, ${bx - dx} ${by}, ${bx} ${by}`);
}
function applyTransform() {
  const cv = $("#cv"); if (cv) cv.style.transform = `translate(${S.pan.x}px,${S.pan.y}px) scale(${S.zoom})`;
}
function zoomAt(mx, my, f) {
  const z = Math.max(0.3, Math.min(1.6, S.zoom * f));
  const k = z / S.zoom;
  S.pan = { x: mx - (mx - S.pan.x) * k, y: my - (my - S.pan.y) * k };
  S.zoom = z;
  applyTransform();
  const lab = $("#zoomLab"); if (lab) lab.textContent = Math.round(z * 100) + "%";
}
function zoomBy(f) {
  const wrap = $("#cw"); if (!wrap) return;
  zoomAt(wrap.clientWidth / 2, wrap.clientHeight / 2, f);
}
function fitView() {
  const wrap = $("#cw"); if (!wrap || !S.graph.nodes.length) return;
  const xs = S.graph.nodes.map((n) => n.x), ys = S.graph.nodes.map((n) => n.y);
  const minX = Math.min(...xs) - 60, minY = Math.min(...ys) - 50;
  const maxX = Math.max(...xs) + 260, maxY = Math.max(...ys) + 140;
  const z = Math.min(1.3, Math.min(wrap.clientWidth / (maxX - minX), wrap.clientHeight / (maxY - minY)));
  S.zoom = Math.max(0.35, z);
  S.pan = { x: 20 - minX * S.zoom, y: 20 - minY * S.zoom };
  applyTransform();
  const lab = $("#zoomLab"); if (lab) lab.textContent = Math.round(S.zoom * 100) + "%";
}

function addEdge(from, to) {
  if (S.graph.edges.some((e) => e.from === from && e.to === to)) return;
  const src = nodeById(from);
  const when = src?.type === "condition" ? "true" : undefined;
  S.graph.edges.push({ id: uid("e"), from, to, ...(when ? { when } : {}) });
  paintCanvas(); scheduleSave();
  toast("Edge connected");
}
function addNode(type) {
  const wrap = $("#cw");
  const x = Math.round((wrap.clientWidth / 2 - S.pan.x) / S.zoom - 100);
  const y = Math.round((wrap.clientHeight / 2 - S.pan.y) / S.zoom - 40);
  const meta = NODE_META[type];
  const base = { id: uid(type === "trigger" ? "trigger" : "n"), type, label: meta.name, x, y, config: {} };
  const defaults = {
    trigger: { mode: "manual" },
    agent: { agent: "Research Agent", prompt: "Summarise {{input.topic}} in two sentences.", confidence: 0.85 },
    tool: { method: "GET", url: "https://api.github.com/zen", body: "" },
    approval: { risk: "medium", impact: "Gates the next step", ask: "Approve this step?" },
    condition: { expr: "{{input.amount}} > 1000" },
    delay: { seconds: 3 },
    notify: { channel: "inapp", message: "{{nodes." + (S.graph.nodes[0]?.id || "trigger") + ".fired}}" },
    publish: { channel: "inapp", message: "Delivered: {{input.topic}}" },
    transform: { set: { key: "value" } },
  };
  base.config = defaults[type] || {};
  S.graph.nodes.push(base);
  S.sel = base.id;
  S.sideTab = "inspect";
  paintCanvas(); scheduleSave();
  $$(".side-tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === "inspect"));
  renderSide();
}
function deleteNode(id) {
  S.graph.nodes = S.graph.nodes.filter((n) => n.id !== id);
  S.graph.edges = S.graph.edges.filter((e) => e.from !== id && e.to !== id);
  S.sel = null;
  paintCanvas(); renderSide(); scheduleSave();
}

let saveTimer = null;
function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => saveGraph(false, true), 700);
}
async function saveGraph(notify, quiet) {
  if (!S.wf) return;
  try {
    await api("/api/workflows/" + S.wf.id, { method: "PUT", body: { graph: S.graph, name: S.wf.name, schedule_minutes: S.wf.schedule_minutes } });
    if (notify) toast("Workflow saved");
    else if (!quiet) toast("Saved");
  } catch (e) { toast(e.message, "err"); }
}

function renderSide() {
  const box = $("#sideBody"); if (!box) return;
  if (S.sideTab === "library") {
    box.innerHTML = `
      <div class="lib-search"><input id="libQ" placeholder="Search nodes…" /></div>
      <div id="libList">${Object.entries(NODE_META).map(([t, m]) => `
        <button class="lib-item" data-add="${t}">
          <span class="ic">${icon(m.icon, 13)}</span>
          <span><span style="display:block">${m.name}</span><span style="font-size:10px;color:var(--dim)">${m.desc}</span></span>
          <span class="d">+</span>
        </button>`).join("")}</div>
      <div style="padding:12px 14px;border-top:1px solid var(--line);font-size:11px;color:var(--dim);line-height:1.6">
        <b style="color:var(--muted);display:block;margin-bottom:4px">How the loop runs</b>
        Trigger fires → engine walks the graph. Tool nodes make real HTTP calls. Approval nodes suspend the run until a human decides. Every step is persisted and hashed.
      </div>`;
    $$("[data-add]").forEach((b) => (b.onclick = () => addNode(b.dataset.add)));
    $("#libQ").oninput = (e) => {
      const q = e.target.value.toLowerCase();
      $$("#libList .lib-item").forEach((b) => (b.style.display = b.textContent.toLowerCase().includes(q) ? "" : "none"));
    };
    return;
  }
  if (S.sideTab === "inspect") {
    const n = nodeById(S.sel);
    if (!n) { box.innerHTML = `<div class="empty"><b>Nothing selected</b>Click a node on the canvas to edit its contract.</div>`; return; }
    const c = n.config || {};
    box.innerHTML = `<div class="insp">
      <h4>${esc(n.label)}</h4><div class="t">${esc(n.id)} · ${n.type}</div>
      <div class="field"><label>Label</label><input id="f-label" value="${esc(n.label)}"></div>
      ${n.type === "trigger" ? `
        <div class="field"><label>Mode</label><select id="f-mode">${["manual", "webhook", "schedule"].map((m) => `<option ${c.mode === m ? "selected" : ""}>${m}</option>`).join("")}</select>
          <div class="hint">Webhook: POST /api/hooks/${esc(S.wf.key)}</div></div>`
      : ""}
      ${n.type === "agent" ? `
        <div class="field"><label>Agent</label><select id="f-agent">${(S.ov?.agents || []).map((a) => `<option ${c.agent === a.name ? "selected" : ""}>${esc(a.name)}</option>`).join("")}</select></div>
        <div class="field"><label>Prompt template</label><textarea id="f-prompt">${esc(c.prompt || "")}</textarea>
          <div class="hint">Use {{input.x}} or {{nodes.id.field}}</div></div>
        <div class="field"><label>Confidence</label><input id="f-confidence" type="number" step="0.01" min="0" max="1" value="${c.confidence ?? 0.8}"></div>` : ""}
      ${n.type === "tool" ? `
        <div class="field"><label>Method</label><select id="f-method">${["GET", "POST", "PUT", "PATCH", "DELETE"].map((m) => `<option ${c.method === m ? "selected" : ""}>${m}</option>`).join("")}</select></div>
        <div class="field"><label>URL</label><input id="f-url" value="${esc(c.url || "")}" placeholder="https://… or /api/echo"></div>
        <div class="field"><label>Body (JSON template)</label><textarea id="f-body">${esc(c.body || "")}</textarea></div>
        <div class="hint">Runs a real request from the server, 15s timeout. Relative paths hit this plane.</div>` : ""}
      ${n.type === "approval" ? `
        <div class="field"><label>Risk</label><select id="f-risk">${["low", "medium", "high"].map((m) => `<option ${c.risk === m ? "selected" : ""}>${m}</option>`).join("")}</select></div>
        <div class="field"><label>Impact note</label><input id="f-impact" value="${esc(c.impact || "")}"></div>
        <div class="field"><label>Question to human</label><textarea id="f-ask">${esc(c.ask || "")}</textarea></div>` : ""}
      ${n.type === "condition" ? `
        <div class="field"><label>Expression</label><textarea id="f-expr">${esc(c.expr || "")}</textarea>
          <div class="hint">Supports &gt; &lt; &gt;= &lt;= == != contains &amp;&amp; ||</div></div>` : ""}
      ${n.type === "delay" ? `<div class="field"><label>Seconds</label><input id="f-seconds" type="number" min="0" max="120" value="${c.seconds || 2}"></div>` : ""}
      ${["notify", "publish"].includes(n.type) ? `
        <div class="field"><label>Channel</label><select id="f-channel"><option value="inapp" ${c.channel !== "webhook" ? "selected" : ""}>in-app</option><option value="webhook" ${c.channel === "webhook" ? "selected" : ""}>webhook</option></select></div>
        <div class="field"><label>Webhook URL</label><input id="f-wurl" value="${esc(c.url || "")}" placeholder="https://hooks.slack.com/…"></div>
        <div class="field"><label>Message</label><textarea id="f-message">${esc(c.message || "")}</textarea></div>` : ""}
      ${n.type === "transform" ? `<div class="field"><label>Set (JSON)</label><textarea id="f-set">${esc(JSON.stringify(c.set || {}, null, 2))}</textarea></div>` : ""}
      <div class="insp-actions">
        <button class="btn btn-sm btn-danger-ghost" id="delNode">${icon("trash", 12)} Delete</button>
        <button class="btn btn-sm btn-ghost" id="dupNode" style="margin-left:auto">Duplicate</button>
      </div>
    </div>`;
    const upd = (fn) => { fn(); paintCanvas(); scheduleSave(); };
    $("#f-label").oninput = (e) => { n.label = e.target.value; const el = document.querySelector(`.node[data-node="${n.id}"] .ntitle`); if (el) el.textContent = n.label; };
    if (n.type === "trigger") $("#f-mode").onchange = (e) => upd(() => (n.config.mode = e.target.value));
    if (n.type === "agent") {
      $("#f-agent").onchange = (e) => upd(() => (n.config.agent = e.target.value));
      $("#f-prompt").oninput = (e) => (n.config.prompt = e.target.value);
      $("#f-confidence").oninput = (e) => (n.config.confidence = Number(e.target.value));
    }
    if (n.type === "tool") {
      $("#f-method").onchange = (e) => upd(() => (n.config.method = e.target.value));
      $("#f-url").oninput = (e) => upd(() => (n.config.url = e.target.value));
      $("#f-body").oninput = (e) => (n.config.body = e.target.value);
    }
    if (n.type === "approval") {
      $("#f-risk").onchange = (e) => upd(() => (n.config.risk = e.target.value));
      $("#f-impact").oninput = (e) => (n.config.impact = e.target.value);
      $("#f-ask").oninput = (e) => (n.config.ask = e.target.value);
    }
    if (n.type === "condition") $("#f-expr").oninput = (e) => (n.config.expr = e.target.value);
    if (n.type === "delay") $("#f-seconds").oninput = (e) => (n.config.seconds = Number(e.target.value));
    if (["notify", "publish"].includes(n.type)) {
      $("#f-channel").onchange = (e) => upd(() => (n.config.channel = e.target.value));
      $("#f-wurl").oninput = (e) => (n.config.url = e.target.value);
      $("#f-message").oninput = (e) => (n.config.message = e.target.value);
    }
    if (n.type === "transform") $("#f-set").oninput = (e) => { try { n.config.set = JSON.parse(e.target.value); } catch {} };
    $("#delNode").onclick = () => deleteNode(n.id);
    $("#dupNode").onclick = () => {
      const copy = JSON.parse(JSON.stringify(n));
      copy.id = uid("n"); copy.x += 30; copy.y += 30; copy.label += " copy";
      S.graph.nodes.push(copy); S.sel = copy.id; paintCanvas(); renderSide(); scheduleSave();
    };
    return;
  }
  // run tab
  box.innerHTML = runPanelHTML();
  bindRunPanel();
}

function runPanelHTML() {
  if (!S.run) return `<div class="empty"><b>No run yet</b>Save & Run executes this graph on the server. Steps stream in live.</div>
    <div style="padding:0 14px 16px"><button class="btn btn-primary" style="width:100%" id="runFromPanel">${icon("play", 13)} Execute workflow</button></div>`;
  const r = S.run;
  return `<div style="padding:12px 14px;border-bottom:1px solid var(--line)">
      <div style="display:flex;align-items:center;gap:8px"><b class="mono" style="font-size:11.5px">${esc(r.id)}</b>${chip(r.status)}</div>
      <div style="font-size:11px;color:var(--dim);margin-top:5px">trigger ${esc(r.trigger)} · ${fmtTok(r.tokens)} tokens · ${fmtMoney(r.cost)}</div>
      ${r.error ? `<div class="alert" style="margin:8px 0 0">${esc(r.error)}</div>` : ""}
      <div style="display:flex;gap:6px;margin-top:9px">
        <button class="btn btn-sm btn-ghost" id="openRunDrawer" style="flex:1">Inspect payloads</button>
        ${["failed", "halted", "rejected"].includes(r.status) ? `<button class="btn btn-sm btn-soft" id="retryRun">Retry</button>` : ""}
      </div>
    </div>
    <div class="trace">${(r.steps || []).map((s) => `
      <div class="trace-item" data-step="${s.id}">
        <span class="b ${s.status}"></span>
        <div style="min-width:0"><div class="nm">${esc(s.label)}</div>
          <div class="mt">${s.node_type} · ${dur(s.duration_ms)}</div>
          ${s.output?.error ? `<div style="color:#FCA5A5;font-size:10.5px">${esc(s.output.error)}</div>` : ""}
        </div>
        <span class="mt">${s.status}</span>
      </div>`).join("")}
      ${r.status === "waiting_approval" ? `<div style="padding:8px 14px"><button class="btn btn-sm btn-soft" style="width:100%" id="goApprove">Open approval gate ${icon("arrow", 11)}</button></div>` : ""}
    </div>`;
}

function bindRunPanel() {
  const rb = $("#runFromPanel"); if (rb) rb.onclick = () => startRun();
  const ob = $("#openRunDrawer"); if (ob) ob.onclick = () => openRunDrawer(S.run);
  const ap = $("#goApprove"); if (ap) ap.onclick = () => go("approvals");
  const rt = $("#retryRun"); if (rt) rt.onclick = async () => { await api(`/api/runs/${S.run.id}/retry`, { method: "POST" }); toast("Run requeued"); setTimeout(() => refreshRunPanel(), 700); };
}

async function startRun() {
  if (!S.wf) return;
  const input = { topic: "AI control planes", invoice: "INV-2043", amount: 78000 };
  try {
    const out = await api(`/api/workflows/${S.wf.id}/run`, { method: "POST", body: { input, trigger: "manual" } });
    toast("Execution started");
    const run = await api("/api/runs/" + out.run_id);
    S.run = run;
    localStorage.setItem("ckn.run." + S.wf.id, run.id);
    if (S.sideTab !== "run") { S.sideTab = "run"; $$(".side-tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === "run")); }
    paintCanvas(); renderSide();
    const st = $("#studioRunState"); if (st) st.textContent = `run ${run.id.slice(0, 12)} · ${run.status}`;
    pollRun(out.run_id);
  } catch (e) { toast(e.message, "err"); }
}

let runPoll = null;
function pollRun(id) {
  clearInterval(runPoll);
  let ticks = 0;
  runPoll = setInterval(async () => {
    ticks++;
    try {
      const run = await api("/api/runs/" + id);
      S.run = run;
      if (S.wf) localStorage.setItem("ckn.run." + S.wf.id, run.id);
      if (S.route === "studio") { paintCanvas(); if (S.sideTab === "run") renderSide(); }
      const st = $("#studioRunState"); if (st) st.textContent = `run ${run.id.slice(0, 12)} · ${run.status}`;
      if (["succeeded", "failed", "rejected", "halted", "waiting_approval"].includes(run.status) || ticks > 90) {
        clearInterval(runPoll);
        if (run.status === "waiting_approval") toast("Run is waiting for a human approval", "warn");
        if (run.status === "succeeded") toast("Run completed end to end");
        if (run.status === "failed") toast("Run failed: " + (run.error || ""), "err");
        loadOverviewQuiet();
      }
    } catch { clearInterval(runPoll); }
  }, 1200);
}
async function refreshRunPanel() {
  if (!S.run) return;
  try { S.run = await api("/api/runs/" + S.run.id); paintCanvas(); if (S.sideTab === "run") renderSide(); } catch {}
}

/* -------------------------------------------------------------- run drawer */
async function openRun(id) {
  const run = await api("/api/runs/" + id);
  openRunDrawer(run);
}
function openRunDrawer(run) {
  const ov = document.createElement("div");
  ov.className = "overlay";
  ov.innerHTML = `<aside class="drawer">
    <div class="drawer-head"><div><h3>${esc(run.workflow_name)}</h3><div class="sub">${esc(run.id)}</div></div>
      <div style="margin-left:auto">${chip(run.status)}</div>
      <button class="btn-icon" id="dx">${icon("x", 15)}</button></div>
    <div class="drawer-body">
      <div class="grid g3" style="margin-bottom:14px">
        <div class="kpi" style="padding:10px 12px"><div class="label">Tokens</div><div class="value" style="font-size:19px">${fmtTok(run.tokens)}</div></div>
        <div class="kpi" style="padding:10px 12px"><div class="label">Cost</div><div class="value" style="font-size:19px">${fmtMoney(run.cost)}</div></div>
        <div class="kpi" style="padding:10px 12px"><div class="label">Duration</div><div class="value" style="font-size:19px">${run.finished_at ? dur(Date.parse(run.finished_at) - Date.parse(run.started_at)) : "…"}</div></div>
      </div>
      <dl class="kv" style="margin-bottom:14px">
        <dt>Trigger</dt><dd>${esc(run.trigger)} · by ${esc(run.by)}</dd>
        <dt>Started</dt><dd>${fmtDate(run.started_at)}</dd>
        <dt>Finished</dt><dd>${fmtDate(run.finished_at)}</dd>
        ${run.error ? `<dt>Error</dt><dd style="color:#FCA5A5">${esc(run.error)}</dd>` : ""}
      </dl>
      <div style="font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--dim);margin:16px 0 8px">Step trace</div>
      ${(run.steps || []).map((s) => `
        <div style="border:1px solid var(--line);border-radius:10px;margin-bottom:8px;overflow:hidden">
          <div style="display:flex;align-items:center;gap:8px;padding:9px 11px;background:#0d1219">
            <span class="b ${s.status}" style="width:7px;height:7px;border-radius:50%;background:${s.status === "done" ? "#34D399" : s.status === "failed" ? "#F87171" : s.status === "waiting" ? "#F5B84C" : "#5EEAD4"}"></span>
            <b style="font-size:12px;font-weight:600">${esc(s.label)}</b>
            <span class="tag">${s.node_type}</span>
            <span class="mono" style="margin-left:auto;font-size:10px;color:var(--dim)">${dur(s.duration_ms)}</span>
            ${chip(s.status)}
          </div>
          <div style="padding:0 11px 10px"><div class="code" style="max-height:180px;border:0;padding:8px 0 0">${syntax(JSON.stringify(s.output || {}, null, 2))}</div></div>
        </div>`).join("") || `<div class="empty">No steps recorded</div>`}
      <div style="font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--dim);margin:16px 0 8px">Run context</div>
      <div class="code">${syntax(JSON.stringify(run.ctx || {}, null, 2))}</div>
    </div>
    <div class="drawer-foot">
      ${["failed", "halted", "rejected"].includes(run.status) ? `<button class="btn btn-soft" id="retry">${icon("refresh", 13)} Retry run</button>` : ""}
      <button class="btn btn-ghost" id="dx2">Close</button>
    </div>
  </aside>`;
  ov.addEventListener("click", (e) => { if (e.target === ov) ov.remove(); });
  $("#overlays").appendChild(ov);
  const close = () => ov.remove();
  $("#dx").onclick = close; $("#dx2").onclick = close;
  const rt = $("#retry");
  if (rt) rt.onclick = async () => { await api(`/api/runs/${run.id}/retry`, { method: "POST" }); toast("Run requeued"); close(); renderView(); };
}
function syntax(json) {
  return esc(json)
    .replace(/"([^"\\]+)"(\s*:)/g, '<span class="k">"$1"</span>$2')
    .replace(/: "([^"]*)"/g, ': <span class="s">"$1"</span>')
    .replace(/: (true|false|null)/g, ': <span class="b">$1</span>')
    .replace(/: (-?\d+\.?\d*)/g, ': <span class="n">$1</span>');
}

/* ------------------------------------------------------------------- runs */
async function viewRuns(v) {
  const runs = await api("/api/runs?limit=80");
  v.innerHTML = `
  <div class="page-head"><div><h1>Runs &amp; Traces</h1>
    <p>Every execution the engine performed, with the full step trace and payloads.</p></div>
    <div class="actions"><button class="btn btn-ghost btn-sm" id="runsRefresh">${icon("refresh", 13)} Refresh</button>
      <button class="btn btn-primary btn-sm" id="runsNew">${icon("play", 12)} Run workflow</button></div></div>
  <div class="grid g4" style="margin-bottom:14px">
    ${kpi("Total runs", fmtInt(runs.length), "last 80", spark(runs.map((r) => r.tokens || 0).slice().reverse(), "#5EEAD4"))}
    ${kpi("Succeeded", fmtInt(runs.filter((r) => r.status === "succeeded").length), "completed loops", ring(runs.length ? (runs.filter((r) => r.status === "succeeded").length / runs.length) * 100 : 0))}
    ${kpi("Waiting", fmtInt(runs.filter((r) => r.status === "waiting_approval").length), "human gates", ring(30, "#F5B84C"))}
    ${kpi("Failed", fmtInt(runs.filter((r) => ["failed", "rejected", "blocked"].includes(r.status)).length), "needs attention", ring(12, "#F87171"))}
  </div>
  <div class="card">
    <div class="card-head"><h3>Execution log</h3><span class="sub">${runs.length} records</span></div>
    <div style="overflow:auto"><table class="tbl">
      <thead><tr><th>Run id</th><th>Workflow</th><th>Trigger</th><th class="r">Tokens</th><th class="r">Cost</th><th>Started</th><th>Duration</th><th>Status</th></tr></thead>
      <tbody>${runs.map((r) => `<tr class="click" data-run="${r.id}">
        <td class="mono">${esc(r.id.slice(0, 14))}</td>
        <td>${esc(r.workflow_name)}</td>
        <td><span class="tag">${esc(r.trigger)}</span></td>
        <td class="r mono">${fmtTok(r.tokens)}</td>
        <td class="r mono">${fmtMoney(r.cost)}</td>
        <td class="mono">${fmtDate(r.started_at)}</td>
        <td class="mono">${r.finished_at ? dur(Date.parse(r.finished_at) - Date.parse(r.started_at)) : "—"}</td>
        <td>${chip(r.status)}</td></tr>`).join("") || `<tr><td colspan="8" class="empty"><b>No runs recorded</b>Execute a workflow from the studio.</td></tr>`}</tbody>
    </table></div>
  </div>`;
  $$("[data-run]").forEach((tr) => (tr.onclick = () => openRun(tr.dataset.run)));
  $("#runsRefresh").onclick = () => renderView();
  $("#runsNew").onclick = runPicker;
}

async function runPicker() {
  const wfs = await api("/api/workflows");
  const ov = modal({
    title: "Execute a workflow",
    sub: "Runs on the live engine. Approvals will pause the loop until you decide.",
    body: `<div class="field"><label>Workflow</label><select id="pickWf">${wfs.map((w) => `<option value="${w.id}">${esc(w.name)}</option>`).join("")}</select></div>
      <div class="field"><label>Input JSON</label><textarea id="pickInput" style="height:92px">{ "topic": "AI control planes", "invoice": "INV-2043", "amount": 78000 }</textarea></div>`,
    foot: `<button class="btn btn-ghost" data-close>Cancel</button><button class="btn btn-primary" id="pickRun">${icon("play", 12)} Run now</button>`,
  });
  ov.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => ov.remove()));
  ov.querySelector("#pickRun").onclick = async () => {
    let input = {};
    try { input = JSON.parse(ov.querySelector("#pickInput").value); } catch { return toast("Input is not valid JSON", "err"); }
    const wfId = ov.querySelector("#pickWf").value;
    try {
      const out = await api(`/api/workflows/${wfId}/run`, { method: "POST", body: { input, trigger: "manual" } });
      ov.remove(); toast("Execution started");
      S.run = null;
      await openWorkflow(wfId);
      S.run = await api("/api/runs/" + out.run_id);
      S.sideTab = "run"; paintCanvas(); renderSide();
      pollRun(out.run_id);
    } catch (e) { toast(e.message, "err"); }
  };
}

/* -------------------------------------------------------------- approvals */
async function viewApprovals(v) {
  const rows = await api("/api/approvals");
  const pending = rows.filter((a) => a.status === "pending");
  if (!S.apSel || !rows.find((a) => a.id === S.apSel)) S.apSel = pending[0]?.id || rows[0]?.id || null;
  const sel = rows.find((a) => a.id === S.apSel);

  v.innerHTML = `
  <div class="page-head"><div><h1>Approvals</h1>
    <p>Human gates inside autonomous runs. Approving resumes the live execution exactly where it stopped.</p></div>
    <div class="actions"><span class="chip wait">${pending.length} pending</span>
      <button class="btn btn-ghost btn-sm" id="apRefresh">${icon("refresh", 13)} Refresh</button></div></div>

  <div class="ap-layout">
    <div class="card ap-list">
      <div class="tabs" style="margin:0;padding:0 10px">
        <button class="tab ${S.apFilter !== "pending" ? "on" : ""}" data-apf="all">All ${rows.length}</button>
        <button class="tab ${S.apFilter === "pending" ? "on" : ""}" data-apf="pending">Pending ${pending.length}</button>
      </div>
      ${(S.apFilter === "pending" ? pending : rows).map((a) => `<button class="ap-card ${a.id === S.apSel ? "on" : ""}" data-ap="${a.id}">
        <span class="ic">${icon("shield", 14)}</span>
        <div style="min-width:0"><div class="ti">${esc(a.title)}</div>
          <div class="me">${esc(a.risk)} risk · ${chip(a.status)}</div>
          <div class="me">${timeAgo(a.created_at)} · ${esc(a.run_id.slice(0, 12))}</div></div>
      </button>`).join("") || `<div class="empty"><b>No approvals</b>Gates appear here when a run reaches one.</div>`}
    </div>
    <div class="card" id="apDetail">${sel ? decisionHTML(sel) : `<div class="empty"><b>Select an approval</b>Its payload and controls appear here.</div>`}</div>
  </div>`;

  $$("[data-ap]").forEach((b) => (b.onclick = () => { S.apSel = b.dataset.ap; renderView(); }));
  $$("[data-apf]").forEach((b) => (b.onclick = () => { S.apFilter = b.dataset.apf; renderView(); }));
  $("#apRefresh").onclick = () => renderView();
  bindDecision(sel);
}

function decisionHTML(a) {
  const p = a.payload || {};
  return `<div class="decision" style="padding:16px">
    <div class="risk"><span class="risk-pill risk-${esc(a.risk)}">${esc(a.risk)} risk</span>${chip(a.status)}</div>
    <h2 style="margin:0 0 5px;font-size:19px;letter-spacing:-.02em">${esc(a.title)}</h2>
    <p style="color:var(--muted);font-size:13px;margin:0 0 14px">${esc(a.ask)}</p>
    <dl class="kv"><dt>Run</dt><dd class="mono">${esc(a.run_id)}</dd>
      <dt>Node</dt><dd class="mono">${esc(a.node_id)}</dd>
      <dt>Impact</dt><dd>${esc(a.impact || "—")}</dd>
      <dt>Requested</dt><dd>${fmtDate(a.created_at)}</dd>
      ${a.decided_at ? `<dt>Decided</dt><dd>${fmtDate(a.decided_at)} · ${esc(a.decided_by)}</dd>` : ""}</dl>
    <div class="evidence">
      ${Object.entries(p).map(([k, v]) => `<div class="r"><span class="k">${esc(k)}</span><span style="min-width:0;overflow-wrap:anywhere">${esc(typeof v === "object" ? JSON.stringify(v) : String(v))}</span></div>`).join("") || `<div class="r"><span class="k">payload</span><span>—</span></div>`}
    </div>
    ${a.status === "pending" ? `
      <div class="field" style="margin-top:14px"><label>Decision note (written to the audit chain)</label>
        <textarea id="apComment" placeholder="Why are you approving or rejecting this?"></textarea></div>
      <div style="display:flex;gap:8px;margin-top:4px">
        <button class="btn btn-primary" id="apApprove">${icon("check", 14)} Approve &amp; resume</button>
        <button class="btn btn-danger-ghost" id="apReject">${icon("x", 13)} Reject run</button>
      </div>` : `
      <div class="alert" style="margin-top:14px;background:rgba(52,211,153,.06);border-color:rgba(52,211,153,.22);color:#6EE7B7">
        ${esc(a.decided_by || "system")}: ${esc(a.comment || "no note")}</div>`}
  </div>`;
}
function bindDecision(a) {
  if (!a || a.status !== "pending") return;
  const send = async (decision) => {
    const comment = $("#apComment")?.value || "";
    try {
      await api(`/api/approvals/${a.id}/decide`, { method: "POST", body: { decision, comment } });
      toast(decision === "approved" ? "Approved — run resumed" : "Rejected — run stopped", decision === "approved" ? "ok" : "warn");
      renderView(); loadOverviewQuiet();
    } catch (e) { toast(e.message, "err"); }
  };
  $("#apApprove").onclick = () => send("approved");
  $("#apReject").onclick = () => {
    const m = modal({ title: "Reject this step?", sub: "The run stops and the rejection is written to the audit chain.",
      body: `<div class="field"><label>Reason</label><textarea id="rejNote" placeholder="Optional note for the record"></textarea></div>`,
      foot: `<button class="btn btn-ghost" data-close>Cancel</button><button class="btn btn-danger" id="rejGo">Reject run</button>` });
    m.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => m.remove()));
    m.querySelector("#rejGo").onclick = async () => {
      const note = m.querySelector("#rejNote").value || "Rejected by operator";
      m.remove();
      try {
        await api(`/api/approvals/${a.id}/decide`, { method: "POST", body: { decision: "rejected", comment: note } });
        toast("Rejected — run stopped", "warn"); renderView();
      } catch (e) { toast(e.message, "err"); }
    };
  };
}

/* ----------------------------------------------------------------- agents */
async function viewAgents(v) {
  const agents = await api("/api/agents");
  S.agents = agents;
  v.innerHTML = `
  <div class="page-head"><div><h1>Agents</h1><p>The workforce bound to workflow steps. Pause an agent to stop it accepting new work.</p></div>
    <div class="actions"><button class="btn btn-primary btn-sm" id="newAgent">${icon("plus", 13)} New agent</button></div></div>
  <div class="grid g3">
    ${agents.map((a) => {
      const pct = Math.min(100, Math.round((a.used / Math.max(1, a.quota)) * 100));
      return `<div class="card pad">
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:12px">
          <span class="avatar-lg">${esc(initials(a.name))}</span>
          <div style="min-width:0"><div style="font-weight:600">${esc(a.name)}</div><div class="dim" style="font-size:11.5px">${esc(a.dept)}</div></div>
          <div style="margin-left:auto">${chip(a.status)}</div>
        </div>
        <div style="font-size:11.5px;color:var(--muted);min-height:34px">${esc(a.task)}</div>
        <div style="display:flex;justify-content:space-between;font-size:10.5px;color:var(--dim);margin:10px 0 5px" class="mono">
          <span>${fmtTok(a.used)} / ${fmtTok(a.quota)} tokens</span><span>${pct}%</span></div>
        <div class="progress"><i style="width:${pct}%;${pct > 88 ? "background:linear-gradient(90deg,#F5B84C,#F87171)" : ""}"></i></div>
        <div style="display:flex;align-items:center;gap:6px;margin-top:12px">
          <span class="tag">${esc(a.model)}</span>
          <button class="btn btn-sm btn-ghost" style="margin-left:auto" data-toggle="${a.id}">
            ${a.status === "paused" ? icon("play", 12) + " Resume" : icon("pause", 12) + " Pause"}</button>
        </div>
      </div>`;
    }).join("")}
  </div>
  <div class="card" style="margin-top:14px">
    <div class="card-head"><h3>How agent steps run</h3><span class="sub">engine</span></div>
    <div class="card-body" style="font-size:12.5px;color:var(--muted);line-height:1.65">
      Agent nodes call the model endpoint configured in Settings. Without a model key the engine uses a deterministic local composer, so the loop still runs end to end — the step output is labelled with its engine and model. Token usage and cost are recorded per step and rolled up into the run.
    </div>
  </div>`;
  $$("[data-toggle]").forEach((b) => (b.onclick = async () => {
    try { await api("/api/agents/" + b.dataset.toggle, { method: "PATCH", body: {} }); toast("Agent updated"); renderView(); }
    catch (e) { toast(e.message, "err"); }
  }));
  $("#newAgent").onclick = () => {
    const m = modal({ title: "New agent", sub: "Bind it to an agent node in the studio.",
      body: `<div class="field"><label>Name</label><input id="agName" placeholder="Support Analyst"></div>
        <div class="field"><label>Department</label><input id="agDept" placeholder="Operations"></div>
        <div class="field"><label>Model</label><input id="agModel" value="ck-nexus-local"></div>
        <div class="field"><label>Token quota</label><input id="agQuota" type="number" value="1000000"></div>`,
      foot: `<button class="btn btn-ghost" data-close>Cancel</button><button class="btn btn-primary" id="agCreate">Create agent</button>` });
    m.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => m.remove()));
    m.querySelector("#agCreate").onclick = async () => {
      try {
        await api("/api/agents", { method: "POST", body: { name: m.querySelector("#agName").value || "New Agent",
          dept: m.querySelector("#agDept").value, model: m.querySelector("#agModel").value, quota: Number(m.querySelector("#agQuota").value) } });
        m.remove(); toast("Agent created"); renderView();
      } catch (e) { toast(e.message, "err"); }
    };
  };
}

/* ------------------------------------------------------------- connectors */
async function viewConnectors(v) {
  const rows = await api("/api/connectors");
  v.innerHTML = `
  <div class="page-head"><div><h1>Connectors</h1>
    <p>Endpoints the engine can call for real. "Test" performs a live request from the server.</p></div>
    <div class="actions"><button class="btn btn-ghost btn-sm" id="cnxRefresh">${icon("refresh", 13)} Re-check all</button></div></div>
  <div class="card">
    <div class="card-head"><h3>Registered endpoints</h3><span class="sub">${rows.length}</span></div>
    <div>${rows.map((c) => `
      <div class="cnx-row">
        <span class="avatar-lg" style="background:rgba(96,165,250,.08);border-color:rgba(96,165,250,.2);color:#93C5FD">${icon("plug", 15)}</span>
        <div class="cnx-name">
          <div style="font-weight:500;font-size:13px">${esc(c.name)} <span class="tag" style="margin-left:5px">${esc(c.kind)}</span></div>
          <div class="mono" style="font-size:11px;color:var(--dim);margin-top:2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(c.base_url || "no endpoint configured")}</div>
        </div>
        <div class="cnx-status">
          <div class="mono" style="font-size:11px;color:${c.last_status === "200" ? "#6EE7B7" : c.last_status ? "#FCA5A5" : "var(--dim)"}">
            ${c.last_status ? "HTTP " + esc(c.last_status) : "not tested"}</div>
          <div style="font-size:10px;color:var(--dim)">${c.last_ms != null ? c.last_ms + "ms · " : ""}${c.last_checked ? timeAgo(c.last_checked) : ""}</div>
        </div>
        <button class="btn btn-sm btn-ghost" data-test="${c.id}">${icon("bolt", 12)} Test</button>
        <button class="switch ${c.enabled ? "on" : ""}" data-en="${c.id}" title="Enable"></button>
      </div>`).join("")}</div>
  </div>
  <div class="grid g2" style="margin-top:14px">
    <div class="card pad">
      <h3 style="margin:0 0 8px;font-size:13px">Use a connector from a workflow</h3>
      <p style="color:var(--muted);font-size:12.5px;margin:0 0 10px">Add a Tool Call node and set its URL to the endpoint below, or use a relative path to hit this plane's echo tool.</p>
      <div class="code">POST /api/hooks/agent_onboarding
{ "topic": "quarterly release" }</div>
      <p style="color:var(--dim);font-size:11.5px;margin:10px 0 0">Webhook trigger endpoint — no UI action required.</p>
    </div>
    <div class="card pad">
      <h3 style="margin:0 0 8px;font-size:13px">Reference endpoints</h3>
      <div class="kv">
        <dt>Echo tool</dt><dd class="mono">/api/echo</dd>
        <dt>GitHub</dt><dd class="mono">https://api.github.com/zen</dd>
        <dt>HTTPBin</dt><dd class="mono">https://httpbin.org/post</dd>
      </div>
    </div>
  </div>`;
  $$("[data-test]").forEach((b) => (b.onclick = async () => {
    b.disabled = true; b.innerHTML = `${icon("refresh", 12, "spin")} Testing`;
    try {
      const out = await api(`/api/connectors/${b.dataset.test}/test`, { method: "POST" });
      toast(out.ok ? `Reachable · HTTP ${out.status} · ${out.ms}ms` : `HTTP ${out.status}`, out.ok ? "ok" : "warn");
    } catch (e) { toast(e.message, "err"); }
    renderView();
  }));
  $$("[data-en]").forEach((b) => (b.onclick = async () => {
    const on = !b.classList.contains("on");
    await api("/api/connectors/" + b.dataset.en, { method: "PATCH", body: { enabled: on } }).catch((e) => toast(e.message, "err"));
    b.classList.toggle("on", on);
  }));
  $("#cnxRefresh").onclick = async () => {
    const list = await api("/api/connectors");
    for (const c of list.filter((x) => x.base_url)) {
      await api(`/api/connectors/${c.id}/test`, { method: "POST" }).catch(() => {});
    }
    toast("Health check complete"); renderView();
  };
}

/* ------------------------------------------------------------------ audit */
async function viewAudit(v) {
  const rows = await api("/api/audit");
  const verified = await api("/api/audit/verify");
  v.innerHTML = `
  <div class="page-head"><div><h1>Audit Trail</h1>
    <p>Append-only record, chained with SHA-256. Any edit to a past row breaks verification.</p></div>
    <div class="actions">
      <span class="chip ${verified.valid ? "ok" : "err"}">${verified.valid ? "Chain valid" : "Chain broken"}</span>
      <button class="btn btn-ghost btn-sm" id="verifyBtn">${icon("shield", 12)} Verify chain</button>
      <a class="btn btn-ghost btn-sm" href="/api/audit/export.csv">${icon("download", 12)} Export CSV</a>
    </div></div>
  <div class="grid g3" style="margin-bottom:14px">
    ${kpi("Events", fmtInt(verified.total), "append-only", ring(100))}
    ${kpi("Root hash", `<span class="mono" style="font-size:13px">${esc((verified.rootHash || "—").slice(0, 16))}…</span>`, "sha-256 of the chain head", "")}
    ${kpi("Integrity", verified.valid ? "<span style='color:#6EE7B7'>Verified</span>" : "<span style='color:#FCA5A5'>Broken</span>", verified.checkedAt ? "checked " + timeAgo(verified.checkedAt) : "", ring(verified.valid ? 100 : 0, verified.valid ? "#5EEAD4" : "#F87171"))}
  </div>
  <div class="card">
    <div class="card-head"><h3>Event log</h3>
      <div style="margin-left:auto;display:flex;gap:8px">
        <input class="input" id="auditQ" placeholder="Search actor, event, detail…" style="height:30px;width:240px;font-size:12px">
        <select class="input" id="auditType" style="height:30px;width:130px;font-size:12px">
          <option value="all">All types</option><option value="action">Action</option>
          <option value="approval">Approval</option><option value="error">Error</option></select></div>
    </div>
    <div style="overflow:auto;max-height:calc(100vh - 330px)"><table class="tbl" id="auditTbl">
      <thead><tr><th>Time</th><th>Actor</th><th>Event</th><th>Detail</th><th>Type</th><th>Hash</th></tr></thead>
      <tbody>${auditRows(rows)}</tbody>
    </table></div>
  </div>`;
  const filter = () => {
    const q = $("#auditQ").value.toLowerCase(), t = $("#auditType").value;
    $$("#auditTbl tbody tr").forEach((tr) => {
      const okT = t === "all" || tr.dataset.type === t;
      const okQ = !q || tr.textContent.toLowerCase().includes(q);
      tr.style.display = okT && okQ ? "" : "none";
    });
  };
  $("#auditQ").oninput = filter; $("#auditType").onchange = filter;
  $("#verifyBtn").onclick = async () => {
    try {
      const r = await api("/api/audit/verify");
      modal({ title: r.valid ? "Chain verified" : "Chain broken",
        sub: r.valid ? `${r.total} events · root ${r.rootHash.slice(0, 24)}…` : `First break at event #${r.brokenAt}`,
        body: `<div class="code">${syntax(JSON.stringify(r, null, 2))}</div>`,
        foot: `<button class="btn btn-primary" data-close>Done</button>` })
        .querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => $("#overlays").lastChild.remove()));
    } catch (e) { toast(e.message, "err"); }
  };
}
function auditRows(rows) {
  return rows.map((r) => `<tr data-type="${esc(r.type)}">
    <td class="mono" style="white-space:nowrap">${fmtDate(r.ts)}</td>
    <td>${esc(r.actor)}</td>
    <td><span class="mono" style="font-size:11.5px">${esc(r.event)}</span></td>
    <td style="max-width:420px;overflow-wrap:anywhere">${esc(r.detail)}</td>
    <td>${chip(r.type === "error" ? "failed" : r.type === "approval" ? "waiting" : "ok", r.type)}</td>
    <td class="mono" style="font-size:10.5px;color:#5f6b7c">${esc(r.hash.slice(0, 10))}…</td>
  </tr>`).join("");
}

/* --------------------------------------------------------------- settings */
async function viewSettings(v) {
  const data = await api("/api/settings");
  const cfg = data.values["llm.endpoint"] || {};
  v.innerHTML = `
  <div class="page-head"><div><h1>Settings</h1><p>Model endpoint, demo data and session controls for this control plane.</p></div></div>
  <div class="two-col">
    <div style="display:grid;gap:14px">
      <div class="card">
        <div class="card-head"><h3>Model endpoint</h3><span class="sub">${cfg.has_key ? "key stored server-side" : "no key — local composer"}</span></div>
        <div class="card-body">
          <p style="color:var(--muted);font-size:12.5px;margin:0 0 14px">
            Any OpenAI-compatible endpoint. When a key is present, Agent nodes call the model for real; otherwise the engine uses its deterministic local composer so the loop still completes.</p>
          <div class="grid g2">
            <div class="field"><label>Base URL</label><input id="llmBase" placeholder="https://api.openai.com/v1" value="${esc(cfg.base_url || "")}"></div>
            <div class="field"><label>Model</label><input id="llmModel" placeholder="gpt-4o-mini" value="${esc(cfg.model || "")}"></div>
          </div>
          <div class="field"><label>API key</label><input id="llmKey" type="password" placeholder="${cfg.has_key ? "•••••••• (leave blank to keep)" : "sk-…"}">
            <div class="hint">Stored in the plane database, never returned to the browser.</div></div>
          <button class="btn btn-primary btn-sm" id="saveLlm">Save endpoint</button>
        </div>
      </div>

      <div class="card">
        <div class="card-head"><h3>Workspace</h3><span class="sub">${esc(S.user?.email || "")}</span></div>
        <div class="card-body">
          <dl class="kv">
            <dt>User</dt><dd>${esc(S.user?.name)} · ${esc(S.user?.role)}</dd>
            <dt>Users</dt><dd>${data.users.map((u) => esc(u.email)).join(", ")}</dd>
            <dt>Runtime</dt><dd>Node.js engine${S.ov?.uptime_s != null ? ` · up ${Math.floor(S.ov.uptime_s / 60)}m` : ""}</dd>
            <dt>Stream</dt><dd>${S.live ? "SSE connected" : "reconnecting"}</dd>
          </dl>
        </div>
      </div>

      <div class="card">
        <div class="card-head"><h3>Danger zone</h3><span class="sub">irreversible</span></div>
        <div class="card-body" style="display:flex;gap:8px;flex-wrap:wrap">
          <button class="btn btn-danger-ghost btn-sm" id="resetDemo">${icon("refresh", 12)} Regenerate demo data</button>
          <button class="btn btn-ghost btn-sm" id="logoutBtn">${icon("logout", 12)} Sign out</button>
        </div>
      </div>
    </div>

    <div style="display:grid;gap:14px">
      <div class="card">
        <div class="card-head"><h3>Kill switch</h3><span class="sub">${S.halted ? "engaged" : "armed"}</span></div>
        <div class="card-body">
          <p style="color:var(--muted);font-size:12.5px;margin:0 0 12px">Halt stops every running and queued execution at the engine, writes an audit event, and blocks new runs until resumed.</p>
          <button class="btn ${S.halted ? "btn-primary" : "btn-danger"} btn-sm" id="killBtn2" style="width:100%">
            ${icon(S.halted ? "play" : "alert", 13)} ${S.halted ? "Resume all executions" : "Halt all executions"}</button>
        </div>
      </div>
      <div class="card pad">
        <h3 style="margin:0 0 8px;font-size:13px">Keyboard</h3>
        <div class="pill-row" style="gap:8px">
          <span class="tag">⌘K palette</span><span class="tag">⌘S save graph</span>
          <span class="tag">Del remove node</span><span class="tag">Esc close</span>
        </div>
      </div>
      <div class="card pad">
        <h3 style="margin:0 0 8px;font-size:13px">Webhook trigger</h3>
        <div class="code">curl -X POST \\
  http://localhost:${location.port || 8787}/api/hooks/agent_onboarding \\
  -H 'content-type: application/json' \\
  -d '{"topic":"release 2.0"}'</div>
      </div>
    </div>
  </div>`;
  $("#saveLlm").onclick = async () => {
    const base_url = $("#llmBase").value.trim(), model = $("#llmModel").value.trim(), key = $("#llmKey").value.trim();
    try {
      await api("/api/settings", { method: "PATCH", body: { llm: { base_url, model }, ...(key ? { llm_key: key } : {}) } });
      toast("Model endpoint saved"); renderView();
    } catch (e) { toast(e.message, "err"); }
  };
  $("#resetDemo").onclick = () => {
    const m = modal({ title: "Regenerate demo data?", sub: "Runs, approvals and the audit chain are replaced. Connectors and workflows are kept.",
      body: `<div class="alert">This cannot be undone.</div>`,
      foot: `<button class="btn btn-ghost" data-close>Cancel</button><button class="btn btn-danger" id="resetGo">Regenerate</button>` });
    m.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => m.remove()));
    m.querySelector("#resetGo").onclick = async () => {
      await api("/api/system/reset-demo", { method: "POST" }); m.remove(); toast("Demo data regenerated"); renderView();
    };
  };
  $("#logoutBtn").onclick = logout;
  $("#killBtn2").onclick = killSwitch;
}

/* ------------------------------------------------------------- interactions */
async function killSwitch() {
  const halt = !S.halted;
  const m = modal({
    title: halt ? "Halt all executions?" : "Resume executions?",
    sub: halt ? "Every running and queued run stops at the engine. New runs are blocked." : "Halted runs are requeued from the step where they stopped.",
    body: halt ? `<div class="alert">${icon("alert", 14)}<div>This writes a kill-switch event to the audit chain.</div></div>` : "",
    foot: `<button class="btn btn-ghost" data-close>Cancel</button>
      <button class="btn ${halt ? "btn-danger" : "btn-primary"}" id="killGo">${halt ? "Halt everything" : "Resume"}</button>`,
  });
  m.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => m.remove()));
  m.querySelector("#killGo").onclick = async () => {
    try {
      const out = await api("/api/system/kill", { method: "POST", body: { action: halt ? "halt" : "resume" } });
      S.halted = halt; m.remove(); toast(`${halt ? "Halted" : "Resumed"} ${out.affected} run(s)`, halt ? "warn" : "ok");
      await loadOverviewQuiet(); renderShell(); renderTopbar(); renderStatusbar(); renderView();
    } catch (e) { toast(e.message, "err"); }
  };
}

function userMenu() {
  const ov = modal({
    title: S.user?.name || "Operator",
    sub: S.user?.email,
    body: `<dl class="kv"><dt>Role</dt><dd>${esc(S.user?.role)}</dd><dt>Engine</dt><dd>${S.halted ? "halted" : "operational"}</dd>
      <dt>Stream</dt><dd>${S.live ? "connected" : "offline"}</dd></dl>`,
    foot: `<button class="btn btn-ghost" data-close>Close</button><button class="btn btn-danger-ghost" id="umLogout">${icon("logout", 13)} Sign out</button>`,
  });
  ov.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => ov.remove()));
  ov.querySelector("#umLogout").onclick = logout;
}
async function logout() {
  await api("/api/auth/logout", { method: "POST" }).catch(() => {});
  S.user = null;
  if (window.__es) window.__es.close();
  $("#app").classList.remove("on");
  renderLogin();
}

function notificationsDrawer() {
  const ov = document.createElement("div");
  ov.className = "overlay";
  ov.innerHTML = `<aside class="drawer">
    <div class="drawer-head"><div><h3>Output &amp; notifications</h3><div class="sub">delivered by notify / publish steps</div></div>
      <button class="btn-icon" id="nx" style="margin-left:auto">${icon("x", 15)}</button></div>
    <div class="drawer-body" id="notifBody"><div class="empty">Loading…</div></div>
  </aside>`;
  ov.addEventListener("click", (e) => { if (e.target === ov) ov.remove(); });
  $("#overlays").appendChild(ov);
  $("#nx").onclick = () => ov.remove();
  api("/api/notifications").then((rows) => {
    $("#notifBody").innerHTML = rows.length ? rows.map((n) => `<div class="card" style="margin-bottom:9px;padding:12px">
      <div class="h" style="display:flex;gap:7px;align-items:center;color:var(--mint);font-size:10.5px;text-transform:uppercase;letter-spacing:.06em">
        ${icon("send", 11)} ${esc(n.kind)} · ${timeAgo(n.ts)}</div>
      <div style="font-weight:500;margin:6px 0 4px">${esc(n.title)}</div>
      <div style="color:var(--muted);font-size:12.5px;line-height:1.55">${esc(n.body)}</div>
      <div class="mono" style="font-size:10px;color:var(--dim);margin-top:6px">${esc(n.run_id)}</div></div>`).join("")
      : `<div class="empty"><b>Nothing delivered yet</b>Notify steps write here.</div>`;
  });
}

/* ---------------------------------------------------------------- palette */
let palIdx = 0;
function openPalette() {
  if ($("#pal")) return;
  const ov = document.createElement("div");
  ov.className = "overlay"; ov.id = "pal"; ov.style.alignItems = "flex-start";
  ov.innerHTML = `<div class="palette">
    <div class="palette-input">${icon("search", 16)}<input id="palQ" placeholder="Search pages, workflows, actions…" autofocus>
      <span class="kbd">Esc</span></div>
    <div class="palette-list" id="palList"></div></div>`;
  ov.addEventListener("click", (e) => { if (e.target === ov) closePalette(); });
  $("#overlays").appendChild(ov);
  const items = () => {
    const q = ($("#palQ").value || "").toLowerCase();
    const base = [
      ...NAV.flatMap((grp) => grp.items.map((it) => ({ label: it.label, group: grp.group, ic: it.ic, run: () => go(it.id) }))),
      ...S.workflows.map((w) => ({ label: w.name, group: "Workflow", ic: "workflow", run: () => openWorkflow(w.id) })),
      { label: "Run a workflow", group: "Action", ic: "play", run: runPicker },
      { label: S.halted ? "Resume all executions" : "Halt all executions", group: "Action", ic: "alert", run: killSwitch },
      { label: "Sign out", group: "Session", ic: "logout", run: logout },
    ];
    return base.filter((b) => (b.label + " " + b.group).toLowerCase().includes(q));
  };
  const paint = () => {
    const list = items(); palIdx = Math.min(palIdx, Math.max(0, list.length - 1));
    $("#palList").innerHTML = list.map((b, i) => `<button class="palette-item ${i === palIdx ? "on" : ""}" data-i="${i}">
      <span class="ig">${icon(b.ic, 12)}</span><span>${esc(b.label)}</span><span class="k">${esc(b.group)}</span></button>`).join("")
      || `<div class="empty">No matches</div>`;
    $$("#palList .palette-item").forEach((el) => (el.onclick = () => { $("#pal").remove(); (items()[Number(el.dataset.i)] || {}).run?.(); }));
    ov._items = list;
  };
  $("#palQ").oninput = () => { palIdx = 0; paint(); };
  $("#palQ").onkeydown = (e) => {
    const list = items();
    if (e.key === "ArrowDown") { palIdx = Math.min(list.length - 1, palIdx + 1); paint(); e.preventDefault(); }
    if (e.key === "ArrowUp") { palIdx = Math.max(0, palIdx - 1); paint(); e.preventDefault(); }
    if (e.key === "Enter") { const it = list[palIdx]; if (it) { $("#pal").remove(); it.run(); } }
  };
  paint();
  setTimeout(() => $("#palQ")?.focus(), 30);
}
function closePalette() { $("#pal")?.remove(); }
function shortcuts() {
  modal({ title: "Keyboard shortcuts", sub: "Everything is reachable without the mouse.",
    body: `<dl class="kv"><dt>⌘K / Ctrl K</dt><dd>Command palette</dd><dt>⌘S</dt><dd>Save workflow graph</dd>
      <dt>Del</dt><dd>Remove selected node</dd><dt>Esc</dt><dd>Close overlay</dd>
      <dt>Drag</dt><dd>Pan the canvas / move a node</dd><dt>Port drag</dt><dd>Connect two nodes</dd></dl>`,
    foot: `<button class="btn btn-primary" data-close>Got it</button>` })
    .querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => $("#overlays").lastChild.remove()));
}

/* ------------------------------------------------------------------- mods */
function newWorkflowModal() {
  const m = modal({ title: "New workflow", sub: "Starts with a trigger node you can wire up.",
    body: `<div class="field"><label>Name</label><input id="nwName" placeholder="Quarterly launch brief"></div>
      <div class="field"><label>Description</label><input id="nwDesc" placeholder="What this loop does"></div>
      <div class="field"><label>Trigger</label><select id="nwMode"><option value="manual">Manual</option><option value="webhook">Webhook</option><option value="schedule">Schedule</option></select></div>`,
    foot: `<button class="btn btn-ghost" data-close>Cancel</button><button class="btn btn-primary" id="nwGo">Create</button>` });
  m.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => m.remove()));
  m.querySelector("#nwGo").onclick = async () => {
    const name = m.querySelector("#nwName").value.trim() || "Untitled workflow";
    const mode = m.querySelector("#nwMode").value;
    try {
      const wf = await api("/api/workflows", { method: "POST", body: {
        name, description: m.querySelector("#nwDesc").value,
        graph: { nodes: [{ id: "trigger", type: "trigger", label: mode === "schedule" ? "Schedule" : mode === "webhook" ? "Webhook intake" : "Manual trigger",
          x: 140, y: 200, config: { mode } }], edges: [] },
      } });
      m.remove(); toast("Workflow created");
      S.sel = null; S.run = null;
      S.workflows = await api("/api/workflows");
      openWorkflow(wf.id);
    } catch (e) { toast(e.message, "err"); }
  };
}

function apiContract(wf) {
  const graph = S.graph;
  modal({ title: "Workflow contract", sub: wf.name + " · " + wf.key,
    body: `<div class="code">${syntax(JSON.stringify({
      run: `POST /api/workflows/${wf.id}/run`,
      webhook: `POST /api/hooks/${wf.key}`,
      graph: { nodes: graph.nodes.map((n) => ({ id: n.id, type: n.type, config: n.config })), edges: graph.edges },
    }, null, 2))}</div>`,
    foot: `<button class="btn btn-primary" data-close>Close</button>` })
    .querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => $("#overlays").lastChild.remove()));
}

/* --------------------------------------------------------------- live feed */
function pushFeed(html, kind = "a") {
  S.feed.unshift({ html, kind, ts: new Date().toLocaleTimeString("en-GB", { hour12: false }) });
  S.feed = S.feed.slice(0, 40);
  if (S.route === "dashboard") renderFeedBox();
}

function connectSSE() {
  if (!("EventSource" in window)) return;
  const es = new EventSource("/api/stream");
  window.__es = es;
  es.addEventListener("hello", (e) => { S.live = true; try { const d = JSON.parse(e.data); S.halted = !!d.halted; } catch {} renderShell(); renderTopbar(); renderStatusbar(); });
  es.onopen = () => { S.live = true; };
  es.onerror = () => { S.live = false; renderTopbar(); renderStatusbar(); };
  const on = (name, fn) => es.addEventListener(name, (e) => { try { fn(JSON.parse(e.data)); } catch {} });

  on("run", (r) => {
    if (!r || !r.id) return;
    if (r.status === "queued") pushFeed(`<b>Run queued</b> · ${esc(r.workflow_name || "")}`);
    if (r.status === "succeeded") pushFeed(`<b>Run completed</b> · ${esc(r.workflow_name || "")}`);
    if (r.status === "failed") pushFeed(`<b>Run failed</b> · ${esc(r.error || "")}`, "e");
    if (r.status === "halted") pushFeed(`<b>Run halted</b> · kill switch`, "e");
    if (S.run && r.id === S.run.id) refreshRunPanel();
    scheduleOverview();
    if (S.route === "runs") debounceView();
  });
  on("step", (s) => {
    if (s.status === "running") pushFeed(`<b>${esc(s.label)}</b> started · ${esc(s.node_type)}`, "b");
    if (s.status === "done") pushFeed(`<b>${esc(s.label)}</b> done · ${dur(s.duration_ms)}`);
    if (s.status === "waiting") pushFeed(`<b>${esc(s.label)}</b> waiting for a human`, "b");
    if (s.status === "failed") pushFeed(`<b>${esc(s.label)}</b> failed`, "e");
    if (S.run && s.run_id === S.run.id) { refreshRunPanel(); }
    if (S.route === "studio" && S.graph) paintCanvas();
  });
  on("approval", (a) => {
    if (a.status === "pending") pushFeed(`<b>Approval requested</b> · ${esc(a.title)}`, "b");
    if (S.route === "approvals") debounceView();
    scheduleOverview();
  });
  on("notification", (n) => toast(n.body?.slice(0, 120) || "Output delivered"));
  on("system", (s) => { S.halted = !!s.halted; toast(s.halted ? "Kill switch engaged" : "Executions resumed", s.halted ? "warn" : "ok"); renderShell(); renderTopbar(); scheduleOverview(); });
  on("audit", (a) => pushFeed(`<b>${esc(a.event)}</b> · ${esc(a.detail)}`));
}

let overviewTimer = null;
function scheduleOverview() {
  clearTimeout(overviewTimer);
  overviewTimer = setTimeout(() => loadOverviewQuiet(), 900);
}
async function loadOverviewQuiet() {
  try {
    S.ov = await api("/api/overview");
    S.halted = !!S.ov.kpi.halted;
    renderShell(); renderTopbar(); renderStatusbar();
    if (S.route === "dashboard") renderView();
  } catch {}
}
let viewTimer = null;
function debounceView() { clearTimeout(viewTimer); viewTimer = setTimeout(() => renderView(), 500); }

/* ------------------------------------------------------------------- boot */
async function boot() {
  $("#login").innerHTML = "";
  S.feed = [];
  try { S.ov = await api("/api/overview"); S.halted = !!S.ov.kpi.halted; } catch {}
  S.workflows = await api("/api/workflows").catch(() => []);
  const hash = (location.hash || "#dashboard").slice(1);
  S.route = ROUTE_META[hash] ? hash : "dashboard";
  renderShell(); renderTopbar(); renderStatusbar(); renderView();
  connectSSE();
  if (!window.__keys) {
    window.__keys = true;
    document.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") { e.preventDefault(); if (S.route === "studio") saveGraph(true); }
    });
  }
}

async function main() {
  try {
    const me = await api("/api/me");
    S.user = me; await boot();
  } catch { renderLogin(); }
}
main();

// temp-connection painter hook
document.addEventListener("pointermove", () => {}, { passive: true });