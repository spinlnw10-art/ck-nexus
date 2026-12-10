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