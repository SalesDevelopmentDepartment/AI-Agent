from __future__ import annotations

from pathlib import Path

from hp.interfaces.web.program_doc import render

OUT = Path("docs/program")


def cmd_docs(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in render(a.team).items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"Dokumen program ditulis ke {out}")


def register(sub) -> None:
    s = sub.add_parser("docs", help="tulis dokumen program dari katalog modul")
    s.add_argument("--out", default=str(OUT))
    s.add_argument("--team", default="config/team.json")
    s.set_defaults(f=cmd_docs)
