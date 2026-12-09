import { esc, fmtDate } from "./core/dom.js";
import { tip } from "./core/ui.js";

const initials = (name) => String(name || "").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");

export function people(pr) {
  return [...new Set([pr.owner, ...pr.authors].filter(Boolean))];
}

export function tileBadge(e) {
  const pr = e.progress;
  if (!pr) return "";
  const who = people(pr);
  const av = who.map((n) => `<span class="av ${n === pr.owner && pr.owner_no ? `own-${pr.owner_no}` : ""}" title="${esc(n)}">${esc(initials(n))}</span>`).join("");
  return pr.active || who.length ? `<div class="mt-t">${pr.active ? `<span class="wip">Dikerjakan · ${pr.ahead} commit</span>` : "<span></span>"}<span class="avs">${av}</span></div>` : "";
}

const where = (x) => x.where === "main" ? (x.pr ? `PR #${esc(x.pr)}` : "main") : "branch";

export function activityCard(p) {
  const t = p.team || {};
  const active = p.engines.filter((e) => e.progress && e.progress.active);
  const byId = Object.fromEntries(p.engines.map((e) => [e.id, e]));
  const feed = (t.feed || []).map((x) => `<a class="act" href="#/engine/${x.module}"><span class="code">${esc(x.code)}</span>
    <span class="act-t"><b>${esc(x.text)}</b><span>${esc(byId[x.module]?.name || "")} · ${esc(x.by)} · ${fmtDate(x.at)}</span></span>
    <span class="act-w ${x.where === "main" ? "on-main" : ""}">${where(x)}</span></a>`).join("");
  const empty = t.git ? "Belum ada commit yang diberi kode modul. Awali pesan commit dengan kode modul, misalnya [HLD], agar muncul di sini."
    : "Riwayat git tidak terbaca dari server ini.";
  const wip = active.length ? active.map((e) => `<a class="mlink st-${e.status}" href="#/engine/${e.id}"><span class="code">${esc(e.code)}</span>${esc(e.name)}</a>`).join("")
    : `<p class="muted small" style="margin:0">Belum ada branch modul dengan commit baru.</p>`;
  return `<div class="card"><div class="card-h"><h3>Aktivitas tim</h3>${tip("Dibaca langsung dari repo git: branch modul yang memiliki commit di luar main, commit berkode modul, dan pull request yang digabung.")}
    <span class="sub">${active.length} modul sedang dikerjakan${t.sync?.at ? ` · sinkron GitHub ${esc(t.sync.at.slice(11, 16))} (${esc(t.sync.note)})` : ""}</span></div>
    <div class="mlinks">${wip}</div>
    <div class="acts mt">${feed || `<p class="muted small" style="margin:0">${empty}</p>`}</div></div>`;
}

export function progressCard(m) {
  const pr = m.progress;
  if (!pr) return "";
  const who = people(pr);
  const hist = pr.history.map((x) => `<div class="act"><span class="act-t"><b>${esc(x.text)}</b><span>${esc(x.by)} · ${fmtDate(x.at)}</span></span>
    <span class="act-w on-main">${where(x)}</span></div>`).join("");
  const state = pr.active ? `Sedang dikerjakan · ${pr.ahead} commit belum digabung` : hist ? "Tidak ada pekerjaan terbuka" : "Belum dimulai";
  return `<div class="card mt"><div class="card-h"><h3>Tim & progres</h3>${tip("Diperbarui otomatis dari repo git. Pekerjaan modul ini dilakukan di branch-nya sendiri dan digabung ke main melalui pull request.")}
    <span class="sub">${esc(state)}</span></div>
    <div class="row cols-3 team-kv"><div><span>Penanggung jawab</span><b>${esc(pr.owner || "Belum ditetapkan")}</b></div>
      <div><span>Branch</span><code>${esc(pr.branch)}</code></div>
      <div><span>Kontributor</span><b>${who.length ? esc(who.join(", ")) : "—"}</b></div></div>
    <div class="acts mt">${hist || `<p class="muted small" style="margin:0">Belum ada perubahan modul ini di main. Awali pesan commit dengan <code>[${esc(m.code)}]</code>.</p>`}</div></div>`;
}
