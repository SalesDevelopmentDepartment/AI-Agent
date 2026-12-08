from __future__ import annotations

import pandas as pd

from hp.domain.offer.payloads import offer_payload, sku_stock_plan, store_stock_plan
from hp.domain.recommendation.buy_it_again import recommend
from hp.domain.winback.policy import is_all

SUMMARY = "management__summary.md"


def launch_files(*, exp_id: str, cohort: int, cfg: dict, recipients: pd.DataFrame, experiment_accounts: pd.DataFrame,
                 accounts: pd.DataFrame, lines: pd.DataFrame, t0, eval_date, face_value_max: float, rationale: str,
                 design_row: dict, bia_half_life: float = 30.0) -> dict:
    t0 = pd.Timestamp(t0)
    offer, w = cfg["offer"], cfg["windows"]
    pay = offer_payload(recipients, offer, exp_id, t0, w["treatment_days"], cohort)
    bia = recommend(lines, t0, k=10, half_life_days=bia_half_life)
    bia = bia[bia["account_id"].isin(set(experiment_accounts["account_id"]))]
    basket = is_all(offer["category"])
    personal = offer.get("unit") == "sku" and "sku" in pay
    if personal:
        stock = sku_stock_plan(pay, accounts, lines, t0, w["treatment_days"], offer["max_units_per_voucher"])
    elif basket:
        stock = pd.DataFrame(columns=["store_id", "vouchers"])
    else:
        stock = store_stock_plan(recipients, accounts, lines, offer["category"], t0, w["treatment_days"],
                                 offer["max_units_per_voucher"])
    liability = len(pay) * face_value_max
    fin = {"experiment_id": exp_id, "cohort": cohort, "vouchers": len(pay),
           "max_discount_liability_rp": round(liability), "funding_source": offer.get("funding_source", "retailer"),
           "voucher_valid": [pay["valid_from"].min() if len(pay) else None, pay["valid_to"].max() if len(pay) else None],
           "evaluation_date": str(pd.Timestamp(eval_date).date())}
    tight = [] if basket else sorted(set(stock.loc[stock["required_cover_vs_baseline"] > 1.5, "store_id"].astype(str)))
    cap = f"maks potongan Rp{offer['max_discount_rp']:,.0f}" if offer.get("max_discount_rp") else         f"maks {offer['max_units_per_voucher']} unit"
    what = (f"- Voucher belanja semua kategori | diskon {offer['discount_pct']}% | {cap}, sekali pakai" if basket else
            f"- Kategori: {offer['category']} | diskon {offer['discount_pct']}% | {cap}, sekali pakai")
    if personal:
        what = (f"- Voucher SKU personal: 1 SKU yang paling sering dibeli tiap member (kolom `sku` di payload), "
                f"hanya untuk member yang sedang telat dari jadwal beli SKU itu | diskon {offer['discount_pct']}% | "
                f"{cap}, sekali pakai | {pay['sku'].nunique():,} SKU berbeda")
        if "source" in pay:
            n = pay["source"].value_counts()
            what = (f"- Voucher produk baru: 1 SKU dari kategori yang belum pernah dibeli member (kolom `sku`), "
                    f"pelengkap dari belanja rutinnya {int(n.get('complement', 0)):,} member, penemuan dari pembeli "
                    f"serupa {int(n.get('discovery', 0)):,} member | diskon {offer['discount_pct']}% | {cap}, "
                    f"sekali pakai | {pay['sku'].nunique():,} SKU berbeda")
    if personal and "anchor_sku" in pay:
        what = (f"- Voucher pengganti: SKU favorit member sedang kosong di toko langganannya (kolom `anchor_sku`); "
                f"ditawarkan 1 SKU pengganti yang tersedia di toko itu (kolom `sku`) | diskon {offer['discount_pct']}% | "
                f"{cap}, sekali pakai | {pay['sku'].nunique():,} SKU berbeda")
    if offer.get("benefit") == "points" and personal:
        what = (f"- Poin {offer['discount_pct']}% untuk 1 SKU favorit tiap member (kolom `sku` di payload), hanya untuk "
                f"member yang hampir pasti membeli tetapi mulai goyah (bukan diskon; poin dicatat di akun loyalty) | "
                f"{cap} | {pay['sku'].nunique():,} SKU berbeda")
    elif offer.get("benefit") == "points":
        what = (f"- Poin {offer['discount_pct']}% dari belanja kategori {offer['category']} (bukan diskon; poin dicatat "
                f"di akun loyalty), {cap}, sekali pakai")
    elif float(offer.get("discount_pct") or 0) == 0:
        what = f"- Pengingat beli ulang kategori {offer['category']} (tanpa diskon, tanpa voucher)"
    if offer.get("supplier"):
        what += (f" | didanai supplier {offer['supplier']} ({float(offer.get('funded_share') or 0):.0%}), promo supplier "
                 f"{offer.get('supplier_promo_id')}")
    if offer.get("bundle_with"):
        what += f" | berlaku hanya bila dibeli bersama kategori {offer['bundle_with']} dalam satu transaksi"
    stock_line = ("- **Store Ops**: tidak ada rencana stok khusus; voucher berlaku untuk semua kategori." if basket else
                  "- **Store Ops**: siapkan stok sesuai `store_ops__stock_plan.csv`"
                  + (" (per toko x SKU)" if personal else "")
                  + (f"; toko dengan kebutuhan > 1,5x baseline: {', '.join(tight)}" if tight else "") + ".")
    md = [f"# Keputusan mesin: LAUNCH {exp_id} cohort {cohort}", "",
          f"**Alasan:** {rationale}", "",
          what,
          f"- Desain: {design_row['design']} | MDE theta_H Rp{design_row['MDE_theta_H']:,.0f} | MDE delta_HL Rp{design_row['MDE_delta_HL']:,.0f}",
          f"- Account dalam cohort: {len(experiment_accounts):,} | penerima voucher: {len(pay):,}",
          f"- Evaluasi otomatis: {fin['evaluation_date']}",
          f"- Buy It Again: half-life recency {bia_half_life:g} hari, hasil backtest mesin", "",
          "## Tindakan per tim", "",
          f"- **App team**: tayangkan `app_team__offer_payload_RESTRICTED.csv` ({len(pay):,} voucher) mulai {t0:%Y-%m-%d}; "
          "Buy It Again dari `app_team__buy_it_again_RESTRICTED.csv` untuk semua account (semua kelompok sama). "
          "Sinkronkan ke loyalty memakai `voucher_id` sebagai `VOUCHER_CODE`, dan catat event `viewed` ke "
          "`ml_stg.hp_offer_exposure` dengan `voucher_id` yang sama.",
          f"- **POS / IT**: buat promo POS khusus eksperimen `{exp_id}` (voucher terikat account, sekali pakai, "
          f"{cap}), lalu catat `promo_id`-nya di `config/activation.json` agar mesin membaca penukaran.",
          stock_line,
          f"- **Finance**: catat eksposur maksimum Rp{liability:,.0f} (`finance__exposure.json`).",
          ("- **Marketing/CRM**: jangan mengirim promo reaktivasi lewat kanal lain ke account dalam eksperimen."
           if basket else
           "- **Marketing/CRM**: jangan mengirim promo kategori ini lewat kanal lain ke account dalam eksperimen.")]
    return {"app_team__offer_payload_RESTRICTED.csv": pay, "app_team__buy_it_again_RESTRICTED.csv": bia,
            "store_ops__stock_plan.csv": stock, "finance__exposure.json": fin, SUMMARY: "\n".join(md) + "\n"}


def decision_files(*, exp_id: str, code: str, explanation: str, report_md: str, next_actions: list[str],
                   warning: str | None = None) -> dict:
    md = [f"# Keputusan mesin: {code} ({exp_id})", "", explanation, ""]
    if warning:
        md += [f"> {warning}", ""]
    md += ["## Tindakan berikutnya", ""] + [f"- {a}" for a in next_actions]
    return {SUMMARY: "\n".join(md) + "\n", "data_science__evaluation_report.md": report_md}


def status_files(title: str, lines_md: list[str]) -> dict:
    return {SUMMARY: "\n".join([f"# {title}", ""] + lines_md) + "\n"}
