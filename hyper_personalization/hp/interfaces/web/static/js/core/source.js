import { api } from "./dom.js";

export const SIM = "simulasi";
export const REAL = "nyata";
const cache = {};

function read(key, fallback) {
  try { return localStorage.getItem(key) || fallback; } catch (e) { return fallback; }
}

function write(key, value) {
  try { localStorage.setItem(key, value); } catch (e) { document.body.dataset.storageError = "1"; }
}

export const source = () => (read("pdi-source", SIM) === REAL ? REAL : SIM);
export const setSource = (v) => write("pdi-source", v === REAL ? REAL : SIM);
export const scenarioPref = () => read("pdi-scenario", "");
export const setScenario = (v) => write("pdi-scenario", v);

export const scenarios = () => (cache.s ??= api("/api/sim/scenarios"));

export async function simulation() {
  const sc = await scenarios();
  if (!sc.available) return { available: false, scenarios: sc };
  const names = sc.scenarios.map((s) => s.name);
  const pref = scenarioPref();
  const chosen = names.includes(pref) ? pref : (names.includes("dasar") ? "dasar" : names[0]);
  const q = `?scenario=${encodeURIComponent(chosen)}`;
  const store = {
    world: () => (cache["w" + q] ??= api(`/api/sim/world${q}`)),
    members: () => (cache["m" + q] ??= api(`/api/sim/members${q}`)),
    scenarios,
  };
  return { available: true, scenarios: sc, scenario: chosen, store, world: await store.world() };
}
