import pandas as pd

from hp.application import service_desk
from hp.domain.service import feedback


class FakeLLM:
    def __init__(self, answer=None, fail=False):
        self.answer, self.fail = answer, fail

    def chat_json(self, system, user):
        if self.fail:
            raise TimeoutError("server tidak terjangkau")
        return self.answer


def test_rules_find_theme_and_sentiment():
    assert feedback.classify_rules("Kasir jutek dan antri lama") == {"theme": "pelayanan", "sentiment": "negatif",
                                                                     "method": "aturan"}
    assert feedback.classify_rules("Buahnya segar, puas")["sentiment"] == "positif"
    assert feedback.classify_rules("ok")["theme"] == "lainnya"


def test_llm_answer_used_only_when_valid():
    texts = ["Voucher error di aplikasi"]
    ok = service_desk.classify(texts, FakeLLM({"theme": "aplikasi", "sentiment": "negatif"}))
    assert ok.loc[0, "method"] == "llm" and ok.loc[0, "theme"] == "aplikasi"
    bad = service_desk.classify(texts, FakeLLM({"theme": "cuaca", "sentiment": "marah"}))
    down = service_desk.classify(texts, FakeLLM(fail=True))
    assert bad.loc[0, "method"] == "aturan" and down.loc[0, "method"] == "aturan"
    assert set(service_desk.summary(pd.concat([ok, bad])).columns) == {"theme", "feedback", "negatif_share"}


def test_staff_card_has_minimum_data_only():
    lines = pd.DataFrame({"account_id": ["A1"] * 3, "txn_id": ["T1", "T2", "T3"], "category": ["KOPI", "KOPI", "ROTI"],
                          "net_sales": [50000.0, 40000.0, 10000.0],
                          "ts": pd.to_datetime(["2026-05-01", "2026-05-15", "2026-05-25"])})
    active = pd.DataFrame({"account_id": ["A1"], "receipt_message": ["Voucher 5% untuk kopi"]})
    card = service_desk.staff_card("A1", lines, "2026-06-01", active)
    assert card["kategori_favorit"][0] == "KOPI" and card["hari_sejak_kunjungan_terakhir"] == 7
    assert card["voucher_aktif"] == ["Voucher 5% untuk kopi"] and card["frekuensi"] == "jarang"
    assert set(card) == {"account_id", "available", "frekuensi", "kunjungan_12_bulan", "hari_sejak_kunjungan_terakhir",
                         "kategori_favorit", "voucher_aktif"}
    assert service_desk.staff_card("X", lines, "2026-06-01")["available"] is False


def test_review_queue_prioritises_food_safety_and_disagreement():
    from hp.domain.service import review
    df = pd.DataFrame({"text": ["anak saya keracunan setelah makan roti", "kasir jutek", "kasir lama", "kasir tidak ramah",
                                "harga mahal", "aplikasi bagus"],
                       "theme": ["kualitas_produk", "pelayanan", "pelayanan", "pelayanan", "promo", "aplikasi"],
                       "sentiment": ["negatif", "negatif", "negatif", "negatif", "negatif", "positif"],
                       "method": ["aturan", "aturan", "aturan", "aturan", "llm", "llm"]})
    rules = pd.DataFrame({"theme": ["kualitas_produk", "pelayanan", "pelayanan", "pelayanan", "harga", "aplikasi"]})
    q = review.queue(df, rules)
    assert q.iloc[0]["priority"] == 1 and "keamanan_pangan" in q.iloc[0]["reasons"]
    assert (q["reasons"].str.contains("negatif_berulang")).sum() == 3
    assert "klasifikasi_ragu" in q.loc[q["text"] == "harga mahal", "reasons"].iloc[0]
    assert "aplikasi bagus" not in set(q["text"])
