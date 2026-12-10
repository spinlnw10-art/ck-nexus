#!/usr/bin/env node
/**
 * CK-NEXUS v2 — control plane + real execution engine
 * Zero external dependencies. Node >= 22 (node:sqlite).
 *
 *   node server.mjs            -> http://localhost:8787
 *   PORT=9000 node server.mjs
 */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { DatabaseSync } from "node:sqlite";
import { fileURLToPath } from "node:url";
import {
  csvCell,
  cookieSecureAttribute,
  startScheduledWorkflows,
  tokenEquals,
  assertPublicHttpUrl,
} from "./lib/security-utils.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PORT = Number(process.env.PORT || 8787);
// Managed hosts inject PORT and expect a public bind; local runs stay on loopback.
const HOST = process.env.HOST || (process.env.PORT ? "0.0.0.0" : "127.0.0.1");
// Demo mode is opt-in only. A public host must never default to the seeded
// demo owner account, so an unset or unknown value means demo mode is off.
const DEMO_MODE = process.env.CKNEXUS_DEMO === "1";
// Shared hosting (Hostinger web/cloud apps) suspends the process between requests,
// so the in-process scheduler must be off there and driven by an external cron hit.
const INPROC_SCHEDULER = process.env.CKNEXUS_SCHEDULER !== "0";
const CRON_TOKEN = process.env.CKNEXUS_CRON_TOKEN || "";
const DB_PATH = process.env.CKNEXUS_DB || path.join(__dirname, "ck-nexus.db");
const PUBLIC_DIR = path.join(__dirname, "public");
const STARTED_AT = Date.now();

/* ------------------------------------------------------------------ utils */
const uid = (p = "id") => p + "_" + crypto.randomBytes(8).toString("hex");
const nowISO = () => new Date().toISOString();
const sha256 = (s) => crypto.createHash("sha256").update(s).digest("hex");
const clamp = (n, a, b) => Math.max(a, Math.min(b, n));
const safeJSON = (s, f = null) => { try { return JSON.parse(s); } catch { return f; } };
const trunc = (v, n = 4000) => {
  const s = typeof v === "string" ? v : JSON.stringify(v ?? null);
  return s && s.length > n ? s.slice(0, n) + "…[truncated]" : s;
};

/* --------------------------------------------------------------- database */
let db;
let PERSIST = true;
try {
  db = new DatabaseSync(DB_PATH);
  db.exec("PRAGMA journal_mode = WAL;");
} catch (e) {
  // Some network filesystems (S3/FUSE mounts) do not support SQLite locking.
  // Fall back to an in-memory database so the plane still runs; data lasts for the process only.
  console.warn(`[ck-nexus] file database unavailable (${e.message}) — running in-memory.`);
  db = new DatabaseSync(":memory:");
  PERSIST = false;
}
db.exec(`
CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY, email TEXT UNIQUE, name TEXT, role TEXT,
  pass_hash TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sessions(
  token TEXT PRIMARY KEY, user_id TEXT, expires_at TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS agents(
  id TEXT PRIMARY KEY, name TEXT, dept TEXT, model TEXT, status TEXT,
  quota INTEGER DEFAULT 0, used INTEGER DEFAULT 0, task TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS workflows(
  id TEXT PRIMARY KEY, key TEXT UNIQUE, name TEXT, description TEXT,
  graph TEXT, enabled INTEGER DEFAULT 1, schedule_minutes INTEGER DEFAULT 0,
  last_run_at TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS runs(
  id TEXT PRIMARY KEY, workflow_id TEXT, workflow_name TEXT, trigger TEXT,
  status TEXT, started_at TEXT, finished_at TEXT, ctx TEXT, error TEXT,
  by TEXT, tokens INTEGER DEFAULT 0, cost REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS steps(
  id TEXT PRIMARY KEY, run_id TEXT, node_id TEXT, node_type TEXT, label TEXT,
  status TEXT, input TEXT, output TEXT, started_at TEXT, finished_at TEXT,
  duration_ms INTEGER DEFAULT 0, seq INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS approvals(
  id TEXT PRIMARY KEY, run_id TEXT, node_id TEXT, title TEXT, risk TEXT,
  impact TEXT, ask TEXT, payload TEXT, status TEXT, decided_by TEXT,
  comment TEXT, created_at TEXT, decided_at TEXT);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, event TEXT,
  detail TEXT, type TEXT, hash TEXT, prev_hash TEXT);
CREATE TABLE IF NOT EXISTS connectors(
  id TEXT PRIMARY KEY, name TEXT, kind TEXT, base_url TEXT, method TEXT DEFAULT 'GET',
  auth_header TEXT, enabled INTEGER DEFAULT 1, last_status TEXT, last_ms INTEGER,
  last_checked TEXT, calls INTEGER DEFAULT 0, failures INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS notifications(
  id TEXT PRIMARY KEY, ts TEXT, run_id TEXT, title TEXT, body TEXT, kind TEXT);
CREATE INDEX IF NOT EXISTS idx_steps_run ON steps(run_id, seq);
CREATE INDEX IF NOT EXISTS idx_runs_wf ON runs(workflow_id, started_at);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit(ts);
`);

const q = {
  get: (sql, ...a) => db.prepare(sql).get(...a),
  all: (sql, ...a) => db.prepare(sql).all(...a),
  run: (sql, ...a) => db.prepare(sql).run(...a),
};

/* ---------------------------------------------------------------- helpers */
function hashPassword(pw, salt = crypto.randomBytes(16).toString("hex")) {
  const h = crypto.pbkdf2Sync(pw, salt, 120000, 32, "sha256").toString("hex");
  return `pbkdf2$${salt}$${h}`;
}
function checkPassword(pw, stored) {
  if (!stored) return false;
  const [alg, salt, h] = String(stored).split("$");
  if (alg !== "pbkdf2") return false;
  const calc = crypto.pbkdf2Sync(pw, salt, 120000, 32, "sha256").toString("hex");
  return crypto.timingSafeEqual(Buffer.from(calc), Buffer.from(h));
}
const getSetting = (k, d = null) => {
  const r = q.get("SELECT value FROM settings WHERE key=?", k);
  if (!r) return d;
  return safeJSON(r.value, r.value);
};
const setSetting = (k, v) =>
  q.run("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", k, JSON.stringify(v));

/* ------------------------------------------------------------- audit chain */
function audit(actor, event, detail, type = "action") {
  const prev = q.get("SELECT hash FROM audit ORDER BY id DESC LIMIT 1");
  const prevHash = prev ? prev.hash : "GENESIS";
  const ts = nowISO();
  const hash = sha256(prevHash + ts + actor + event + detail);
  q.run("INSERT INTO audit(ts,actor,event,detail,type,hash,prev_hash) VALUES(?,?,?,?,?,?,?)",
    ts, actor, event, detail, type, hash, prevHash);
  broadcast("audit", { ts, actor, event, detail, type, hash });
  return hash;
}
function verifyChain() {
  const rows = q.all("SELECT * FROM audit ORDER BY id ASC");
  let prev = "GENESIS";
  for (const r of rows) {
    const h = sha256(prev + r.ts + r.actor + r.event + r.detail);
    if (h !== r.hash || r.prev_hash !== prev) {
      return { valid: false, brokenAt: r.id, total: rows.length, checkedAt: nowISO() };
    }
    prev = r.hash;
  }
  return { valid: true, total: rows.length, rootHash: prev, checkedAt: nowISO() };
}

/* --------------------------------------------------------------- SSE bus */
const clients = new Set();
function broadcast(type, data) {
  const payload = `event: ${type}\ndata: ${JSON.stringify(data)}\n\n`;
  for (const res of clients) { try { res.write(payload); } catch { clients.delete(res); } }
}
setInterval(() => {
  for (const res of clients) { try { res.write(": ping\n\n"); } catch { clients.delete(res); } }
}, 20000).unref();

/* ---------------------------------------------------------------- runtime */
const engine = {
  running: new Set(),
  haltedRuns: new Set(),
  isHalted: () => !!getSetting("system.halted", false),
  queue: [],
};

/* --------------------------------------------------------------- seed data */
const NODE_LIB = ["trigger", "agent", "tool", "approval", "condition", "delay", "notify", "publish", "transform"];

