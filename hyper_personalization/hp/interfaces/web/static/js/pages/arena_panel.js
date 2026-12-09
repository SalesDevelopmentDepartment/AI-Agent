import { esc } from "../core/dom.js";
import { ENGINES, VALUE, WEIGHT, rupiah } from "./orkestrasi_logic.js";

export const SEGMENTS = [["Setia", 0.36], ["Rutin tanpa promo", 0.16], ["Menurun", 0.22], ["Baru", 0.15], ["Hilang", 0.11]];
export const CAP = { PRM: 240, WBK: 150, CMP: 150, BND: 100, LOY: 80, SUP: 70, AVR: 80 };
export const SPAWN = { PRM: 0.3, WBK: 0.16, CMP: 0.18, BND: 0.12, LOY: 0.1, SUP: 0.06, AVR: 0.1 };

export function allocMode(policy) {
  if (policy.mode === "nilai" && !policy.nboReady) return "antrean";
  return policy.mode;
}

export function bestFor(seg, awake) {
  const vals = ENGINES.map((e) => e.k).filter((k) => awake.has(k) && VALUE[seg][k] !== undefined).map((k) => [k, VALUE[seg][k]]);
  const best = vals.reduce((a, b) => (b[1] > a[1] ? b : a), ["", -Infinity]);
  return best[1] > 0 ? best : ["", best[1]];
}

function tanks(policy, awake) {
  return `<div class="ar-tanks">${ENGINES.map((e) => {
    const sleep = !awake.has(e.k), full = policy.full.includes(e.k);
    return `<div class="ar-tank ${sleep ? "sleep" : ""} ${full ? "full" : ""}" data-t="${e.k}"><div class="ar-tk"><i class="lvl"></i><b class="cap" title="Kuota daya uji × 1,2"></b></div>
      <span>${e.k}</span><em>${sleep ? "tidur" : full ? "penuh" : "0"}</em></div>`;
  }).join("")}</div>`;
}

function lanes(awake) {
  return `<div class="ar-lanes">${SEGMENTS.map(([s]) => {
    const [k, v] = bestFor(s, awake);
    return `<div class="ar-lane ${k ? "" : "none"}" data-t="${k ? `seg:${s}` : "none-seg"}"><span>${esc(s)}</span><b>${k || "Tanpa aksi"}</b><em>${k ? rupiah(v) : "semua ≤ 0"}</em><i>0</i></div>`;
  }).join("")}</div>`;
}

function doors(awake) {
  return `<div class="ar-doors">${ENGINES.map((e) => `<div class="ar-door ${awake.has(e.k) ? "" : "sleep"}" data-t="${e.k}"><span>${e.k}</span>
    <div class="ar-dbar"><i style="width:${Math.round(WEIGHT[e.k] * 100 * 2.4)}%"></i></div><em>${Math.round(WEIGHT[e.k] * 100)}%</em></div>`).join("")}</div>`;
}

const TITLE = {
  antrean: ["Antrean daya uji", "Setiap mesin mengisi wadahnya sampai kuota uji (× 1,2). Wadah penuh, member berikutnya dilepas."],
  nilai: ["Nilai per segmen (NBO)", "Setiap segmen diberi aksi bernilai tertinggi. Segmen yang semua nilainya ≤ 0 tidak diberi apa-apa."],
  adaptif: ["Adaptif (Thompson)", "Porsi setiap mesin bergeser pelan ke yang lebih baik, dengan porsi minimum 5%."],
};

export function sideHtml(policy, awake) {
  const mode = allocMode(policy);
  const [t, sub] = TITLE[mode];
  const note = policy.mode === "nilai" && !policy.nboReady ? `<div class="ar-note">NBO masih tidur (bukti &lt; 2 mesin), alokasi memakai antrean.</div>` : "";
  const body = mode === "antrean" ? tanks(policy, awake) : mode === "nilai" ? lanes(awake) : doors(awake);
  return `<div class="ar-alloc" data-mode="${mode}"><div class="ar-ah"><b>${esc(t)}</b><small>${esc(sub)}</small></div>${note}${body}</div>
    <div class="ar-outs"><div class="ar-out hold" data-t="none"><i></i><b>Tanpa aksi</b><em>0</em></div>
      <div class="ar-out ctrl" data-t="ctrl"><i></i><b>Pembanding & holdout</b><em>0</em></div></div>`;
}
