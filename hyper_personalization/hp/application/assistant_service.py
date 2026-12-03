from __future__ import annotations

import json

import numpy as np
import pandas as pd

from hp.domain.assistant import grounding
from hp.domain.assistant import intent as intents
from hp.domain.assistant import search
from hp.domain.recommendation.buy_it_again import recommend

UNDERSTAND = ("Anda membantu asisten belanja supermarket memahami permintaan pelanggan. Jawab hanya JSON dengan kunci "
              "intent dan query. intent salah satu dari: cari_produk, beli_lagi, penawaran, lainnya. query berisi "
              "kata kunci produk yang dicari dalam bahasa Indonesia, tanpa kata sapaan.")
ANSWER = ("Anda asisten belanja supermarket PEPITO. Tulis jawaban singkat dan ramah dalam bahasa Indonesia, maksimal "
          "empat kalimat, hanya berdasarkan FAKTA yang diberikan. Jangan menyebut produk, harga, stok, atau promo yang "
          "tidak ada di FAKTA. Bila FAKTA kosong, katakan dengan sopan bahwa belum ada yang cocok. Jawab hanya JSON "
          "dengan kunci answer.")
DEFAULTS = {"k": 5, "lookback_days": 365, "price_days": 90, "favourite_boost": 0.05, "batch": 64}


class Assistant:
    def __init__(self, products: pd.DataFrame, lines: pd.DataFrame, as_of, llm=None, index_store=None,
                 offers: pd.DataFrame | None = None, rules: dict | None = None):
        self.r = {**DEFAULTS, **(rules or {})}
        self.as_of = pd.Timestamp(as_of)
        self.lines, self.llm, self.store = lines, llm, index_store
        self.offers = offers if offers is not None else pd.DataFrame(columns=["account_id", "receipt_message"])
        recent = lines[(lines["ts"] < self.as_of) & (lines["ts"] >= self.as_of - pd.Timedelta(days=self.r["lookback_days"]))
                       & (lines["qty"] > 0)]
        active = set(recent["sku"].astype(str))
        self.products = products[products["sku"].astype(str).isin(active)].reset_index(drop=True)
        self.products["text"] = search.product_text(self.products)
        p = recent[recent["ts"] >= self.as_of - pd.Timedelta(days=self.r["price_days"])]
        self.price = (p.groupby("sku")["net_sales"].sum() / p.groupby("sku")["qty"].sum()).round(-2)
        self.vectors = None

    def _index(self) -> np.ndarray | None:
        if self.vectors is not None or self.llm is None or self.products.empty:
            return self.vectors
        key = search.catalog_key(self.products["text"], self.llm.embed_model)
        hit = self.store.load(key) if self.store else None
        if hit is not None and len(hit[0]) == len(self.products):
            self.vectors = search.normalise(hit[1])
            return self.vectors
        texts = self.products["text"].tolist()
        vecs = []
        for i in range(0, len(texts), int(self.r["batch"])):
            vecs += self.llm.embed(texts[i:i + int(self.r["batch"])])
        m = np.asarray(vecs, dtype=np.float32)
        if self.store:
            self.store.save(key, self.products["sku"].to_numpy(), m)
        self.vectors = search.normalise(m)
        return self.vectors

    def _understand(self, question: str) -> dict:
        if self.llm is not None:
            try:
                res = self.llm.chat_json(UNDERSTAND, question)
                res = {"intent": res.get("intent"), "query": str(res.get("query") or ""), "method": "llm"}
                if intents.valid(res):
                    return res
            except Exception:
                pass
        return intents.parse_rules(question)

    def _favourites(self, account_id: str) -> set:
        w = self.lines[(self.lines["account_id"].astype(str) == str(account_id)) & (self.lines["ts"] < self.as_of)]
        return set(w.groupby("category")["net_sales"].sum().sort_values(ascending=False).head(3).index.astype(str))

    def _item(self, sku: str) -> dict:
        row = self.products[self.products["sku"].astype(str) == str(sku)]
        text = row["text"].iloc[0] if len(row) else str(sku)
        price = self.price.get(sku)
        return {"sku": str(sku), "produk": text, "harga_rata_rata": float(price) if price == price and price is not None else None}

    def _search(self, query: str, fav: set) -> list[dict]:
        k = int(self.r["k"])
        try:
            m = self._index()
            q = np.asarray(self.llm.embed([query])[0], dtype=np.float32) if m is not None else None
        except Exception:
            m = q = None
        if m is not None:
            boost = self.products["category"].astype(str).isin(fav).to_numpy(float) * float(self.r["favourite_boost"])
            idx, _ = search.top_k(q, m, k, boost)
        else:
            words = [w for w in query.lower().split() if len(w) > 2]
            hits = self.products["text"].str.lower().apply(lambda t: sum(w in t for w in words))
            idx = hits[hits > 0].sort_values(ascending=False).index[:k]
        return [self._item(self.products.loc[i, "sku"]) for i in idx]

    def facts(self, account_id: str, question: str) -> dict:
        u = self._understand(question)
        fav = self._favourites(account_id)
        if u["intent"] == "beli_lagi":
            bia = recommend(self.lines, self.as_of, k=int(self.r["k"]))
            items = [self._item(s) for s in bia.loc[bia["account_id"].astype(str) == str(account_id), "sku"]]
        elif u["intent"] == "penawaran":
            mine = self.offers[self.offers["account_id"].astype(str) == str(account_id)]
            items = [{"penawaran": m} for m in mine["receipt_message"].tolist()]
        elif u["intent"] == "cari_produk":
            items = self._search(u["query"], fav)
        else:
            items = []
        return {"intent": u["intent"], "query": u["query"], "understand": u["method"], "items": items}

    def ask(self, account_id: str, question: str) -> dict:
        f = self.facts(account_id, question)
        answer, method = None, "template"
        if self.llm is not None:
            try:
                payload = json.dumps({"pertanyaan": question, "FAKTA": f["items"]}, ensure_ascii=False)
                answer = str(self.llm.chat_json(ANSWER, payload).get("answer") or "").strip() or None
                method = "llm" if answer else method
            except Exception:
                answer = None
        g = grounding.check(answer, f["items"], self.products["text"].tolist()) if answer else None
        if g is not None and not g["grounded"]:
            answer, method = None, "template_guard"
        if answer is None:
            answer = template(f)
        return {**f, "answer": answer, "answer_method": method, "grounding": g}


def evaluate(assistant: "Assistant", cases: list[tuple[str, str]]) -> dict:
    rows = []
    for account_id, question in cases:
        r = assistant.ask(account_id, question)
        g = r.get("grounding") or {}
        rows.append({"account_id": account_id, "question": question, "intent": r["intent"], "items": len(r["items"]),
                     "method": r["answer_method"], "llm_grounded": g.get("grounded") if g else None})
    df = pd.DataFrame(rows)
    llm = df[df["llm_grounded"].notna()]
    return {"cases": int(len(df)), "answered_with_facts": float((df["items"] > 0).mean()) if len(df) else 0.0,
            "llm_answers": int(len(llm)), "llm_grounded_share": float(llm["llm_grounded"].astype(bool).mean())
            if len(llm) else None, "guarded": int((df["method"] == "template_guard").sum()), "rows": df}


def template(f: dict) -> str:
    if not f["items"]:
        return "Maaf, belum ada yang cocok dengan permintaan Anda."
    if f["intent"] == "penawaran":
        return "Penawaran Anda saat ini: " + " ".join(i["penawaran"] for i in f["items"])
    names = ", ".join(i["produk"] for i in f["items"][:3])
    return f"Beberapa pilihan untuk Anda: {names}."
