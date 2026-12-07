import { api, el, esc } from "./dom.js";
import { icon } from "./icons.js";
import { errorBox, loader, markdown } from "./ui.js";

function shell(heading) {
  const bg = el('<div class="modal-bg"></div>');
  const box = el(`<div class="modal" role="dialog" aria-modal="true"><div class="mh"><span class="mh-ic">${icon("info")}</span><h2>${esc(heading)}</h2>
    <button class="btn ghost" data-x title="Tutup" aria-label="Tutup">${icon("x")}</button></div><div class="mb">${loader("Membuka penjelasan")}</div></div>`);
  bg.appendChild(box);
  document.body.appendChild(bg);
  document.body.classList.add("modal-open");
  const close = () => {
    bg.remove();
    document.body.classList.remove("modal-open");
    document.removeEventListener("keydown", key);
    window.removeEventListener("hashchange", close);
  };
  const key = (ev) => { if (ev.key === "Escape") close(); };
  document.addEventListener("keydown", key);
  window.addEventListener("hashchange", close);
  bg.addEventListener("click", (ev) => { if (ev.target === bg) close(); });
  box.querySelector("[data-x]").onclick = close;
  box.querySelector("[data-x]").focus();
  return box;
}

export function openMarkdown(heading, md) {
  const box = shell(heading);
  box.querySelector(".mb").innerHTML = `<div class="md">${markdown(md)}</div>`;
}

export async function openDoc(path, heading) {
  const box = shell(heading);
  try {
    const d = await api(`/api/docs/${path}`);
    box.querySelector("h2").textContent = d.title;
    box.querySelector(".mb").innerHTML = `<div class="md">${markdown(d.markdown)}</div>`;
  } catch (e) {
    box.querySelector(".mb").innerHTML = errorBox(e);
  }
}

export function docButton(path, heading, label = "Penjelasan") {
  return `<button class="btn" data-doc="${esc(path)}" data-doc-title="${esc(heading)}">${icon("info")}${esc(label)}</button>`;
}

export function bindDocs(root) {
  root.querySelectorAll("[data-doc]").forEach((b) => b.addEventListener("click", (ev) => {
    ev.stopPropagation();
    ev.preventDefault();
    openDoc(b.dataset.doc, b.dataset.docTitle || "Penjelasan");
  }));
}
