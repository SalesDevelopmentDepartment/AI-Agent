export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export function num(v, d = 0) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  return Number(v).toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
}

export function rp(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  return "Rp" + num(v);
}

export function rpShort(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  const a = Math.abs(v);
  if (a >= 1e12) return "Rp" + num(v / 1e12, 2) + " T";
  if (a >= 1e9) return "Rp" + num(v / 1e9, 1) + " M";
  if (a >= 1e6) return "Rp" + num(v / 1e6, 1) + " jt";
  if (a >= 1e3) return "Rp" + num(v / 1e3, 1) + " rb";
  return rp(v);
}

export const pct = (v, d = 1) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : num(v * 100, d) + "%");

export function fmtDate(s) {
  if (!s) return "—";
  const d = new Date(s + (String(s).length === 10 ? "T00:00:00" : ""));
  return Number.isNaN(d.getTime()) ? s : d.toLocaleDateString("id-ID", { day: "numeric", month: "short", year: "numeric" });
}

export function title(s) {
  return String(s || "").replace(/^\d+-/, "").replace(/_/g, " ").toLowerCase().replace(/(^|[\s&/])\S/g, (m) => m.toUpperCase());
}

export function el(html) {
  const t = document.createElement("template");
  t.innerHTML = html.trim();
  return t.content.firstElementChild;
}

export function on(root, selector, event, fn) {
  root.querySelectorAll(selector).forEach((n) => n.addEventListener(event, (e) => fn(e, n)));
}

export function toast(msg) {
  const t = el(`<div class="toast">${esc(msg)}</div>`);
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 3200);
}

export async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const res = await fetch(path, opt);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}
