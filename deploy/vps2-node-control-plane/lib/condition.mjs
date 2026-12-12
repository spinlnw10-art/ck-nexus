// Template rendering and the workflow condition evaluator.
// Kept out of server.mjs so the rules can be tested without booting a server.

const BLOCKED_PATH_KEYS = new Set(["__proto__", "constructor", "prototype"]);

export function lookup(ctx, expr) {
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

export function render(tpl, ctx) {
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

export const UNRESOLVED = Symbol("unresolved");

export function operandNumber(v) {
  if (typeof v === "number") return Number.isFinite(v) ? v : NaN;
  if (typeof v !== "string") return NaN;
  const s = v.trim();
  // "1 2" is not a number. Only thousands separators may be removed.
  if (/\s/.test(s)) return NaN;
  const normalized = /^-?\d{1,3}(,\d{3})+(\.\d+)?$/.test(s) ? s.replace(/,/g, "") : s;
  if (!/^-?\d+(\.\d+)?$/.test(normalized)) return NaN;
  return Number(normalized);
}

export function operandValue(raw, ctx, allowLiteral) {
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

export function evalCondition(expr, ctx) {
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
