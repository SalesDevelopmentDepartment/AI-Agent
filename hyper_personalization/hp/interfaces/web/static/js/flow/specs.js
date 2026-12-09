import { ACTION } from "./specs_action.js";
import { MORE } from "./specs_more.js";
import { REST_A } from "./specs_rest_a.js";
import { REST_B } from "./specs_rest_b.js";
import { REST_C } from "./specs_rest_c.js";
import { REST_D } from "./specs_rest_d.js";

const ALL = { ...ACTION, ...MORE, ...REST_A, ...REST_B, ...REST_C, ...REST_D };

const ALIAS = { discovery: "complement" };

function kindOf(name, i, n) {
  const s = name.toLowerCase();
  if (i === n - 1) return "output";
  if (/acak|undi|eksplor|alokasi adaptif|prior/.test(s)) return "random";
  if (/model|skor|prediksi|estimasi|uplift|klaster|pelajari/.test(s)) return "model";
  if (/cek|saring|gate|batas|cap|slot|guard|validasi|syarat|gerbang/.test(s)) return "gate";
  if (/data|sinkron|ekstrak|kumpul|baca|catat|profil|fitur/.test(s)) return "data";
  return "rule";
}

function generic(meta) {
  const flow = meta.flow || [];
  return {
    decides: (meta.outputs || []).join(" · ") || meta.summary, cadence: meta.phase, outcome: meta.metric, generic: true,
    inputs: (meta.inputs || []).map((x) => ({ icon: "db", name: x })),
    steps: flow.map((f, i) => ({ kind: kindOf(f.name, i, flow.length), title: f.name, what: f.desc, rules: [] })),
    outputs: (meta.outputs || []).map((x) => ({ icon: "send", name: x })),
    sleeps: meta.trigger ? [meta.trigger] : [],
  };
}

export function specFor(meta) {
  const key = ALIAS[meta.id] || meta.id;
  const base = ALL[key];
  const spec = base ? { ...base } : generic(meta);
  return { id: meta.id, code: meta.code, heading: "Alur kerja mesin", ...spec };
}
