const LIVE = { promotion: () => import("./promotion/index.js"), winback: () => import("./winback/index.js") };

export async function loadEngine(meta) {
  if (meta.live && LIVE[meta.id]) return LIVE[meta.id]();
  return import("./planned.js");
}