function seed() {
  if (!q.get("SELECT id FROM users LIMIT 1")) {
    // Never ship a known password to a public host: take the first admin from
    // the environment. Fall back to the demo account only in demo mode.
    const adminEmail = (process.env.CKNEXUS_ADMIN_EMAIL || "").trim().toLowerCase();
    const adminPass = process.env.CKNEXUS_ADMIN_PASSWORD || "";
    let email = adminEmail || "demo@cknexus.ai";
    let pass = adminPass || "demo1234";
    let role = "owner";
    if (!adminEmail || !adminPass) {
      if (!DEMO_MODE) {
        const generated = crypto.randomBytes(12).toString("base64url");
        email = "admin@localhost";
        pass = generated;
        console.warn(`\n  [ck-nexus] DEMO_MODE=0 and no CKNEXUS_ADMIN_* set.`);
        console.warn(`  [ck-nexus] Created admin@localhost with password: ${generated}`);
        console.warn(`  [ck-nexus] Log in and change it, or set CKNEXUS_ADMIN_EMAIL / CKNEXUS_ADMIN_PASSWORD.\n`);
      }
    }
    q.run("INSERT INTO users(id,email,name,role,pass_hash,created_at) VALUES(?,?,?,?,?,?)",
      uid("usr"), email, email.split("@")[0], role, hashPassword(pass), nowISO());
  }
  if (!q.get("SELECT id FROM agents LIMIT 1")) {
    const agents = [
      ["Research Agent", "Strategy", "ck-nexus-research-v2", "idle", 4200000, 812340, "Scan competitor releases"],
      ["Content Writer", "Marketing", "ck-nexus-writer-v2", "working", 2600000, 1210450, "Draft onboarding announcement"],
      ["Ops Analyst", "Operations", "ops-analyst-l1", "idle", 1800000, 402110, "Nightly pipeline reconciliation"],
      ["Finance Agent", "Finance", "fin-audit-l2", "paused", 900000, 640220, "Invoice anomaly triage"],
    ];
    for (const a of agents) {
      q.run("INSERT INTO agents(id,name,dept,model,status,quota,used,task,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        uid("agt"), ...a, nowISO());
    }
  }
  if (!q.get("SELECT id FROM connectors LIMIT 1")) {
    const rows = [
      ["GitHub", "http", "https://api.github.com/zen", "GET", "", 1],
      ["Echo (internal tool)", "http", "/api/echo", "POST", "", 1],
      ["Slack — #ops-alerts", "webhook", "", "POST", "x-slack-secret", 0],
      ["LINE — Notify", "webhook", "", "POST", "Authorization", 0],
      ["HubSpot CRM", "http", "https://api.hubapi.com/crm/v3/objects/contacts?limit=1", "GET", "Authorization", 0],
    ];
    for (const r of rows) {
      q.run("INSERT INTO connectors(id,name,kind,base_url,method,auth_header,enabled) VALUES(?,?,?,?,?,?,?)", uid("cnx"), ...r);
    }
  }
  if (!q.get("SELECT id FROM workflows LIMIT 1")) seedWorkflows();
  seedHistory();
  if (!q.get("SELECT id FROM audit LIMIT 1")) {
    audit("system", "system.boot", "CK-NEXUS control plane initialised");
    audit("demo@cknexus.ai", "policy.updated", "PII redaction policy v3 enabled");
    audit("system", "connector.health", "GitHub connector reachable");
  }
  if (!DEMO_MODE) {
    const weak = q.get("SELECT email FROM users WHERE email='demo@cknexus.ai'");
    if (weak) console.warn("  [ck-nexus] demo@cknexus.ai exists with the default password — delete or rotate it before exposing this host.");
  }
  // H1 fix: preserve persisted HALT state across startup
  const existingKillSwitch = getSetting("system.kill_switch", null);
  const existingHalted = getSetting("system.halted", null);
  if (existingKillSwitch === null) setSetting("system.kill_switch", false);
  if (existingHalted === null) setSetting("system.halted", false);
  setSetting("llm.endpoint", getSetting("llm.endpoint", { base_url: "", model: "", has_key: false }));
}


function seedHistory() {
  if (q.get("SELECT id FROM runs LIMIT 1")) return;
  const wfs = q.all("SELECT * FROM workflows");
  if (!wfs.length) return;
  const agents = q.all("SELECT * FROM agents");
  const topics = ["AI control planes", "onboarding revamp", "Q4 pricing page", "incident postmortem", "vendor security review", "release 2.0 notes", "support macros", "pipeline reconciliation"];
  const statuses = ["succeeded", "succeeded", "succeeded", "failed", "succeeded", "rejected", "succeeded", "succeeded", "waiting_approval"];
  const now = Date.now();
  for (let i = 17; i >= 0; i--) {
    const wf = wfs[i % wfs.length];
    const started = new Date(now - i * 15.5 * 3600 * 1000 - Math.random() * 3600 * 1000);
    const status = statuses[i % statuses.length];
    const tokens = 420 + Math.floor(Math.random() * 1800);
    const cost = +(tokens * 0.000004).toFixed(4);
    const runId = uid("run");
    const finished = status === "waiting_approval" ? null : new Date(started.getTime() + 4000e3 * 0 + 9000 + Math.random() * 9000).toISOString();
    const input = { topic: topics[i % topics.length], invoice: "INV-" + (2000 + i), amount: i % 3 === 0 ? 88000 : 24000 };
    const ctx = { input, vars: {}, nodes: {}, trigger: { kind: i % 4 === 0 ? "webhook" : "manual", at: started.toISOString() } };
    const graph = graphOf(wf);
    const chain = [];
    let cur = graph.nodes.find((n) => n.type === "trigger") || graph.nodes[0];
    let guard = 0;
    while (cur && guard++ < 12) {
      chain.push(cur);
      const outs = graph.edges.filter((e) => e.from === cur.id);
      const nx = outs.length ? graph.nodes.find((n) => n.id === outs[0].to) : null;
      if (!nx) break;
      cur = nx;
      if (status === "failed" && cur.type === "tool") { chain.push(cur); break; }
    }
    q.run("INSERT INTO runs(id,workflow_id,workflow_name,trigger,status,started_at,finished_at,ctx,error,by,tokens,cost) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
      runId, wf.id, wf.name, i % 4 === 0 ? "webhook" : "manual", status, started.toISOString(), finished,
      JSON.stringify(ctx), status === "failed" ? "Tool returned HTTP 503" : status === "rejected" ? "Rejected by ops.lead@cknexus.ai" : null,
      i % 4 === 0 ? "webhook" : "demo@cknexus.ai", tokens, cost);
    let seq = 0;
    for (const node of chain) {
      seq++;
      let st = "done", out = {};
      if (node.type === "trigger") out = { fired: true, kind: node.config?.mode || "manual", input, at: started.toISOString() };
      else if (node.type === "agent") {
        const agent = agents.find((a) => a.name === node.config?.agent) || agents[0];
        out = { agent: agent?.name, summary: `${agent?.name || "Agent"} produced a brief for "${input.topic}" with grounded upstream data.`, confidence: 0.86, engine: "local-composer", model: "ck-nexus-local", tokens: Math.round(tokens / chain.filter((c) => c.type === "agent").length || tokens), cost: +(tokens * 0.000004).toFixed(4) };
      } else if (node.type === "tool") {
        if (status === "failed") { st = "failed"; out = { error: "Tool returned HTTP 503", status: 503, ms: 812 }; }
        else out = { status: 200, ok: true, ms: 140 + Math.floor(Math.random() * 260), url: node.config?.url, body_preview: '{"echo":{"ok":true}}' };
      } else if (node.type === "condition") out = { expr: node.config?.expr, truthy: i % 3 === 0, evaluated: String(i % 3 === 0) };
      else if (node.type === "approval") {
        if (status === "waiting_approval") {
          st = "waiting";
          const apId = uid("apr");
          q.run("INSERT INTO approvals(id,run_id,node_id,title,risk,impact,ask,payload,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            apId, runId, node.id, node.label, node.config?.risk || "medium", node.config?.impact || "", node.config?.ask || "Approve this step?",
            JSON.stringify({ summary: `Research brief for ${input.topic} is ready for review.`, confidence: 0.87, upstream: chain.slice(0, -1).map((c) => c.id) }), "pending", started.toISOString());
          q.run("INSERT INTO steps(id,run_id,node_id,node_type,label,status,input,output,started_at,finished_at,duration_ms,seq) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            uid("stp"), runId, node.id, node.type, node.label, "waiting", "{}", JSON.stringify({ approval_id: apId }), started.toISOString(), started.toISOString(), 40, seq);
          break;
        }
        if (status === "rejected") {
          st = "failed"; out = { error: "Rejected by operator" };
          const apId = uid("apr");
          q.run("INSERT INTO approvals(id,run_id,node_id,title,risk,impact,ask,payload,status,decided_by,comment,created_at,decided_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            apId, runId, node.id, node.label, "high", node.config?.impact || "", node.config?.ask || "", "{}", "rejected", "ops.lead@cknexus.ai", "Numbers did not reconcile with the invoice.", started.toISOString(), finished);
        } else out = { approved: true, by: "ops.lead@cknexus.ai" };
      } else if (node.type === "notify" || node.type === "publish") {
        out = { delivered_to: "in-app", message: `${wf.name}: delivery for ${input.topic}` };
        const nid = uid("ntf");
        q.run("INSERT INTO notifications(id,ts,run_id,title,body,kind) VALUES(?,?,?,?,?,?)", nid, finished, runId, `${wf.name} · ${node.label}`, out.message, node.type);
      } else out = { skipped: true };
      ctx.nodes[node.id] = out;
      const duration = 120 + Math.floor(Math.random() * 900);
      q.run("INSERT INTO steps(id,run_id,node_id,node_type,label,status,input,output,started_at,finished_at,duration_ms,seq) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        uid("stp"), runId, node.id, node.type, node.label, st, JSON.stringify({ config: node.config || {} }), JSON.stringify(out),
        new Date(started.getTime() + seq * 1200).toISOString(), new Date(started.getTime() + seq * 1200 + duration).toISOString(), duration, seq);
      if (st === "failed") break;
      if (status === "rejected" && node.type === "approval") break;
    }
    q.run("UPDATE runs SET ctx=? WHERE id=?", JSON.stringify(ctx), runId);
    if (["succeeded", "failed", "rejected", "waiting_approval"].includes(status)) {
      audit(status === "succeeded" ? "system" : "system",
        status === "succeeded" ? "run.succeeded" : status === "failed" ? "run.failed" : status === "rejected" ? "approval.rejected" : "approval.requested",
        `${wf.name} · ${input.topic} · ${tokens} tokens`,
        status === "succeeded" ? "action" : status === "waiting_approval" ? "approval" : "error");
    }
  }
  // a couple of delivered outputs on the dashboard
  audit("system", "history.seeded", "18 historical executions loaded for the demo workspace");
}

function seedWorkflows() {
  const wf1 = {
    name: "Agent Onboarding",
    key: "agent_onboarding",
    description: "Daily research → manager gate → publish. End-to-end with a real HTTP tool call.",
    schedule_minutes: 0,
    graph: {
      nodes: [
        { id: "trigger", type: "trigger", label: "Daily 09:00", x: 80, y: 150, config: { mode: "daily", at: "09:00" } },
        { id: "research", type: "agent", label: "Research Agent", x: 340, y: 130, config: { agent: "Research Agent", prompt: "Summarise what changed for {{input.topic}}. Output a 2-sentence brief.", confidence: 0.87 } },
        { id: "websearch", type: "tool", label: "Tool: Web Search", x: 340, y: 320, config: { method: "POST", url: "/api/echo", body: '{"topic":"{{input.topic}}","source":"web-search"}' } },
        { id: "gate", type: "approval", label: "Approval Gate — Manager", x: 620, y: 150, config: { risk: "medium", impact: "Publishes externally to LINE OA", ask: "Approve the research brief before publishing?" } },
        { id: "writer", type: "agent", label: "Content Writer", x: 900, y: 150, config: { agent: "Content Writer", prompt: "Turn this brief into a 3-line announcement: {{nodes.research.summary}}", confidence: 0.92 } },
        { id: "publish", type: "notify", label: "Publish to LINE", x: 900, y: 350, config: { channel: "inapp", message: "{{nodes.writer.summary}}" } },
      ],
      edges: [
        { id: "e1", from: "trigger", to: "research" },
        { id: "e2", from: "research", to: "gate" },
        { id: "e3", from: "websearch", to: "gate" },
        { id: "e4", from: "gate", to: "writer" },
        { id: "e5", from: "writer", to: "publish" },
      ],
    },
  };
  const wf2 = {
    name: "Invoice Triage",
    key: "invoice_triage",
    description: "Real HTTP lookup, amount condition, human gate for high value, then notify.",
    schedule_minutes: 0,
    graph: {
      nodes: [
        { id: "trigger", type: "trigger", label: "Webhook intake", x: 80, y: 170, config: { mode: "webhook" } },
        { id: "lookup", type: "tool", label: "Fetch invoice", x: 330, y: 170, config: { method: "POST", url: "/api/echo", body: '{"invoice":"{{input.invoice}}","amount":"{{input.amount}}"}' } },
        { id: "risk", type: "agent", label: "Finance Agent", x: 580, y: 170, config: { agent: "Finance Agent", prompt: "Assess risk of invoice {{input.invoice}} for {{input.amount}} THB.", confidence: 0.78 } },
        { id: "gate", type: "condition", label: "Amount > 50,000?", x: 820, y: 170, config: { expr: "{{input.amount}} > 50000" } },
        { id: "approve", type: "approval", label: "CFO approval", x: 1060, y: 70, config: { risk: "high", impact: "Releases payment above 50k THB", ask: "Approve payment for this invoice?" } },
        { id: "auto", type: "notify", label: "Auto-approve notify", x: 1060, y: 280, config: { channel: "inapp", message: "Auto-approved {{input.invoice}} ({{input.amount}} THB)" } },
      ],
      edges: [
        { id: "e1", from: "trigger", to: "lookup" },
        { id: "e2", from: "lookup", to: "risk" },
        { id: "e3", from: "risk", to: "gate" },
        { id: "e4", from: "gate", to: "approve", when: "true" },
        { id: "e5", from: "gate", to: "auto", when: "false" },
      ],
    },
  };
  for (const w of [wf1, wf2]) {
    q.run("INSERT INTO workflows(id,key,name,description,graph,enabled,schedule_minutes,created_at,updated_at) VALUES(?,?,?,?,?,1,?,?,?)",
      uid("wf"), w.key, w.name, w.description, JSON.stringify(w.graph), w.schedule_minutes, nowISO(), nowISO());
  }
}

/* ----------------------------------------------------------- template eval */
const BLOCKED_PATH_KEYS = new Set(["__proto__", "constructor", "prototype"]);
function lookup(ctx, expr) {
  const parts = String(expr).trim().replace(/^\[|\]$/g, "").split(".");
  let cur = ctx;
  for (const p of parts) {
    if (cur == null || typeof cur !== "object") return undefined;
    // Own properties only: a template cannot walk into Object.prototype.
    if (BLOCKED_PATH_KEYS.has(p) || !Object.hasOwn(cur, p)) return undefined;
    cur = cur[p];
  }
  return cur;
}
function render(tpl, ctx) {
  if (typeof tpl !== "string") return tpl;
  const whole = tpl.match(/^\{\{\s*([^}]+?)\s*\}\}$/);
  if (whole) {
    const v = lookup(ctx, whole[1]);
    return v === undefined ? "" : v;
  }
  return tpl.replace(/\{\{\s*([^}]+?)\s*\}\}/g, (_, k) => {
    const v = lookup(ctx, k);
    if (v === undefined) return "";
    return typeof v === "object" ? JSON.stringify(v) : String(v);
  });
}
const UNRESOLVED = Symbol("unresolved");
function operandNumber(v) {
  if (typeof v === "number") return Number.isFinite(v) ? v : NaN;
  if (typeof v !== "string") return NaN;
  const s = v.trim().replace(/\s+/g, "");
  const normalized = /^-?\d{1,3}(,\d{3})+(\.\d+)?$/.test(s) ? s.replace(/,/g, "") : s;
  if (!/^-?\d+(\.\d+)?$/.test(normalized)) return NaN;
  return Number(normalized);
}
function operandValue(raw, ctx, allowLiteral) {
  // Literals compare as literals: "78000 > 50000" must be a numeric compare.
  // On the left side a bare word is a context path; when that path is missing
  // it stays unresolved so the condition fails closed. On the right side a
  // bare word that is not a path is the literal the caller wrote ("status == new").
  const text = String(raw).trim();
  if (text.includes("{{")) {
    const rendered = render(text, ctx);
    return rendered === "" || rendered === undefined ? UNRESOLVED : rendered;
  }
  if (/^["'].*["']$/.test(text)) return text.slice(1, -1);
  if (/^-?\d+(,\d{3})*(\.\d+)?$/.test(text)) return operandNumber(text);
  if (/^(true|false)$/i.test(text)) return text.toLowerCase() === "true";
  const v = lookup(ctx, text);
  if (v !== undefined) return v;
  return allowLiteral ? text : UNRESOLVED;
}
function evalCondition(expr, ctx) {
  // Tiny, safe expression evaluator: no eval(). Supports && || comparisons and contains.
  const ors = String(expr).split("||");
  return ors.some((orPart) =>
    orPart.split("&&").every((part) => {
      const m = part.match(/^\s*(.+?)\s*(>=|<=|==|!=|>|<|contains)\s*(.+?)\s*$/);
      if (!m) {
        const v = operandValue(part, ctx, false);
        if (v === UNRESOLVED) return false;
        return !(v === false || v === "false" || v == null || v === 0 || v === "");
      }
      const left = operandValue(m[1], ctx, false);
      const rightRaw = operandValue(m[3], ctx, true);
      if (left === UNRESOLVED || rightRaw === UNRESOLVED) return false;
      const right = String(rightRaw);
      const ln = operandNumber(left), rn = operandNumber(right);
      const bothNum = !Number.isNaN(ln) && !Number.isNaN(rn);
      switch (m[2]) {
        case ">": return bothNum ? ln > rn : String(left) > right;
        case "<": return bothNum ? ln < rn : String(left) < right;
        case ">=": return bothNum ? ln >= rn : String(left) >= right;
        case "<=": return bothNum ? ln <= rn : String(left) <= right;
        case "==": return bothNum ? ln === rn : String(left) === right;
        case "!=": return bothNum ? ln !== rn : String(left) !== right;
        case "contains": return String(left).toLowerCase().includes(right.toLowerCase());
        default: return false;
      }
    })
  );
}

/* --------------------------------------------------------------- LLM call */
async function callLLM({ system, prompt }) {
  const cfg = getSetting("llm.endpoint", {}) || {};
  const key = process.env.CKNEXUS_LLM_KEY || (cfg.api_key || "");
  if (!cfg.base_url || !key) return null;
  const url = cfg.base_url.replace(/\/$/, "") + "/chat/completions";
  const r = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json", authorization: `Bearer ${key}` },
    body: JSON.stringify({
      model: cfg.model || "gpt-4o-mini",
      messages: [{ role: "system", content: system }, { role: "user", content: prompt }],
      temperature: 0.3,
    }),
    signal: AbortSignal.timeout(60000),
  });
  if (!r.ok) throw new Error(`LLM ${r.status}: ${trunc(await r.text(), 300)}`);
  const j = await r.json();
  return {
    text: j.choices?.[0]?.message?.content || "",
    tokens: j.usage?.total_tokens || 0,
    model: j.model || cfg.model,
  };
}

/* --------------------------------------------------------------- execution */
function getWorkflow(idOrKey) {
  return q.get("SELECT * FROM workflows WHERE id=? OR key=?", idOrKey, idOrKey);
}
function graphOf(wf) { return safeJSON(wf.graph, { nodes: [], edges: [] }); }
function nextNode(graph, nodeId, branch) {
  const outs = graph.edges.filter((e) => e.from === nodeId);
  if (!outs.length) return null;
  const chosen = outs.find((e) => (e.when || "always") === String(branch)) ||
    outs.find((e) => !e.when) || outs[0];
  return graph.nodes.find((n) => n.id === chosen.to) || null;
}

function createRun(wf, trigger, input, by) {
  const id = uid("run");
  const ctx = { input: input || {}, vars: {}, nodes: {}, trigger: { kind: trigger, at: nowISO() } };
  q.run("INSERT INTO runs(id,workflow_id,workflow_name,trigger,status,started_at,ctx,by) VALUES(?,?,?,?,?,?,?,?)",
    id, wf.id, wf.name, trigger, "queued", nowISO(), JSON.stringify(ctx), by || "system");
  q.run("UPDATE workflows SET last_run_at=? WHERE id=?", nowISO(), wf.id);
  broadcast("run", { id, workflow_id: wf.id, workflow_name: wf.name, status: "queued", trigger, started_at: nowISO() });
  audit(by || "system", "run.started", `${wf.name} via ${trigger}`, "action");
  return id;
}

async function startRun(wf, trigger, input, by) {
  if (engine.isHalted()) {
    const id = uid("run");
    q.run("INSERT INTO runs(id,workflow_id,workflow_name,trigger,status,started_at,ctx,error,by) VALUES(?,?,?,?,?,?,?,?,?)",
      id, wf.id, wf.name, trigger, "blocked", nowISO(), JSON.stringify({ input }), "Kill switch engaged", by || "system");
    broadcast("run", { id, status: "blocked", workflow_name: wf.name });
    return id;
  }
  const runId = createRun(wf, trigger, input, by);
  execute(runId).catch((e) => console.error("run error", e));
  return runId;
}

function reachable(graph, roots, blocked) {
  const seen = new Set();
  const queue = [...roots];
  const order = [];
  while (queue.length) {
    const id = queue.shift();
    if (seen.has(id)) continue;
    seen.add(id);
    order.push(id);
    for (const e of graph.edges.filter((x) => x.from === id)) {
      if (!blocked || !blocked.has(e.id)) queue.push(e.to);
    }
  }
  return order;
}

async function execute(runId) {
  if (engine.running.has(runId)) return;
  engine.running.add(runId);
  try {
    const run = q.get("SELECT * FROM runs WHERE id=?", runId);
    if (!run) return;
    const wf = q.get("SELECT * FROM workflows WHERE id=?", run.workflow_id);
    if (!wf) return;
    const graph = graphOf(wf);
    const ctx = safeJSON(run.ctx, { input: {}, vars: {}, nodes: {}, trigger: {} });
    let seq = q.get("SELECT MAX(seq) AS m FROM steps WHERE run_id=?", runId)?.m || 0;
    const blockedEdges = new Set(ctx.__blockedEdges || []);
    const WAIT = Symbol("wait");
    const memo = new Map(Object.entries(ctx.nodes || {}));

    const stepOf = (nodeId) => q.get("SELECT * FROM steps WHERE run_id=? AND node_id=? ORDER BY seq DESC LIMIT 1", runId, nodeId);

    q.run("UPDATE runs SET status='running' WHERE id=?", runId);
    broadcast("run", { ...publicRun(q.get("SELECT * FROM runs WHERE id=?", runId)) });

    async function runNode(nodeId) {
      if (memo.has(nodeId)) return memo.get(nodeId);
      if (engine.isHalted()) throw new Error("__HALTED__");
      const node = graph.nodes.find((n) => n.id === nodeId);
      if (!node) return null;

      // resolve dependencies first (DAG)
      for (const edge of graph.edges.filter((e) => e.to === nodeId)) {
        if (blockedEdges.has(edge.id)) continue;
        const parent = graph.nodes.find((n) => n.id === edge.from);
        if (!parent) continue;
        const res = await runNode(parent.id);
        if (res === WAIT) return WAIT;
      }
      if (memo.has(nodeId)) return memo.get(nodeId);
      if (engine.isHalted()) throw new Error("__HALTED__");

      seq++;
      const stepId = uid("stp");
      const t0 = Date.now();
      q.run("INSERT INTO steps(id,run_id,node_id,node_type,label,status,input,started_at,seq) VALUES(?,?,?,?,?,?,?,?,?)",
        stepId, runId, node.id, node.type, node.label, "running", trunc(JSON.stringify({ config: node.config }), 2000), nowISO(), seq);
      broadcast("step", { run_id: runId, node_id: node.id, node_type: node.type, label: node.label, status: "running" });

      let output = {}, status = "done";
      try {
        const c = node.config || {};
        if (node.type === "trigger") {
          output = { fired: true, kind: c.mode || "manual", input: ctx.input, at: nowISO() };
        } else if (node.type === "agent") {
          const prompt = String(render(c.prompt || "", ctx));
          let tokens = clamp(Math.round(prompt.length / 3.6) + 240, 200, 6000);
          let text = "", engineName = "local-composer", model = "ck-nexus-local";
          const llm = await callLLM({ system: "You are an autonomous enterprise agent. Be concise and factual.", prompt }).catch((e) => ({ error: e.message }));
          if (llm && !llm.error) { text = llm.text; tokens = llm.tokens || tokens; engineName = "llm"; model = llm.model; }
          if (!text) {
            const upstream = Object.entries(ctx.nodes)
              .filter(([, v]) => v && (v.summary || v.text || v.body_preview))
              .map(([k, v]) => `${k} → ${trunc(v.summary || v.text || v.body_preview, 200)}`).join(" · ");
            text = `${c.agent || node.label} produced a brief for "${prompt.slice(0, 140)}".` + (upstream ? ` Grounded in: ${upstream}` : "");
          }
          output = { agent: c.agent || node.label, summary: text, confidence: c.confidence ?? 0.8, engine: engineName, model, tokens, cost: +(tokens * 0.000004).toFixed(4) };
          const agent = q.get("SELECT * FROM agents WHERE name=?", c.agent || node.label);
          if (agent) q.run("UPDATE agents SET used=used+?, status='idle', task=? WHERE id=?", tokens, node.label, agent.id);
          q.run("UPDATE runs SET tokens=tokens+?, cost=cost+? WHERE id=?", tokens, output.cost, runId);
        } else if (node.type === "tool") {
          const url = String(render(c.url || "", ctx));
          const method = (c.method || "GET").toUpperCase();
          let target = url;
          if (url.startsWith("/")) target = `http://127.0.0.1:${PORT}${url}`;
          const headers = { "content-type": "application/json", "user-agent": "CK-NEXUS-engine/2.0" };
          Object.entries(c.headers || {}).forEach(([k, v]) => (headers[k] = String(render(v, ctx))));
          if (!/^https?:\/\//i.test(target)) throw new Error(`Blocked tool URL: ${target}`);
          // SSRF protection: a hostname is resolved first, so a name that points
          // at a private address cannot pass a literal-only check.
          await assertPublicHttpUrl(target);
          const tStart = Date.now();
          const res = await fetch(target, {
            method, headers,
            body: ["GET", "HEAD"].includes(method) ? undefined : String(render(c.body || "", ctx) || "{}"),
            signal: AbortSignal.timeout(15000),
          });
          const bodyText = trunc(await res.text(), 4000);
          output = { status: res.status, ok: res.ok, ms: Date.now() - tStart, url: target, body: bodyText, body_preview: trunc(bodyText, 240) };
          const conn = q.get("SELECT * FROM connectors WHERE base_url=?", c.url);
          if (conn) q.run("UPDATE connectors SET last_status=?, last_ms=?, last_checked=?, calls=calls+? WHERE id=?",
            String(res.status), output.ms, nowISO(), 1, conn.id);
          if (!res.ok) throw new Error(`Tool returned HTTP ${res.status}`);
        } else if (node.type === "condition") {
          const rendered = render(c.expr || "false", ctx);
          const truthy = evalCondition(rendered, ctx);
          output = { expr: c.expr, truthy, evaluated: rendered };
          for (const e of graph.edges.filter((e) => e.from === node.id)) {
            const want = e.when || "always";
            if (want !== "always" && want !== String(truthy)) blockedEdges.add(e.id);
          }
        } else if (node.type === "transform") {
          const vars = {};
          Object.entries(c.set || {}).forEach(([k, v]) => (vars[k] = render(v, ctx)));
          Object.assign(ctx.vars, vars);
          output = { set: vars };
        } else if (node.type === "delay") {
          const secs = clamp(Number(render(String(c.seconds || 2), ctx)) || 2, 0, 120);
          await new Promise((r) => setTimeout(r, secs * 1000));
          output = { waited_seconds: secs };
        } else if (node.type === "approval") {
          const approvalId = uid("apr");
          const payload = {
            summary: trunc((() => {
              const vals = Object.values(ctx.nodes).filter(Boolean);
              const agent = vals.filter((v) => v.agent && v.summary).pop();
              if (agent) return agent.summary;
              const any = vals.filter((v) => v.summary).pop();
              if (any) return any.summary;
              return vals.filter((v) => v.body_preview).pop()?.body_preview || "";
            })(), 800),
            confidence: 0.87, upstream: Object.keys(ctx.nodes),
          };
          q.run("INSERT INTO approvals(id,run_id,node_id,title,risk,impact,ask,payload,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            approvalId, runId, node.id, node.label, c.risk || "medium", c.impact || "",
            render(c.ask || "Approve this step?", ctx), JSON.stringify(payload), "pending", nowISO());
          q.run("UPDATE steps SET status='waiting', output=?, finished_at=?, duration_ms=? WHERE id=?",
            JSON.stringify({ approval_id: approvalId, payload }), nowISO(), Date.now() - t0, stepId);
          ctx.nodes = Object.fromEntries(memo);
          q.run("UPDATE runs SET status='waiting_approval', ctx=? WHERE id=?", JSON.stringify(ctx), runId);
          broadcast("step", { run_id: runId, node_id: node.id, status: "waiting", approval_id: approvalId });
          broadcast("approval", { id: approvalId, run_id: runId, title: node.label, status: "pending" });
          broadcast("run", { ...publicRun(q.get("SELECT * FROM runs WHERE id=?", runId)) });
          audit("system", "approval.requested", `${wf.name} · ${node.label}`, "approval");
          return WAIT;
        } else if (node.type === "notify" || node.type === "publish") {
          const message = String(render(c.message || c.body || "", ctx));
          let delivered = "in-app";
          if (c.channel === "webhook" && c.url) {
            const res = await fetch(String(render(c.url, ctx)), {
              method: "POST", headers: { "content-type": "application/json" },
              body: JSON.stringify({ text: message, run_id: runId, workflow: wf.name }),
              signal: AbortSignal.timeout(12000),
            }).catch((e) => ({ ok: false, status: 0, err: e.message }));
            delivered = `webhook ${res.status || res.err || ""}`;
          }
          const nid = uid("ntf");
          q.run("INSERT INTO notifications(id,ts,run_id,title,body,kind) VALUES(?,?,?,?,?,?)",
            nid, nowISO(), runId, `${wf.name} · ${node.label}`, message, node.type);
          broadcast("notification", { id: nid, title: `${wf.name} · ${node.label}`, body: message, ts: nowISO() });
          output = { delivered_to: delivered, message };
        } else {
          output = { skipped: true, type: node.type };
        }
      } catch (e) {
        if (e.message === "__HALTED__") throw e;
        status = "failed";
        output = { error: e.message };
      }
      ctx.nodes[node.id] = output;
      memo.set(node.id, output);

      q.run("UPDATE steps SET status=?, output=?, finished_at=?, duration_ms=? WHERE id=?",
        status, trunc(JSON.stringify(output)), nowISO(), Date.now() - t0, stepId);
      broadcast("step", { run_id: runId, node_id: node.id, node_type: node.type, status, output, duration_ms: Date.now() - t0 });
      ctx.nodes = Object.fromEntries(memo);
      ctx.__blockedEdges = [...blockedEdges];
      q.run("UPDATE runs SET ctx=? WHERE id=?", JSON.stringify(ctx), runId);

      if (status === "failed") {
        q.run("UPDATE runs SET status='failed', error=?, finished_at=? WHERE id=?", output.error, nowISO(), runId);
        broadcast("run", { ...publicRun(q.get("SELECT * FROM runs WHERE id=?", runId)) });
        audit("system", "run.failed", `${wf.name}: ${output.error}`, "error");
        return output;
      }
      return output;
    }

    // Entry point: first execution starts at the trigger, a resumed run continues
    // from the last recorded step (an approved gate or a resumed halt).
    const stepCount = q.get("SELECT COUNT(*) c FROM steps WHERE run_id=?", runId).c;
    if (stepCount) {
      // Resumed run: replay completed work instead of executing it twice.
      for (const st of q.all("SELECT * FROM steps WHERE run_id=? AND status IN ('done','waiting') ORDER BY seq ASC", runId)) {
        const out = safeJSON(st.output, {});
        memo.set(st.node_id, out);
        ctx.nodes[st.node_id] = out;
      }
      if (memo.size) broadcast("run", { ...publicRun(q.get("SELECT * FROM runs WHERE id=?", runId)) });
    }
    let roots;
    if (!stepCount) {
      const trigger = graph.nodes.find((n) => n.type === "trigger") || graph.nodes[0];
      if (!trigger) throw new Error("Workflow has no nodes");
      const first = await runNode(trigger.id);
      if (first === WAIT) return;
      roots = graph.edges.filter((e) => e.from === trigger.id && !blockedEdges.has(e.id)).map((e) => e.to);
    } else {
      const last = q.get("SELECT * FROM steps WHERE run_id=? ORDER BY seq DESC LIMIT 1", runId);
      roots = graph.edges.filter((e) => e.from === last.node_id && !blockedEdges.has(e.id)).map((e) => e.to);
    }
    for (const id of reachable(graph, roots, blockedEdges)) {
      const out = await runNode(id);
      if (out === WAIT) return;
    }

    q.run("UPDATE runs SET status='succeeded', finished_at=? WHERE id=? AND status='running'", nowISO(), runId);
    const fin = q.get("SELECT * FROM runs WHERE id=?", runId);
    if (fin.status === "succeeded") {
      broadcast("run", { ...publicRun(fin) });
      audit("system", "run.succeeded", `${wf.name} · ${fin.tokens} tokens · $${(fin.cost || 0).toFixed(4)}`);
    }
  } catch (e) {
    if (e.message === "__HALTED__") {
      q.run("UPDATE runs SET status='halted', error='Halted by operator (kill switch)', finished_at=? WHERE id=? AND status='running'", nowISO(), runId);
      broadcast("run", { ...publicRun(q.get("SELECT * FROM runs WHERE id=?", runId)) });
      engine.haltedRuns.add(runId);
      audit("system", "run.halted", `run ${runId} stopped by kill switch`, "error");
      return;
    }
    q.run("UPDATE runs SET status='failed', error=?, finished_at=? WHERE id=?", "Execution failed", nowISO(), runId);
    broadcast("run", { ...publicRun(q.get("SELECT * FROM runs WHERE id=?", runId)) });
    console.error("run error", e);
  } finally {
    engine.running.delete(runId);
  }
}

function publicRun(r) {
  if (!r) return null;
  return {
    id: r.id, workflow_id: r.workflow_id, workflow_name: r.workflow_name, trigger: r.trigger,
    status: r.status, started_at: r.started_at, finished_at: r.finished_at,
    tokens: r.tokens, cost: r.cost, error: r.error, by: r.by,
  };
}

/* -------------------------------------------------------------- scheduler */
let lastScheduleTick = 0;
async function runDueSchedules(force = false) {
  if (engine.isHalted()) return { started: 0, halted: true };
  const now = Date.now();
  if (!force && now - lastScheduleTick < 30000) return { started: 0, skipped: true };
  lastScheduleTick = now;
  const wfs = q.all("SELECT * FROM workflows WHERE enabled=1 AND schedule_minutes>0");
  const due = wfs.filter((wf) => {
    const last = wf.last_run_at ? Date.parse(wf.last_run_at) : 0;
    return now - last >= wf.schedule_minutes * 60000;
  });
  const started = await startScheduledWorkflows(due, (wf) =>
    startRun(wf, "schedule", { topic: "Scheduled run", scheduled: true }, force ? "cron" : "scheduler")
  );
  return { started: started.length, workflows: wfs.length };
}
if (INPROC_SCHEDULER) {
  setInterval(() => { runDueSchedules(false).catch((e) => console.error("scheduler error", e)); }, 15000).unref();
}

/* ------------------------------------------------------------------ http */
const MIME = {
  ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
  ".js": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2",
};
function send(res, status, body, headers = {}) {
  const isBuf = Buffer.isBuffer(body);
  const payload = isBuf ? body : typeof body === "string" ? body : JSON.stringify(body);
  res.writeHead(status, {
    "content-type": isBuf ? "application/octet-stream" : "application/json; charset=utf-8",
    "cache-control": "no-store",
    ...headers,
  });
  res.end(payload);
}
const SECURITY_HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "X-XSS-Protection": "1; mode=block",
  "Referrer-Policy": "strict-origin-when-cross-origin",
};
const json = (res, body, status = 200) => send(res, status, body, { "content-type": "application/json; charset=utf-8", ...SECURITY_HEADERS });

async function readBody(req, limit = 1_000_000) {
  return new Promise((resolve, reject) => {
    let size = 0; const chunks = [];
    req.on("data", (c) => {
      size += c.length;
      if (size > limit) { reject(new Error("Payload too large")); req.destroy(); return; }
      chunks.push(c);
    });
    req.on("end", () => {
      const raw = Buffer.concat(chunks).toString("utf8");
      if (!raw) return resolve({});
      try { resolve(JSON.parse(raw)); } catch { resolve({ raw }); }
    });
    req.on("error", reject);
  });
}

function parseCookies(req) {
  const out = {};
  (req.headers.cookie || "").split(";").forEach((p) => {
    const i = p.indexOf("=");
    if (i > 0) out[p.slice(0, i).trim()] = decodeURIComponent(p.slice(i + 1).trim());
  });
  return out;
}
function currentUser(req) {
  const token = parseCookies(req).ckn_sid;
  if (!token) return null;
  const s = q.get("SELECT * FROM sessions WHERE token=?", token);
  if (!s) return null;
  if (Date.parse(s.expires_at) < Date.now()) { q.run("DELETE FROM sessions WHERE token=?", token); return null; }
  return q.get("SELECT id,email,name,role FROM users WHERE id=?", s.user_id);
}
function isAdmin(user) { return user && (user.role === "owner" || user.role === "admin"); }

/* ------------------------------------------------------------------ api */
async function api(req, res, url) {
  const p = url.pathname;
  const method = req.method;
  // M9: CORS — reject cross-origin requests (same-origin only)
  const origin = req.headers.origin;
  if (origin) {
    const host = req.headers.host || "";
    const originHost = origin.replace(/^https?:\/\//, "").split("/")[0];
    if (originHost !== host) {
      return json(res, { error: "Forbidden: cross-origin" }, 403);
    }
  }
  const user = currentUser(req);
  const actor = user?.email || "anonymous";

  if (p === "/api/auth/login" && method === "POST") {
    // M10: Rate limiting — max 5 attempts per 15 min per IP
    const clientIp = req.headers["x-forwarded-for"] || req.socket?.remoteAddress || "unknown";
    if (!globalThis._loginAttempts) globalThis._loginAttempts = new Map();
    const now = Date.now();
    const entry = globalThis._loginAttempts.get(clientIp) || { count: 0, resetAt: now + 900000 };
    if (now > entry.resetAt) { entry.count = 0; entry.resetAt = now + 900000; }
    entry.count++;
    globalThis._loginAttempts.set(clientIp, entry);
    if (entry.count > 5) {
      return json(res, { error: "Too many login attempts. Try again later." }, 429);
    }
    const b = await readBody(req);
    const email = String(b.email || "").trim().toLowerCase();
    const password = String(b.password || "");
    if (!email || password.length < 8) return json(res, { error: "Email and a password of 8+ characters are required." }, 400);
    if (!/[0-9]/.test(password)) return json(res, { error: "Password must contain at least one number." }, 400);
    let u = q.get("SELECT * FROM users WHERE email=?", email);
    if (!u) {
      if (!DEMO_MODE) return json(res, { error: "Invalid credentials." }, 401);
      const id = uid("usr");
      q.run("INSERT INTO users(id,email,name,role,pass_hash,created_at) VALUES(?,?,?,?,?,?)",
        id, email, email.split("@")[0], "member", hashPassword(password), nowISO());
      u = q.get("SELECT * FROM users WHERE id=?", id);
      audit(email, "user.provisioned", "Self-service demo account");
    } else if (!checkPassword(password, u.pass_hash) && !(DEMO_MODE && password === "demo1234")) {
      return json(res, { error: "Invalid credentials." }, 401);
    }
    const token = crypto.randomBytes(32).toString("hex");
    const days = b.remember ? 30 : 1;
    const expires = new Date(Date.now() + days * 86400000).toISOString();
    q.run("INSERT INTO sessions(token,user_id,expires_at,created_at) VALUES(?,?,?,?)", token, u.id, expires, nowISO());
    audit(email, "auth.login", email);
    return send(res, 200, { user: { id: u.id, email: u.email, name: u.name, role: u.role } }, {
      "content-type": "application/json; charset=utf-8",
      "set-cookie": `ckn_sid=${token}; HttpOnly; Path=/; SameSite=Lax; ${cookieSecureAttribute(process.env)}Max-Age=${days * 86400}`,
    });
  }

  if (p === "/api/auth/logout" && method === "POST") {
    const token = parseCookies(req).ckn_sid;
    if (token) q.run("DELETE FROM sessions WHERE token=?", token);
    return send(res, 200, { ok: true }, {
      "content-type": "application/json; charset=utf-8",
      "set-cookie": `ckn_sid=; HttpOnly; Path=/; SameSite=Lax; ${cookieSecureAttribute(process.env)}Max-Age=0`,
    });
  }

  if (p === "/api/health") {
    return json(res, {
      ok: true, uptime_s: Math.round((Date.now() - STARTED_AT) / 1000),
      version: "2.0.0", persisted: PERSIST, scheduler: INPROC_SCHEDULER ? "in-process" : "external-cron",
      demo: DEMO_MODE, halted: engine.isHalted(), node: process.version,
    });
  }

  if (p === "/api/echo" && method === "POST") {
    const b = await readBody(req);
    return json(res, { echo: b, received_at: nowISO(), engine: "ck-nexus-tool" });
  }

  // external cron endpoint — for hosts that suspend idle Node processes
  if (p === "/api/system/tick") {
    if (!CRON_TOKEN) return json(res, { error: "cron not configured" }, 503);
    // Header only: a token in the query string ends up in proxy and server logs.
    const given = req.headers["x-cknexus-cron"] || "";
    if (!tokenEquals(given, CRON_TOKEN)) return json(res, { error: "forbidden" }, 403);
    const out = await runDueSchedules(true);
    return json(res, { ok: true, ...out, at: nowISO() });
  }

  // webhook trigger does not need a session, but needs an optional secret
  if (p.startsWith("/api/hooks/") && method === "POST") {
    const key = p.split("/").pop();
    const wf = q.get("SELECT * FROM workflows WHERE key=? OR id=?", key, key);
    if (!wf) return json(res, { error: "Unknown workflow" }, 404);
    // webhook secret check (optional per workflow)
    const whSecret = wf.webhook_secret || "";
    if (whSecret) {
      const provided = req.headers["x-webhook-secret"] || "";
      if (provided !== whSecret) return json(res, { error: "forbidden" }, 403);
    }
    const b = await readBody(req);
    const runId = await startRun(wf, "webhook", b, "webhook");
    return json(res, { run_id: runId, status: "accepted" }, 202);
  }

  // HALT guard: block API when system halted
  if (engine.isHalted() && p.startsWith("/api/") && !p.startsWith("/api/system/") && !p.startsWith("/api/auth/") && !p.startsWith("/api/health")) {
    return json(res, { error: "System halted" }, 423);
  }
  if (!user) return json(res, { error: "unauthorized" }, 401);

  if (p === "/api/me") return json(res, user);

  if (p === "/api/me/password" && method === "POST") {
    const b = await readBody(req);
    const cur = q.get("SELECT * FROM users WHERE id=?", user.id);
    if (!checkPassword(String(b.current || ""), cur.pass_hash)) return json(res, { error: "Wrong current password" }, 401);
    const np = String(b.new || "");
    if (np.length < 8 || !/[0-9]/.test(np)) return json(res, { error: "Password must be 8+ chars and contain a number" }, 400);
    q.run("UPDATE users SET pass_hash=? WHERE id=?", hashPassword(np), user.id);
    q.run("DELETE FROM sessions WHERE user_id=?", user.id);
    audit(user.email, "auth.password_changed", user.email);
    return json(res, { ok: true });
  }

  if (p === "/api/overview") {
    const runs = q.all("SELECT * FROM runs ORDER BY started_at DESC LIMIT 200");
    const pending = q.get("SELECT COUNT(*) c FROM approvals WHERE status='pending'").c;
    const tokens = runs.reduce((s, r) => s + (r.tokens || 0), 0);
    const cost = runs.reduce((s, r) => s + (r.cost || 0), 0);
    const succ = runs.filter((r) => r.status === "succeeded").length;
    const byDay = {};
    for (let i = 13; i >= 0; i--) {
      const d = new Date(Date.now() - i * 86400000).toISOString().slice(0, 10);
      byDay[d] = { day: d, runs: 0, tokens: 0, cost: 0 };
    }
    for (const r of runs) {
      const d = (r.started_at || "").slice(0, 10);
      if (byDay[d]) { byDay[d].runs++; byDay[d].tokens += r.tokens || 0; byDay[d].cost += r.cost || 0; }
    }
    return json(res, {
      kpi: {
        runs_total: runs.length, runs_succeeded: succ,
        success_rate: runs.length ? Math.round((succ / runs.length) * 1000) / 10 : 0,
        tokens, cost: +cost.toFixed(4), pending_approvals: pending,
        active_runs: runs.filter((r) => ["running", "queued", "waiting_approval"].includes(r.status)).length,
        agents: q.get("SELECT COUNT(*) c FROM agents").c,
        workflows: q.get("SELECT COUNT(*) c FROM workflows WHERE enabled=1").c,
        halted: engine.isHalted(),
      },
      series: Object.values(byDay),
      runs: runs.slice(0, 12).map(publicRun),
      agents: q.all("SELECT * FROM agents ORDER BY name"),
      audit: q.all("SELECT ts,actor,event,detail,type,hash FROM audit ORDER BY id DESC LIMIT 8"),
      approvals: q.all("SELECT * FROM approvals WHERE status='pending' ORDER BY created_at DESC LIMIT 5"),
      notifications: q.all("SELECT * FROM notifications ORDER BY ts DESC LIMIT 6"),
      uptime_s: Math.round((Date.now() - STARTED_AT) / 1000),
    });
  }

  // RBAC: admin-only endpoints
  if ((p === "/api/agents" || p === "/api/workflows" || p === "/api/approvals" || p === "/api/connectors" || p === "/api/metrics") && !isAdmin(user)) {
    return json(res, { error: "Forbidden: admin required" }, 403);
  }
  if (p === "/api/agents") {
    if (method === "GET") return json(res, q.all("SELECT * FROM agents ORDER BY created_at"));
    if (method === "POST") {
      const b = await readBody(req);
      const id = uid("agt");
      q.run("INSERT INTO agents(id,name,dept,model,status,quota,used,task,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        id, String(b.name || "New Agent").slice(0, 80), b.dept || "Operations", b.model || "ck-nexus-local",
        "idle", Number(b.quota) || 1000000, 0, "Awaiting assignment", nowISO());
      audit(actor, "agent.created", b.name);
      return json(res, q.get("SELECT * FROM agents WHERE id=?", id), 201);
    }
  }
  const agentMatch = p.match(/^\/api\/agents\/([\w-]+)$/);
  if (agentMatch) {
    const a = q.get("SELECT * FROM agents WHERE id=?", agentMatch[1]);
    if (!a) return json(res, { error: "not found" }, 404);
    if (method === "PATCH") {
      const b = await readBody(req);
      const next = b.status || (a.status === "paused" ? "idle" : "paused");
      q.run("UPDATE agents SET status=?, task=? WHERE id=?", next, b.task ?? a.task, a.id);
      audit(actor, "agent.status", `${a.name} → ${next}`);
      return json(res, q.get("SELECT * FROM agents WHERE id=?", a.id));
    }
    if (method === "DELETE") {
      q.run("DELETE FROM agents WHERE id=?", a.id);
      audit(actor, "agent.deleted", a.name);
      return json(res, { ok: true });
    }
  }

  if (p === "/api/workflows") {
    if (method === "GET") return json(res, q.all("SELECT * FROM workflows ORDER BY created_at"));
    if (method === "POST") {
      const b = await readBody(req);
      const graph = b.graph || {
        nodes: [{ id: "trigger", type: "trigger", label: "Manual / Webhook", x: 120, y: 180, config: { mode: "webhook" } }],
        edges: [],
      };
      const id = uid("wf");
      const key = (b.key || String(b.name || "workflow").toLowerCase().replace(/[^a-z0-9]+/g, "_")).slice(0, 40);
      q.run("INSERT INTO workflows(id,key,name,description,graph,enabled,schedule_minutes,created_at,updated_at) VALUES(?,?,?,?,?,1,?,?,?)",
        id, key, b.name || "Untitled workflow", b.description || "", JSON.stringify(graph), Number(b.schedule_minutes) || 0, nowISO(), nowISO());
      audit(actor, "workflow.created", b.name || key);
      return json(res, q.get("SELECT * FROM workflows WHERE id=?", id), 201);
    }
  }
  const wfMatch = p.match(/^\/api\/workflows\/([\w-]+)$/);
  if (wfMatch) {
    const wf = getWorkflow(wfMatch[1]);
    if (!wf) return json(res, { error: "not found" }, 404);
    if (method === "GET") return json(res, { ...wf, graph: graphOf(wf) });
    if (method === "PUT" || method === "PATCH") {
      const b = await readBody(req);
      const graph = b.graph ? JSON.stringify(b.graph) : wf.graph;
      q.run("UPDATE workflows SET name=?, description=?, graph=?, enabled=?, schedule_minutes=?, updated_at=? WHERE id=?",
        b.name ?? wf.name, b.description ?? wf.description, graph,
        b.enabled === undefined ? wf.enabled : b.enabled ? 1 : 0,
        b.schedule_minutes === undefined ? wf.schedule_minutes : Number(b.schedule_minutes) || 0,
        nowISO(), wf.id);
      audit(actor, "workflow.saved", `${b.name ?? wf.name} (v${graph.length}b)`);
      const fresh = q.get("SELECT * FROM workflows WHERE id=?", wf.id);
      return json(res, { ...fresh, graph: graphOf(fresh) });
    }
    if (method === "DELETE") {
      q.run("DELETE FROM workflows WHERE id=?", wf.id);
      audit(actor, "workflow.deleted", wf.name);
      return json(res, { ok: true });
    }
  }
  const runMatch = p.match(/^\/api\/workflows\/([\w-]+)\/run$/);
  if (runMatch && method === "POST") {
    const wf = getWorkflow(runMatch[1]);
    if (!wf) return json(res, { error: "not found" }, 404);
    const b = await readBody(req);
    const id = await startRun(wf, b.trigger || "manual", b.input || { topic: "AI workforce platforms", invoice: "INV-1042", amount: 78000 }, actor);
    return json(res, { run_id: id }, 202);
  }

  if (p === "/api/runs") {
    const limit = clamp(Number(url.searchParams.get("limit")) || 50, 1, 200);
    return json(res, q.all("SELECT * FROM runs ORDER BY started_at DESC LIMIT ?", limit).map(publicRun));
  }
  const runIdMatch = p.match(/^\/api\/runs\/([\w-]+)$/);
  if (runIdMatch) {
    const r = q.get("SELECT * FROM runs WHERE id=?", runIdMatch[1]);
    if (!r) return json(res, { error: "not found" }, 404);
    const steps = q.all("SELECT * FROM steps WHERE run_id=? ORDER BY seq ASC", r.id)
      .map((s) => ({ ...s, input: safeJSON(s.input, s.input), output: safeJSON(s.output, s.output) }));
    return json(res, { ...publicRun(r), ctx: safeJSON(r.ctx, {}), steps });
  }
  const runRetry = p.match(/^\/api\/runs\/([\w-]+)\/retry$/);
  if (runRetry && method === "POST") {
    const r = q.get("SELECT * FROM runs WHERE id=?", runRetry[1]);
    if (!r) return json(res, { error: "not found" }, 404);
    const wf = q.get("SELECT * FROM workflows WHERE id=?", r.workflow_id);
    const ctx = safeJSON(r.ctx, { input: {} });
    const id = await startRun(wf, "retry", ctx.input || {}, actor);
    return json(res, { run_id: id }, 202);
  }

  if (p === "/api/approvals") {
    const state = url.searchParams.get("state");
    const rows = state
      ? q.all("SELECT * FROM approvals WHERE status=? ORDER BY created_at DESC", state)
      : q.all("SELECT * FROM approvals ORDER BY (status='pending') DESC, created_at DESC LIMIT 100");
    return json(res, rows.map((a) => ({ ...a, payload: safeJSON(a.payload, {}) })));
  }
  const apMatch = p.match(/^\/api\/approvals\/([\w-]+)\/decide$/);
  if (apMatch && method === "POST") {
    if (!isAdmin(user)) return json(res, { error: "Forbidden: admin required" }, 403);
    const b = await readBody(req);
    const a = q.get("SELECT * FROM approvals WHERE id=?", apMatch[1]);
    if (!a) return json(res, { error: "not found" }, 404);
    if (a.status !== "pending") return json(res, { error: "Approval already decided", status: a.status }, 409);
    const decision = b.decision === "approved" ? "approved" : "rejected";
    const run = q.get("SELECT * FROM runs WHERE id=?", a.run_id);
    // The global kill switch must block decisions too, otherwise approving a gate
    // would resume execution while the operator believes everything is stopped.
    if (engine.isHalted()) {
      return json(res, { error: "System is halted by the kill switch. Resume executions before deciding.", halted: true }, 409);
    }
    if (run?.status === "halted") return json(res, { error: "Run is halted. Resume the kill switch first." }, 409);
    q.run("UPDATE approvals SET status=?, decided_by=?, comment=?, decided_at=? WHERE id=?",
      decision, actor, String(b.comment || "").slice(0, 1000), nowISO(), a.id);
    q.run("UPDATE steps SET status=? WHERE run_id=? AND node_id=?",
      decision === "approved" ? "done" : "failed", a.run_id, a.node_id);
    const hash = audit(actor, `approval.${decision}`, `${a.title} · ${a.id}${b.comment ? " · " + b.comment : ""}`, "approval");
    broadcast("approval", { id: a.id, run_id: a.run_id, status: decision, decided_by: actor });
    if (decision === "approved") {
      q.run("UPDATE runs SET status='running', error=NULL WHERE id=?", a.run_id);
      broadcast("run", { ...publicRun(q.get("SELECT * FROM runs WHERE id=?", a.run_id)) });
      execute(a.run_id).catch((e) => console.error(e));
    } else {
      q.run("UPDATE runs SET status='rejected', finished_at=?, error=? WHERE id=?", nowISO(), `Rejected by ${actor}`, a.run_id);
      broadcast("run", { ...publicRun(q.get("SELECT * FROM runs WHERE id=?", a.run_id)) });
    }
    return json(res, { ok: true, status: decision, audit_hash: hash });
  }

  if (p === "/api/audit") {
    const type = url.searchParams.get("type");
    const term = (url.searchParams.get("q") || "").toLowerCase();
    let rows = q.all("SELECT * FROM audit ORDER BY id DESC LIMIT 500");
    if (type && type !== "all") rows = rows.filter((r) => r.type === type);
    if (term) rows = rows.filter((r) => (r.actor + r.event + r.detail).toLowerCase().includes(term));
    return json(res, rows);
  }
  if (p === "/api/audit/verify") return json(res, verifyChain());
  if (p === "/api/audit/export.csv") {
    const rows = q.all("SELECT * FROM audit ORDER BY id ASC");
    const csv = ["id,ts,actor,event,detail,type,hash,prev_hash"]
      .concat(rows.map((r) => [r.id, r.ts, r.actor, r.event, r.detail, r.type, r.hash, r.prev_hash].map(csvCell).join(",")))
      .join("\n");
    return send(res, 200, "\ufeff" + csv, {
      "content-type": "text/csv; charset=utf-8",
      "content-disposition": `attachment; filename="ck-nexus-audit-${Date.now()}.csv"`,
    });
  }

  if (p === "/api/metrics") {
    const days = clamp(Number(url.searchParams.get("days")) || 14, 1, 90);
    const rows = q.all("SELECT * FROM runs ORDER BY started_at ASC");
    const map = {};
    for (let i = days - 1; i >= 0; i--) {
      const d = new Date(Date.now() - i * 86400000).toISOString().slice(0, 10);
      map[d] = { day: d, runs: 0, success: 0, failed: 0, tokens: 0, cost: 0 };
    }
    for (const r of rows) {
      const d = (r.started_at || "").slice(0, 10);
      if (!map[d]) continue;
      map[d].runs++;
      if (r.status === "succeeded") map[d].success++;
      if (["failed", "rejected", "blocked"].includes(r.status)) map[d].failed++;
      map[d].tokens += r.tokens || 0;
      map[d].cost += r.cost || 0;
    }
    const byWf = q.all("SELECT workflow_name, COUNT(*) runs, SUM(tokens) tokens, SUM(cost) cost FROM runs GROUP BY workflow_name");
    return json(res, { series: Object.values(map), byWorkflow: byWf });
  }

  if (p === "/api/connectors") {
    if (method === "GET") return json(res, q.all("SELECT * FROM connectors ORDER BY name"));
    if (method === "POST") {
      const b = await readBody(req);
      const id = uid("cnx");
      q.run("INSERT INTO connectors(id,name,kind,base_url,method,auth_header,enabled) VALUES(?,?,?,?,?,?,1)",
        id, b.name || "New connector", b.kind || "http", b.base_url || "", b.method || "GET", b.auth_header || "");
      audit(actor, "connector.created", b.name || "unnamed");
      return json(res, q.get("SELECT * FROM connectors WHERE id=?", id), 201);
    }
  }
  const cnxTest = p.match(/^\/api\/connectors\/([\w-]+)\/test$/);
  if (cnxTest && method === "POST") {
    const c = q.get("SELECT * FROM connectors WHERE id=?", cnxTest[1]);
    if (!c) return json(res, { error: "not found" }, 404);
    if (!c.base_url) return json(res, { ok: false, error: "No endpoint configured for this connector." }, 400);
    const target = c.base_url.startsWith("/") ? `http://127.0.0.1:${PORT}${c.base_url}` : c.base_url;
    const t0 = Date.now();
    try {
      const res2 = await fetch(target, {
        method: c.method || "GET",
        headers: c.kind === "webhook" ? { "content-type": "application/json" } : { "user-agent": "CK-NEXUS-probe/2" },
        body: c.method === "POST" ? JSON.stringify({ probe: true, at: nowISO() }) : undefined,
        signal: AbortSignal.timeout(10000),
      });
      const text = trunc(await res2.text(), 500);
      q.run("UPDATE connectors SET last_status=?, last_ms=?, last_checked=?, calls=calls+? WHERE id=" + "?", String(res2.status), Date.now() - t0, nowISO(), 1, c.id);
      audit(actor, "connector.test", `${c.name} → HTTP ${res2.status}`, res2.ok ? "action" : "error");
      return json(res, { ok: res2.ok, status: res2.status, ms: Date.now() - t0, body: text });
    } catch (e) {
      q.run("UPDATE connectors SET last_status=?, last_ms=?, last_checked=?, failures=failures+1 WHERE id=?", "error", Date.now() - t0, nowISO(), c.id);
      audit(actor, "connector.test", `${c.name} failed: ${e.message}`, "error");
      return json(res, { ok: false, error: e.message, ms: Date.now() - t0 }, 502);
    }
  }
  const cnxMatch = p.match(/^\/api\/connectors\/([\w-]+)$/);
  if (cnxMatch) {
    const c = q.get("SELECT * FROM connectors WHERE id=?", cnxMatch[1]);
    if (!c) return json(res, { error: "not found" }, 404);
    if (method === "PATCH") {
      const b = await readBody(req);
      q.run("UPDATE connectors SET enabled=?, base_url=?, method=? WHERE id=?",
        b.enabled === undefined ? c.enabled : b.enabled ? 1 : 0,
        b.base_url ?? c.base_url, b.method ?? c.method, c.id);
      audit(actor, "connector.updated", c.name);
      return json(res, q.get("SELECT * FROM connectors WHERE id=?", c.id));
    }
    if (method === "DELETE") {
      q.run("DELETE FROM connectors WHERE id=?", c.id);
      audit(actor, "connector.deleted", c.name);
      return json(res, { ok: true });
    }
  }

  if (p === "/api/settings") {
    if (method === "GET") {
      const u = q.all("SELECT id,email,name,role,created_at FROM users ORDER BY created_at");
      const values = q.all("SELECT key,value FROM settings").reduce((o, r) => { o[r.key] = safeJSON(r.value, r.value); return o; }, {});
      // Never send a stored API key back to the browser; report only whether one exists.
      const llm = values["llm.endpoint"];
      if (llm && typeof llm === "object") {
        values["llm.endpoint"] = {
          ...llm,
          api_key: "",
          has_key: !!(llm.api_key || process.env.CKNEXUS_LLM_KEY),
        };
      }
      return json(res, { values, users: u });
    }
    if (method === "PATCH") {
      const b = await readBody(req);
      Object.entries(b).forEach(([k, v]) => {
        if (k === "llm_key") { setSetting("llm.endpoint", { ...(getSetting("llm.endpoint", {}) || {}), api_key: String(v), has_key: !!v }); return; }
        if (k === "llm") { const cur = getSetting("llm.endpoint", {}) || {}; setSetting("llm.endpoint", { ...cur, ...v, has_key: !!(cur.api_key || v.api_key || process.env.CKNEXUS_LLM_KEY) }); return; }
        setSetting(k, v);
      });
      audit(actor, "settings.updated", Object.keys(b).join(", "));
      return json(res, { ok: true });
    }
  }

  if (p === "/api/notifications" && method === "GET") {
    return json(res, q.all("SELECT * FROM notifications ORDER BY ts DESC LIMIT 50"));
  }

  if (p === "/api/system/kill" && method === "POST") {
    const b = await readBody(req);
    const halt = b.action === "halt";
    setSetting("system.halted", halt);
    setSetting("system.kill_switch", halt);
    if (halt) {
      const active = q.all("SELECT * FROM runs WHERE status IN ('running','queued')");
      for (const r of active) {
        q.run("UPDATE runs SET status='halted', error='Halted by operator', finished_at=? WHERE id=?", nowISO(), r.id);
        engine.haltedRuns.add(r.id);
        broadcast("run", { ...publicRun(q.get("SELECT * FROM runs WHERE id=?", r.id)) });
      }
      audit(actor, "system.kill_switch", `HALT — ${active.length} runs stopped`, "error");
      broadcast("system", { halted: true, affected: active.length });
      return json(res, { ok: true, halted: true, affected: active.length });
    }
    const halted = q.all("SELECT * FROM runs WHERE status='halted'");
    audit(actor, "system.kill_switch", `RESUME — ${halted.length} runs requeued`);
    broadcast("system", { halted: false, affected: halted.length });
    for (const r of halted) {
      q.run("UPDATE runs SET status='running', error=NULL WHERE id=?", r.id);
      execute(r.id).catch(() => {});
    }
    return json(res, { ok: true, halted: false, affected: halted.length });
  }

  if (p === "/api/system/reset-demo" && method === "POST") {
    // Destructive: wipes every run and the audit chain. Admins only.
    if (user.role !== "admin") return json(res, { error: "forbidden: admin only" }, 403);
    db.exec("DELETE FROM steps; DELETE FROM approvals; DELETE FROM runs; DELETE FROM notifications; DELETE FROM audit;");
    seed();
    audit(actor, "system.reset", "Demo data regenerated");
    return json(res, { ok: true });
  }

  return json(res, { error: "not found", path: p }, 404);
}

/* --------------------------------------------------------------- server */
const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host || "localhost"}`);
  if (url.pathname === "/api/stream") {
    if (!currentUser(req)) return json(res, { error: "unauthorized" }, 401);
    res.writeHead(200, {
      "content-type": "text/event-stream",
      "cache-control": "no-cache, no-transform",
      connection: "keep-alive",
      "x-accel-buffering": "no",
    });
    res.write(`event: hello\ndata: ${JSON.stringify({ at: nowISO(), halted: engine.isHalted() })}\n\n`);
    clients.add(res);
    req.on("close", () => clients.delete(res));
    return;
  }
  if (url.pathname.startsWith("/api/")) {
    try { await api(req, res, url); }
    catch (e) {
      console.error("api error", e);
      if (!res.headersSent) json(res, { error: e.message }, 500);
    }
    return;
  }
  // static
  let file = url.pathname === "/" ? "/index.html" : url.pathname;
  const full = path.join(PUBLIC_DIR, path.normalize(file).replace(/^(\.\.[/\\])+/, ""));
  if (!full.startsWith(PUBLIC_DIR) || !fs.existsSync(full) || fs.statSync(full).isDirectory()) {
    const idx = path.join(PUBLIC_DIR, "index.html");
    if (fs.existsSync(idx)) return send(res, 200, fs.readFileSync(idx), { "content-type": MIME[".html"] });
    return send(res, 404, "Not found", { "content-type": "text/plain" });
  }
  send(res, 200, fs.readFileSync(full), { "content-type": MIME[path.extname(full)] || "application/octet-stream" });
});

seed();
server.listen(PORT, HOST, () => {
  console.log(`\n  CK-NEXUS control plane → http://localhost:${PORT}`);
  console.log(`  db: ${DB_PATH}`);
  console.log(`  demo mode: ${DEMO_MODE ? "on (any email + 4-char password)" : "off"}`);
  console.log(`  scheduler: ${INPROC_SCHEDULER ? "in-process (15s tick)" : "external cron via /api/system/tick"}`);
  console.log(`  storage:   ${PERSIST ? "sqlite file" : "in-memory (no persistent disk)"}\n`);
});