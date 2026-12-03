const program = () => import("./program/index.js");
const LIVE = { promotion: () => import("./promotion/index.js"), winback: () => import("./winback/index.js"),
  complement: program, discovery: program, bundle: program, replenishment: program, loyalty: program, supplier: program };

export async function loadEngine(meta) {
  if (meta.live && LIVE[meta.id]) return LIVE[meta.id]();
  return import("./planned.js");
}
