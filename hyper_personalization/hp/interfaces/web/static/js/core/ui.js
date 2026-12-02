import { esc } from "./dom.js";
import { icon } from "./icons.js";

export function tip(text) {
  return `<span class="tip" tabindex="0">${icon("info")}<span class="bubble">${text}</span></span>`;
}

export function kpi(label, value, note = "", help = "", accent = false) {
  return `<div class="kpi ${accent ? "accent" : ""}"><div class="l">${esc(label)}${help ? tip(help) : ""}</div><div class="v">${value}</div>${note ? `<div class="n">${note}</div>` : ""}</div>`;
}

export function card(titleText, body, opts = {}) {
  return `<div class="card ${opts.cls || ""}">${titleText ? `<div class="card-h"><h3>${esc(titleText)}</h3>${opts.help ? tip(opts.help) : ""}${opts.sub ? `<span class="sub">${opts.sub}</span>` : ""}</div>` : ""}${body}</div>`;
}

const TONE = { layak: "pos", GO: "pos", PASS: "pos", lolos: "pos", SCALE_UP_CONTROLLED: "pos", LAUNCH: "pos",
  NO_GO: "neg", FAIL: "neg", gagal: "neg", STOP_NEGATIVE: "neg", SUSPEND: "neg", STOP_NEGLIGIBLE: "neg",
  POSTPONE: "warn", UNDERPOWERED: "warn", REDESIGN_BELOW_HURDLE: "warn", shadow: "info", planned: "idle", built: "pos", partial: "gold", deferred: "warn" };

export function tone(status) {
  const s = String(status || "");
  if (TONE[s]) return TONE[s];
  if (s.startsWith("excluded")) return "idle";
  if (s.startsWith("efek") || s.startsWith("tidak") || s.startsWith("populasi") || s.startsWith("batas atas")) return "neg";
  return "warn";
}

const LABEL = { layak: "Layak diuji", GO: "Launch", NO_GO: "Tidak diluncurkan", POSTPONE: "Ditunda", shadow: "Shadow mode", planned: "Direncanakan",
  built: "Sudah dibangun", partial: "Sebagian dibangun", deferred: "Ditunda · ada pemicu" };

export function pill(status, text) {
  const s = String(status || "");
  let label = text || LABEL[s] || s;
  if (!text && s.startsWith("efek realistis")) label = "Tidak terdeteksi";
  if (!text && s.startsWith("batas atas")) label = "Mustahil terbukti";
  if (!text && s.startsWith("tidak ada diskon")) label = "Margin tidak cukup";
  if (!text && s.startsWith("excluded")) label = "Dikeluarkan";
  if (!text && s.startsWith("populasi")) label = "Populasi kecil";
  return `<span class="pill ${tone(s)}">${esc(label)}</span>`;
}

export function insight(heading, paragraphs, bullets = []) {
  return `<div class="insight"><div class="ic">${icon("spark")}</div><div><div class="t">${esc(heading)}</div>
    ${paragraphs.map((p) => `<p>${p}</p>`).join("")}${bullets.length ? `<ul>${bullets.map((b) => `<li>${b}</li>`).join("")}</ul>` : ""}</div></div>`;
}

export function table(rows, cols, opts = {}) {
  const head = cols.map((c) => `<th class="${c.num ? "num" : ""}">${esc(c.label)}${c.help ? " " + tip(c.help) : ""}</th>`).join("");
  const body = rows.map((r, i) => `<tr class="${opts.click ? "click" : ""} ${opts.selected === i ? "sel" : ""}" data-i="${i}">${cols.map((c) =>
    `<td class="${c.num ? "num" : ""}">${c.render ? c.render(r) : esc(r[c.key])}</td>`).join("")}</tr>`).join("");
  return `<div class="tbl-wrap"><table class="tbl"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

export const loader = (text) => `<div class="loader"><div class="spin"></div>${esc(text)}</div>`;
export const errorBox = (e) => `<div class="err">${esc(e.message || e)}</div>`;
export const pageHead = (question, heading) => `<div class="page-q">${esc(question)}</div><h2 class="page-title">${heading}</h2>`;

export function markdown(md) {
  const lines = String(md || "").split("\n");
  let out = "", list = "", tbl = false, head = false;
  const inl = (t) => esc(t).replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`(.+?)`/g, "<code>$1</code>");
  const close = () => { if (list) { out += `</${list}>`; list = ""; } if (tbl) { out += "</tbody></table></div>"; tbl = false; } };
  const open = (tag) => { if (list !== tag) { close(); out += `<${tag}>`; list = tag; } };
  for (const l of lines) {
    if (/^\|/.test(l)) {
      if (/^\|[\s|:]*-[-\s|:]*\|$/.test(l)) continue;
      const cells = l.split("|").slice(1, -1).map((c) => inl(c.trim()));
      if (!tbl) { close(); out += '<div class="tbl-wrap"><table class="tbl">'; tbl = true; head = true; }
      if (head) {
        head = false;
        out += cells.some(Boolean) ? `<thead><tr>${cells.map((c) => `<th>${c}</th>`).join("")}</tr></thead><tbody>` : "<tbody>";
      } else out += `<tr>${cells.map((c) => `<td>${c}</td>`).join("")}</tr>`;
    } else if (/^- \[[ x]\] /.test(l)) {
      open("ul");
      out += `<li class="todo ${l[3] === "x" ? "done" : ""}">${inl(l.slice(6))}</li>`;
    } else if (/^- /.test(l)) {
      open("ul");
      out += `<li>${inl(l.slice(2))}</li>`;
    } else if (/^\d+\. /.test(l)) {
      open("ol");
      out += `<li>${inl(l.replace(/^\d+\. /, ""))}</li>`;
    } else {
      close();
      if (/^#{1,2} /.test(l)) out += `<h3>${inl(l.replace(/^#+ /, ""))}</h3>`;
      else if (/^#{3,} /.test(l)) out += `<h4>${inl(l.replace(/^#+ /, ""))}</h4>`;
      else if (/^> /.test(l)) out += `<p class="muted small">${inl(l.slice(2))}</p>`;
      else if (l.trim()) out += `<p>${inl(l)}</p>`;
    }
  }
  close();
  return out;
}
