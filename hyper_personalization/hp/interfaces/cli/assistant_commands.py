from __future__ import annotations

import json
import re
from pathlib import Path

from hp.application import pos_service
from hp.application.assistant_service import Assistant, evaluate
from hp.infrastructure.assistant.index_store import IndexStore
from hp.infrastructure.llm.ollama import OllamaClient, settings
from hp.interfaces.cli.engine_commands import _common, load_source
from hp.interfaces.cli.instore_commands import storages


def _names(a, products):
    col = settings().get("product_name_column")
    if a.source != "pg" or not col or not re.fullmatch(r"[a-z_][a-z0-9_]*", col):
        return products
    from hp.infrastructure.db.connections import pg_connect
    con = pg_connect(readonly=True)
    try:
        with con.cursor() as cur:
            cur.execute(f"SELECT item_code, {col} FROM core.dim_item")
            names = dict(cur.fetchall())
    finally:
        con.close()
    return products.assign(name=products["sku"].astype(str).map(names))


def cmd_ask(a):
    ds, lines, _ = load_source(a)
    llm = None if a.no_llm else OllamaClient.from_settings()
    offers = pos_service.active_offers(storages(a.simulate), a.as_of)
    bot = Assistant(_names(a, ds["products"]), lines, a.as_of, llm, IndexStore(a.index_dir), offers)
    print(json.dumps(bot.ask(a.account, a.question), ensure_ascii=False, indent=2))


QUESTIONS = ["cari susu untuk anak", "mau beli lagi yang biasa", "ada promo apa untuk saya", "cari minyak goreng",
             "snack untuk nonton"]


def cmd_assistant_eval(a):
    ds, lines, _ = load_source(a)
    llm = None if a.no_llm else OllamaClient.from_settings()
    offers = pos_service.active_offers(storages(a.simulate), a.as_of)
    bot = Assistant(_names(a, ds["products"]), lines, a.as_of, llm, IndexStore(a.index_dir), offers)
    ids = lines.loc[lines["account_id"].notna(), "account_id"].astype(str).drop_duplicates().sample(
        n=a.members, random_state=7)
    res = evaluate(bot, [(m, q) for m in ids for q in QUESTIONS])
    rows = res.pop("rows")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows.drop(columns=["account_id"]).to_csv(out / "assistant__evaluation.csv", index=False)
    print(json.dumps(res, ensure_ascii=False, indent=2))


def register(sub) -> None:
    s = sub.add_parser("ask", help="AST: asisten belanja (Ollama), jawaban dari data internal")
    _common(s, "outputs/shadow")
    s.add_argument("--account", required=True)
    s.add_argument("--question", required=True)
    s.add_argument("--simulate", action="store_true", help="baca voucher aktif dari folder status simulasi")
    s.add_argument("--no-llm", action="store_true", help="tanpa LLM: aturan kata kunci dan jawaban templat")
    s.add_argument("--index-dir", default="outputs/assistant")
    s.set_defaults(f=cmd_ask)
    s = sub.add_parser("assistant-eval", help="AST: evaluasi keterbumian jawaban pada fakta internal")
    _common(s, "outputs/shadow")
    s.add_argument("--members", type=int, default=20)
    s.add_argument("--simulate", action="store_true")
    s.add_argument("--no-llm", action="store_true")
    s.add_argument("--index-dir", default="outputs/assistant")
    s.add_argument("--out", default="outputs/assistant")
    s.set_defaults(f=cmd_assistant_eval)
