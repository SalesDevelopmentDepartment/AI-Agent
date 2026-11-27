from __future__ import annotations


def render(metrics: dict, gates: list[dict], title: str = "Phase 0 Readiness Report") -> str:
    def f(v):
        return f"{v:.1%}" if isinstance(v, float) and v <= 1 else (f"{v:,.1f}" if isinstance(v, float) else f"{v:,}")
    overall = ("NO-GO" if any(g["status"] == "FAIL" for g in gates)
               else "INCOMPLETE (ada threshold TBD)" if any(g["status"] == "TBD" for g in gates)
               else "GO")
    L = [f"# {title}", "", f"As-of: {metrics['as_of']} | Status keseluruhan: **{overall}**", "",
         "## Gate go/no-go", "", "| Gate | Nilai | Aturan | Jenis | Status |", "|---|---|---|---|---|"]
    L += [f"| {g['gate']} | {f(g['value'])} | {g['rule']} | {g['severity']} | {g['status']} |" for g in gates]
    h, i, c = metrics["history"], metrics["identity"], metrics["cogs"]
    L += ["", "## Data", "",
          f"- Histori: {h['start']} s.d. {h['end']} ({h['months']} bulan), Ramadan tercakup penuh: {h['ramadan_periods_fully_covered']}",
          f"- Transaksi teridentifikasi: {i['share_txn_identified']:.1%} transaksi, {i['share_sales_identified']:.1%} sales",
          f"- COGS tersedia: {c['share_lines_with_cogs']:.1%} line, {c['share_sales_with_cogs']:.1%} sales; diimputasi: {c['share_sales_cogs_imputed']:.1%} sales",
          f"- Supplier funding non-zero: {metrics['supplier_funding']['share_lines_nonzero']:.1%} line",
          f"- Duplikat: {metrics['quality']['duplicate_line_share']:.2%} | retur: {metrics['quality']['return_line_share']:.2%} | SKU tak dikenal: {metrics['quality']['unknown_sku_line_share']:.2%}",
          "", "## Reachability funnel", "", "| Tahap | Account | % dari total |", "|---|---|---|"]
    total = metrics["reach_funnel"][0][1]
    L += [f"| {n} | {v:,} | {v / total:.1%} |" for n, v in metrics["reach_funnel"]]
    L += ["", "## Belum otomatis (isi manual, lihat docs/01_phase0_readiness.md)", "",
          "- Kapasitas infrastruktur (CPU, RAM, storage, batch window) dan kapasitas tim",
          "- Kelayakan integrasi POS (read-only) dan voucher terikat account",
          "- MAU aplikasi, frekuensi buka aplikasi, impression rate",
          "- Validasi COGS dan supplier funding oleh Finance",
          "- Review legal/privacy (UU PDP) untuk tujuan pemrosesan"]
    return "\n".join(L) + "\n"
