from __future__ import annotations

from pathlib import Path

from hp.interfaces.web.engines import catalog
from hp.interfaces.web.progress import branch_name, load_team

GENERATED = "Dokumen ini dihasilkan dari katalog modul (`hp/interfaces/web/engines/catalog/`) dan `config/team.json`. Jangan diubah langsung: ubah katalog, lalu jalankan `uv run hp docs`."

PRINCIPLES = [
    ("Mesin memutuskan, tim mengeksekusi", "Manajemen hanya menetapkan batas governance satu kali. Parameter keputusan (kategori, diskon, target, ukuran sampel) diturunkan mesin dari data, bukan diminta ke Finance atau tim lain."),
    ("Bukti sebelum skala", "Setiap mesin aksi wajib membuktikan dampaknya lewat eksperimen acak sebelum masuk produksi. Ukuran keberhasilan adalah tambahan kontribusi bersih per member target, bukan klik atau penukaran voucher."),
    ("Metodologi terkunci", "Randomisasi berstrata dengan HMAC, ITT, CUPED, dua tahap O'Brien-Fleming, gatekeeping, dan aturan keputusan ditetapkan sebelum hasil terlihat."),
    ("Shadow dulu", "Mesin berjalan di data nyata tanpa eksekusi sampai kriteria Tahap 2 terpenuhi. Pilot live baru dimulai setelah Tahap 1 dan 2 selesai."),
    ("Kompleksitas hanya bila terbukti", "Model kompleks (uplift, propensity, bandit, MILP, LLM) ditunda sampai pemicunya terpenuhi dan terbukti mengalahkan baseline yang lebih sederhana."),
    ("Pembanding jangka panjang", "Global holdout 10% tidak pernah menerima offer personal, untuk mengukur nilai kumulatif dan perilaku menunggu diskon."),
    ("Aman dan dapat diaudit", "Kredensial hanya lewat environment variable, SQL Server hanya dibaca, UI hanya menampilkan agregat tanpa PII, setiap keputusan dan perubahan governance tercatat."),
]

PHASE_STATE = {"partial": "Sebagian", "now": "Berjalan", "next": "Berikutnya", "": "Belum dimulai"}


def _bullets(items) -> list[str]:
    return [f"- {x}" for x in items] or ["- —"]


def _cell(text: str) -> str:
    return str(text).replace("|", "/")


def _layer_file(i: int, layer: dict) -> str:
    return f"{i + 1}_{layer['id']}.md"


def _next(m: dict) -> str:
    if m["pending"]:
        return m["pending"][0]
    if m.get("blocked"):
        return f"Menunggu: {m['blocked'][0]}"
    if m["trigger"]:
        return f"Menunggu pemicu: {m['trigger']}"
    if m["status"] == "planned":
        return f"Belum dimulai: bangun alur {' → '.join(f['name'] for f in m['flow'])}"
    return "Pemeliharaan"


def _module(m: dict, data: dict, team: dict) -> list[str]:
    phase = next((ph for ph in data["phases"] if ph["no"] == m["phase_no"]), None)
    names = {e["id"]: f"{e['code']} {e['name']}" for e in data["engines"]}
    status = {s["id"]: s["label"] for s in data["statuses"]}
    used_by = [names[e["id"]] for e in data["engines"] if m["id"] in e["deps"]]
    lines = [f"### {m['code']} · {m['name']}", "",
             "| | |", "|---|---|",
             f"| Tahap | {m['phase_no']} · {phase['name'] if phase else ''} |", f"| Status | {status.get(m['status'], m['status'])} |",
             f"| Penanggung jawab | {team['assignments'].get(m['id'], 'Belum ditetapkan')} |",
             f"| Branch | `{branch_name(m)}` |", f"| Ukuran keberhasilan | {_cell(m['metric'])} |",
             f"| Kanal atau pemakai | {_cell(m['channel'])} |",
             f"| Bergantung pada | {', '.join(names[d] for d in m['deps']) or 'tidak ada'} |",
             f"| Dipakai oleh | {', '.join(used_by) or 'tidak ada'} |", "",
             f"**Pertanyaan bisnis:** {m['question']}", "", m["summary"], "",
             "**Alur kerja**", ""]
    lines += [f"{n}. **{f['name']}**: {f['desc']}" for n, f in enumerate(m["flow"], 1)]
    lines += ["", "**Data yang dibutuhkan**", "", *_bullets(m["inputs"]), "", "**Keluaran**", "", *_bullets(m["outputs"])]
    if m["built"]:
        lines += ["", "**Sudah dibangun**", "", *_bullets(m["built"])]
    if m["pending"]:
        lines += ["", "**Yang harus dikerjakan**", "", *[f"- [ ] {x}" for x in m["pending"]]]
    if m.get("blocked"):
        lines += ["", "**Menunggu pihak luar**", "", *_bullets(m["blocked"])]
    if m["trigger"]:
        lines += ["", f"**Pemicu untuk mulai:** {m['trigger']}"]
    if phase:
        lines += ["", f"**Kriteria selesai Tahap {phase['no']}:** {phase['exit']}"]
    lines += ["",
              "**Dasar kesepakatan**", "", *_bullets(m["source"]), ""]
    return lines


