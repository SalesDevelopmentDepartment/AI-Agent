import numpy as np
import pandas as pd

from hp.application.assistant_service import Assistant, template
from hp.domain.assistant import intent, search
from hp.infrastructure.assistant.index_store import IndexStore

AS_OF = "2026-06-01"
WORDS = ["kopi", "susu", "sabun"]


class FakeLLM:
    embed_model = "fake"

    def __init__(self, understand=None, answer="Ini pilihan untuk Anda: Susu UHT.", fail=False):
        self.understand, self.answer, self.fail, self.embeds = understand, answer, fail, 0

    def embed(self, texts):
        self.embeds += 1
        return [[float(w in t.lower()) + 0.01 for w in WORDS] for t in texts]

    def chat_json(self, system, user):
        if self.fail:
            raise TimeoutError("server mati")
        return {"answer": self.answer} if "FAKTA" in system else self.understand


def _data():
    products = pd.DataFrame({"sku": ["K1", "S1", "B1"], "category": ["010-KOPI", "011-SUSU", "046-SABUN"],
                             "name": ["Kopi Bubuk", "Susu UHT", "Sabun Cair"]})
    rows = [("A", "T1", "K1", "010-KOPI"), ("A", "T2", "K1", "010-KOPI"), ("B", "T3", "S1", "011-SUSU"),
            ("B", "T4", "B1", "046-SABUN")]
    lines = pd.DataFrame([{"account_id": a, "txn_id": t, "sku": s, "category": c, "qty": 1.0, "net_sales": 30000.0,
                           "ts": pd.Timestamp("2026-05-20"), "date": pd.Timestamp("2026-05-20")} for a, t, s, c in rows])
    return products, lines


def test_rule_intents():
    assert intent.parse_rules("ada diskon kopi?")["intent"] == "penawaran"
    assert intent.parse_rules("beli lagi yang biasa")["intent"] == "beli_lagi"
    r = intent.parse_rules("saya butuh susu")
    assert r["intent"] == "cari_produk" and r["query"] == "susu"
    assert search.product_text(_data()[0]).iloc[0] == "Kopi Bubuk | KOPI"


def test_semantic_search_uses_cached_index(tmp_path):
    products, lines = _data()
    llm = FakeLLM({"intent": "cari_produk", "query": "susu"})
    bot = Assistant(products, lines, AS_OF, llm, IndexStore(tmp_path))
    r = bot.ask("A", "saya cari susu")
    assert r["items"][0]["sku"] == "S1" and r["answer_method"] == "llm" and r["items"][0]["harga_rata_rata"] == 30000
    first = llm.embeds
    Assistant(products, lines, AS_OF, llm, IndexStore(tmp_path)).ask("A", "saya cari susu")
    assert llm.embeds == first + 1


def test_falls_back_to_rules_and_template_when_llm_down(tmp_path):
    products, lines = _data()
    down = FakeLLM(fail=True)
    down.embed = lambda texts: (_ for _ in ()).throw(TimeoutError())
    r = Assistant(products, lines, AS_OF, down, IndexStore(tmp_path)).ask("A", "saya butuh sabun")
    assert r["items"][0]["sku"] == "B1" and r["answer_method"] == "template"
    bot = Assistant(products, lines, AS_OF, None, None)
    r = bot.ask("A", "saya butuh sabun")
    assert r["understand"] == "aturan" and r["items"][0]["sku"] == "B1" and r["answer_method"] == "template"
    offers = pd.DataFrame({"account_id": ["A"], "receipt_message": ["Voucher 5% untuk kopi"]})
    r = Assistant(products, lines, AS_OF, None, None, offers).ask("A", "ada promo?")
    assert r["intent"] == "penawaran" and "Voucher 5%" in r["answer"]
    assert template({"intent": "cari_produk", "items": []}).startswith("Maaf")


def test_invalid_llm_understanding_is_replaced():
    products, lines = _data()
    bot = Assistant(products, lines, AS_OF, FakeLLM({"intent": "jualan", "query": 5}), None)
    assert bot.facts("A", "beli lagi yang biasa")["understand"] == "aturan"
    assert np.isclose(search.normalise(np.array([[3.0, 4.0]])), [[0.6, 0.8]]).all()


def test_grounding_rejects_invented_prices_and_products():
    from hp.domain.assistant import grounding
    items = [{"produk": "susu uht coklat 1l", "harga_rata_rata": 18500.0}]
    ok = grounding.check("Coba Susu UHT coklat 1L, sekitar Rp18.500.", items)
    assert ok["grounded"] and ok["mentioned"] == 1
    bad = grounding.check("Coba susu uht coklat 1l, hanya Rp9.900!", items)
    assert not bad["grounded"] and bad["bad_prices"] == [9900]
    alien = grounding.check("Coba susu uht coklat 1l atau keju cheddar slice.", items, ["keju cheddar slice", "susu uht coklat 1l"])
    assert not alien["grounded"] and alien["foreign_products"]
    assert grounding.check("Maaf, belum ada yang cocok.", [])["grounded"]


def test_ungrounded_llm_answer_falls_back_to_template(tmp_path):
    products, lines = _data()
    llm = FakeLLM({"intent": "cari_produk", "query": "susu"}, answer="Coba Susu UHT, cuma Rp5.000 hari ini.")
    r = Assistant(products, lines, AS_OF, llm, IndexStore(tmp_path)).ask("A", "saya cari susu")
    assert r["answer_method"] == "template_guard" and r["grounding"]["bad_prices"] == [5000]
