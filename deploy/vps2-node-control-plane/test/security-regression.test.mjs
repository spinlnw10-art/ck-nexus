import test from "node:test";
import assert from "node:assert/strict";
import {
  csvCell,
  cookieSecureAttribute,
  startScheduledWorkflows,
  tokenEquals,
  assertPublicHttpUrl,
} from "../lib/security-utils.mjs";
import { lookup, render, evalCondition, operandNumber } from "../lib/condition.mjs";

test("CSV cells quote commas and double embedded quotes", () => {
  assert.equal(csvCell('a,"b"'), '"a,""b"""');
});

test("CSV cells neutralize spreadsheet formulas", () => {
  for (const value of ["=1+1", "+SUM(A1:A2)", "-1+2", "@cmd", "  =1+1", "\t@SUM(A1)"]) {
    assert.equal(csvCell(value).startsWith('"\''), true, value);
  }
});

test("ordinary CSV text remains unchanged", () => {
  assert.equal(csvCell("hello"), '"hello"');
});

test("production cookies are Secure by default; explicit HTTPS=0 supports local HTTP", () => {
  assert.equal(cookieSecureAttribute({}), "Secure; ");
  assert.equal(cookieSecureAttribute({ HTTPS: "1" }), "Secure; ");
  assert.equal(cookieSecureAttribute({ HTTPS: "0" }), "");
});

test("cron tokens compare by exact value and reject empty input", () => {
  assert.equal(tokenEquals("abc123", "abc123"), true);
  assert.equal(tokenEquals("abc124", "abc123"), false);
  assert.equal(tokenEquals("abc", "abc123"), false);
  assert.equal(tokenEquals("", "abc123"), false);
  assert.equal(tokenEquals(undefined, "abc123"), false);
  assert.equal(tokenEquals("abc123", ""), false);
});

const fakeLookup = (map) => async (host) => {
  if (!(host in map)) throw new Error("ENOTFOUND");
  return map[host].map((address) => ({ address, family: address.includes(":") ? 6 : 4 }));
};

test("tool URLs may reach a public host", async () => {
  const lookup = fakeLookup({ "api.example.com": ["93.184.216.34"] });
  assert.equal(await assertPublicHttpUrl("https://api.example.com/v1", lookup), "https://api.example.com/v1");
});

test("literal private and loopback addresses are blocked", async () => {
  for (const url of ["http://127.0.0.1:8787/x", "http://10.1.2.3/", "http://192.168.1.5/", "http://169.254.169.254/latest", "http://[::1]/", "http://localhost/"]) {
    await assert.rejects(() => assertPublicHttpUrl(url, fakeLookup({})), /SSRF|Blocked/, url);
  }
});

test("a public name that resolves to a private address is blocked", async () => {
  const lookup = fakeLookup({ "looks-public.example.com": ["10.0.0.7"] });
  await assert.rejects(
    () => assertPublicHttpUrl("https://looks-public.example.com/", lookup),
    /Blocked private IP/,
  );
});

test("a name with one private address among public ones is blocked", async () => {
  const lookup = fakeLookup({ "mixed.example.com": ["93.184.216.34", "fd00::1"] });
  await assert.rejects(() => assertPublicHttpUrl("https://mixed.example.com/", lookup), /Blocked private IP/);
});

test("IPv4 addresses hidden in IPv6 hex form are blocked", async () => {
  for (const url of ["http://[::ffff:127.0.0.1]/", "http://[::ffff:7f00:1]/", "http://[::ffff:a9fe:a9fe]/", "http://[fd00::1]/", "http://[fe80::1]/", "http://[::]"]) {
    await assert.rejects(() => assertPublicHttpUrl(url, fakeLookup({})), /SSRF/, url);
  }
  assert.equal(await assertPublicHttpUrl("http://[2606:2800:220:1:248:1893:25c8:1946]/", fakeLookup({})), "http://[2606:2800:220:1:248:1893:25c8:1946]/");
});

test("unresolvable names and non-HTTP schemes are blocked", async () => {
  await assert.rejects(() => assertPublicHttpUrl("https://nx.example.com/", fakeLookup({})), /DNS lookup failed/);
  await assert.rejects(() => assertPublicHttpUrl("file:///etc/passwd", fakeLookup({})), /Blocked tool URL/);
});

/* ---------------------------------------------------- condition evaluator */
const money = { trigger: { payload: { amount: 78000 } } };

test("a high invoice amount compares as a number", () => {
  assert.equal(evalCondition("78000 > 50000", {}), true);
  assert.equal(evalCondition("78,000 > 50,000", {}), true);
  assert.equal(evalCondition("{{trigger.payload.amount}} > 50000", money), true);
  assert.equal(evalCondition("{{trigger.payload.amount}} > 500000", money), false);
});

test("a missing left-side path fails closed", () => {
  assert.equal(evalCondition("nope > 1000", {}), false);
  assert.equal(evalCondition("nope", {}), false);
});

test("booleans, literals and string compares still work", () => {
  assert.equal(evalCondition("true", {}), true);
  assert.equal(evalCondition("approved", { approved: false }), false);
  assert.equal(evalCondition("status == new", { status: "new" }), true);
  assert.equal(evalCondition("name contains acme", { name: "Acme Corp" }), true);
  assert.equal(evalCondition("name contains zzz", { name: "Acme Corp" }), false);
  assert.equal(evalCondition("a == 1 && b == 2", { a: 1, b: 2 }), true);
  assert.equal(evalCondition("a == 9 || b == 2", { a: 1, b: 2 }), true);
});

test("whitespace inside a number is not silently dropped", () => {
  assert.equal(Number.isNaN(operandNumber("1 2")), true);
  assert.equal(operandNumber(" 42 "), 42);
  assert.equal(operandNumber("1,234.5"), 1234.5);
});

test("a template path cannot reach the prototype", () => {
  assert.equal(lookup({ a: 1 }, "__proto__.polluted"), undefined);
  assert.equal(lookup({ a: 1 }, "constructor"), undefined);
  assert.equal(render("{{a}}", { a: 1 }), 1);
});

test("scheduler reports only runs whose start operation completed", async () => {
  const order = [];
  const ids = await startScheduledWorkflows([{ id: "a" }, { id: "b" }], async (wf) => {
    await new Promise((resolve) => setTimeout(resolve, 5));
    order.push(wf.id);
    return "run-" + wf.id;
  });
  assert.deepEqual(order, ["a", "b"]);
  assert.deepEqual(ids, ["run-a", "run-b"]);
});