def _layer(i: int, layer: dict, data: dict, team: dict) -> str:
    mods = [m for m in data["engines"] if m["layer"] == layer["id"]]
    lines = [f"# {i + 1}. {layer['name']}", "", f"> {GENERATED}", "", layer["desc"], "",
             f"Rujukan dokumen strategi: {layer['ref']}. Jumlah modul: {len(mods)}.", "",
             "[Kembali ke ringkasan program](README.md)", ""]
    for m in mods:
        lines += _module(m, data, team)
    return "\n".join(lines).rstrip() + "\n"


def _owner_table(data: dict, team: dict, owner: str) -> list[str]:
    mods = sorted((m for m in data["engines"] if team["assignments"].get(m["id"]) == owner),
                  key=lambda m: (m["phase_no"], m["code"]))
    status = {s["id"]: s["label"] for s in data["statuses"]}
    rows = ["| Tahap | Modul | Status | Pekerjaan berikutnya |", "|---|---|---|---|"]
    for m in mods:
        rows.append(f"| {m['phase_no']} | {m['code']} {_cell(m['name'])} | {status.get(m['status'], m['status'])} | {_cell(_next(m))} |")
    return rows


def _readme(data: dict, team: dict, ui: bool = False) -> str:
    eng = data["engines"]
    status = {s["id"]: s["label"] for s in data["statuses"]}
    lines = [] if ui else ["# Program Hyper-Personalization PEPITO", "", f"> {GENERATED}", ""]
    lines += [
             "Dokumen ini adalah ruang lingkup yang disepakati: semua modul yang akan dibangun, urutan pembangunannya, "
             "kriteria selesai setiap tahap, dan pembagian kerja tim. Sumbernya adalah dokumen strategi "
             "`Hyper_Personalization_Retail_Strategy_ML_AI_PEPITO_Internal_Development.docx` dan kesepakatan diskusi "
             "yang tercatat di [decision log](../00_decision_log.md).", "",
             f"Total {len(eng)} modul dalam {len(data['layers'])} lapisan.", "", "## Prinsip yang disepakati", ""]
    lines += [f"{n}. **{t}**. {d}" for n, (t, d) in enumerate(PRINCIPLES, 1)]
    lines += ["", "## Lapisan dan modul", "", "| Lapisan | Modul |" + ("" if ui else " Rincian |"), "|---|---|" + ("" if ui else "---|")]
    for i, lay in enumerate(data["layers"]):
        mods = [m for m in eng if m["layer"] == lay["id"]]
        link = "" if ui else f" [{_layer_file(i, lay)}]({_layer_file(i, lay)}) |"
        lines.append(f"| {i + 1}. {lay['name']} | {', '.join(m['code'] for m in mods)} |{link}")
    lines += ["", "## Status saat ini", "", "| Status | Jumlah |", "|---|---|"]
    lines += [f"| {s['label']} | {sum(m['status'] == s['id'] for m in eng)} |" for s in data["statuses"]]
    lines += ["", "## Roadmap", "", "Tahap berikutnya dimulai saat kriteria selesai tahap sebelumnya terpenuhi, bukan berdasarkan jadwal.", ""]
    for ph in data["phases"]:
        mods = [m for m in eng if m["phase_no"] == ph["no"]]
        lines += [f"### Tahap {ph['no']} · {ph['name']} ({PHASE_STATE.get(ph['state'], ph['state'])})", "",
                  f"Fokus: {ph['focus']}", "", f"**Selesai jika:** {ph['exit']}", "",
                  "| Modul | Status | Penanggung jawab |", "|---|---|---|"]
        lines += [f"| {m['code']} {_cell(m['name'])} | {status.get(m['status'], m['status'])} | {team['assignments'].get(m['id'], 'Belum ditetapkan')} |" for m in mods]
        lines.append("")
    lines += ["## Pembagian kerja", ""]
    for mem in team["members"]:
        n = sum(v == mem["name"] for v in team["assignments"].values())
        lines += [f"### {mem['name']} · {n} modul", "", mem.get("focus", ""), "", *_owner_table(data, team, mem["name"]), ""]
    lines += ["Pekerjaan dikerjakan berurutan per tahap. Modul di tahap yang belum dimulai tidak dikerjakan sebelum "
              "kriteria tahap sebelumnya terpenuhi, kecuali persiapan data yang menjadi dependensinya.", "",
              "## Cara mengerjakan", "",
              "Alur branch, commit, dan pull request: [06_alur_kerja_tim.md](../06_alur_kerja_tim.md). "
              "Persiapan developer: [07_onboarding_developer.md](../07_onboarding_developer.md). "
              "Setiap pull request yang menyelesaikan pekerjaan memindahkan butir dari `pending` ke `built` di katalog, "
              "lalu menjalankan `uv run hp docs` agar dokumen ini ikut diperbarui.", ""]
    return "\n".join(lines).rstrip() + "\n"


def render(team_path: str | Path = "config/team.json") -> dict[str, str]:
    data = catalog.current()
    team = load_team(team_path)
    files = {"README.md": _readme(data, team)}
    for i, lay in enumerate(data["layers"]):
        files[_layer_file(i, lay)] = _layer(i, lay, data, team)
    return files


def module_markdown(module_id: str, team_path: str | Path | None = None) -> str:
    data = catalog.current()
    m = next((e for e in data["engines"] if e["id"] == module_id), None)
    if m is None:
        raise FileNotFoundError(f"modul {module_id}")
    return "\n".join(_module(m, data, load_team(team_path))[2:]).rstrip() + "\n"


def overview_markdown(team_path: str | Path | None = None) -> str:
    return _readme(catalog.current(), load_team(team_path), ui=True)
