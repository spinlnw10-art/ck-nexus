import test from "node:test";
import assert from "node:assert/strict";
import {
  csvCell,
  cookieSecureAttribute,
  startScheduledWorkflows,
  tokenEquals,
  assertPublicHttpUrl,
} from "../lib/security-utils.mjs";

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

test("unresolvable names and non-HTTP schemes are blocked", async () => {
  await assert.rejects(() => assertPublicHttpUrl("https://nx.example.com/", fakeLookup({})), /DNS lookup failed/);
  await assert.rejects(() => assertPublicHttpUrl("file:///etc/passwd", fakeLookup({})), /Blocked tool URL/);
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