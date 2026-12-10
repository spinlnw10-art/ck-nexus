import crypto from "node:crypto";
import dns from "node:dns/promises";
import net from "node:net";

export function csvCell(value) {
  const text = String(value ?? "");
  const safe = /^[\s\u0000-\u001f]*[=+\-@]/.test(text) ? "'" + text : text;
  return `"${safe.replace(/"/g, '""')}"`;
}

export function cookieSecureAttribute(env = process.env) {
  return env.HTTPS === "0" ? "" : "Secure; ";
}

export async function startScheduledWorkflows(workflows, start) {
  const started = [];
  for (const workflow of workflows) started.push(await start(workflow));
  return started;
}

// Constant-time compare so a shared secret cannot be guessed byte by byte from
// response timing. Length still matters, but a mismatch returns at once.
export function tokenEquals(given, expected) {
  const a = Buffer.from(String(given ?? ""), "utf8");
  const b = Buffer.from(String(expected ?? ""), "utf8");
  if (a.length === 0 || b.length === 0 || a.length !== b.length) return false;
  return crypto.timingSafeEqual(a, b);
}

const BLOCKED_HOSTNAMES = new Set([
  "localhost",
  "localhost.localdomain",
  "localhost4",
  "localhost6",
  "ip6-localhost",
  "metadata.google.internal",
]);

function isPrivateIPv4(ip) {
  const parts = ip.split(".").map(Number);
  if (parts.length !== 4 || parts.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return true;
  const [a, b] = parts;
  return (
    a === 0 ||
    a === 10 ||
    a === 127 ||
    (a === 100 && b >= 64 && b <= 127) || // carrier-grade NAT
    (a === 169 && b === 254) || // link-local, cloud metadata
    (a === 172 && b >= 16 && b <= 31) ||
    (a === 192 && b === 168) ||
    (a === 198 && (b === 18 || b === 19)) ||
    a >= 224 // multicast and reserved
  );
}

function isPrivateIPv6(ip) {
  const addr = ip.toLowerCase();
  if (addr === "::" || addr === "::1") return true;
  // IPv4-mapped form, e.g. ::ffff:127.0.0.1
  const mapped = addr.match(/^::ffff:(\d+\.\d+\.\d+\.\d+)$/);
  if (mapped) return isPrivateIPv4(mapped[1]);
  return (
    addr.startsWith("fc") || // unique local fc00::/7
    addr.startsWith("fd") ||
    addr.startsWith("fe8") || // link-local fe80::/10
    addr.startsWith("fe9") ||
    addr.startsWith("fea") ||
    addr.startsWith("feb") ||
    addr.startsWith("ff") // multicast
  );
}

function isBlockedAddress(ip) {
  const family = net.isIP(ip);
  if (family === 4) return isPrivateIPv4(ip);
  if (family === 6) return isPrivateIPv6(ip);
  return true;
}

/**
 * Reject tool URLs that point inside the network. A hostname is resolved first,
 * so a name that points at 10.x or 127.x cannot slip past a literal-only check.
 * `lookup` is injectable so the rule can be tested without real DNS.
 */
export async function assertPublicHttpUrl(target, lookup = dns.lookup) {
  let url;
  try {
    url = target instanceof URL ? target : new URL(String(target));
  } catch {
    throw new Error("Blocked tool URL: invalid URL");
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new Error(`Blocked tool URL: ${url.protocol}`);
  }
  const host = url.hostname.replace(/^\[|\]$/g, "").toLowerCase();
  if (!host) throw new Error("Blocked tool URL: empty host");
  if (BLOCKED_HOSTNAMES.has(host) || host.endsWith(".localhost") || host.endsWith(".internal")) {
    throw new Error("Blocked host (SSRF)");
  }
  if (net.isIP(host)) {
    if (isBlockedAddress(host)) throw new Error("Blocked private IP (SSRF)");
    return url.href;
  }
  let addresses;
  try {
    addresses = await lookup(host, { all: true });
  } catch {
    throw new Error("Blocked host (SSRF): DNS lookup failed");
  }
  const list = Array.isArray(addresses) ? addresses : [addresses];
  if (list.length === 0) throw new Error("Blocked host (SSRF): DNS lookup failed");
  for (const entry of list) {
    const ip = typeof entry === "string" ? entry : entry?.address;
    if (!ip || isBlockedAddress(ip)) throw new Error("Blocked private IP (SSRF)");
  }
  return url.href;
}
