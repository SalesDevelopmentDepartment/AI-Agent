from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from hp.application import pos_service, service_desk
from hp.domain.service import review
from hp.infrastructure.llm.ollama import OllamaClient
from hp.interfaces.cli.engine_commands import _common, load_source
from hp.interfaces.cli.instore_commands import storages


def cmd_classify_feedback(a):
    df = pd.read_csv(a.input, dtype=str)
    llm = None if a.no_llm else OllamaClient.from_settings()
    texts = df[a.text_col].fillna("").tolist()
    out = service_desk.classify(texts, llm)
    dest = Path(a.out)
    dest.mkdir(parents=True, exist_ok=True)
    out.to_csv(dest / "service__feedback_classified.csv", index=False)
    summ = service_desk.summary(out)
    summ.to_csv(dest / "service__feedback_themes.csv", index=False)
    q = review.queue(out, service_desk.classify(texts, None))
    q.to_csv(dest / "service__review_queue.csv", index=False)
    print(f"Antrean review: {len(q):,} feedback (prioritas 1: {int((q['priority'] == 1).sum()):,})")
    print(summ.to_string(index=False))
    print(f"{len(out):,} feedback, metode: {out['method'].value_counts().to_dict()} -> {dest}")


def cmd_staff_card(a):
    _, lines, _ = load_source(a)
    active = pos_service.active_offers(storages(a.simulate), a.as_of)
    print(json.dumps(service_desk.staff_card(a.account, lines, a.as_of, active), ensure_ascii=False, indent=2))


def register(sub) -> None:
    s = sub.add_parser("classify-feedback", help="SRV: tema dan sentimen feedback pelanggan (Ollama, cadangan aturan)")
    s.add_argument("--input", required=True, help="CSV feedback")
    s.add_argument("--text-col", default="text")
    s.add_argument("--no-llm", action="store_true", help="hanya aturan kata kunci")
    s.add_argument("--out", default="outputs/service")
    s.set_defaults(f=cmd_classify_feedback)
    s = sub.add_parser("staff-card", help="SRV: kartu konteks minimum untuk staf layanan")
    _common(s, "outputs/shadow")
    s.add_argument("--account", required=True)
    s.add_argument("--simulate", action="store_true")
    s.set_defaults(f=cmd_staff_card)
