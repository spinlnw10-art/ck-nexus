import test from "node:test";
import assert from "node:assert/strict";
import { csvCell, cookieSecureAttribute, startScheduledWorkflows } from "../lib/security-utils.mjs";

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