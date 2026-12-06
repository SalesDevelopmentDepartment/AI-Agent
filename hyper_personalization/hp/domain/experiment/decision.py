from __future__ import annotations


DECISIONS = {
    "SUSPEND_GUARDRAIL": "Guardrail dilanggar: hentikan sementara sesuai aturan eksperimen. Analisis ITT tetap memakai semua account.",
    "PARAMETERS_NOT_SET": "Hurdle atau target lebar CI belum ditetapkan. Keputusan tidak boleh diambil sebelum parameter pre-registered diisi.",
    "STOP_EARLY_EFFICACY": "Analisis interim: efek positif melewati batas O'Brien-Fleming. Boleh berhenti lebih awal; lanjut ke keputusan hurdle.",
    "STOP_EARLY_HARM": "Analisis interim: efek negatif signifikan. Hentikan.",
    "CONTINUE_TO_NEXT_STAGE": "Analisis interim belum konklusif. Lanjutkan ke tahap berikutnya sesuai rencana (bukan tambahan ad hoc).",
    "SCALE_UP_CONTROLLED": "Batas bawah CI > 0 dan estimasi >= hurdle. Layak scale-up terkontrol.",
    "REDESIGN_BELOW_HURDLE": "Promo menguntungkan (batas bawah CI > 0) tetapi di bawah hurdle Finance. Redesign penawaran.",
    "STOP_NEGATIVE": "Batas atas CI < 0. Stop.",
    "STOP_IMMATERIAL": "Terbukti menguntungkan, tetapi proyeksi margin bersih setahun dari batas bawah CI di bawah batas layak manajemen. Tidak diperluas.",
    "STOP_NEGLIGIBLE": "CI mencakup 0 dan efek minimum yang berarti dapat disingkirkan (batas atas CI < hurdle + MEI). Stop.",
    "UNDERPOWERED": "CI mencakup 0 tetapi efek yang berarti belum dapat disingkirkan: belum cukup bukti. Eksperimen baru yang terpisah direncanakan ulang.",
}


def decide(primary: dict, hurdle: float | None, target_halfwidth: float | None,
           guardrail_breaches: list[str] | None = None, stage: int = 1, n_stages: int = 1,
           min_effect_of_interest: float | None = None) -> dict:
    lo, hi = primary["ci"]
    est = primary["est"]
    halfwidth = (hi - lo) / 2
    if guardrail_breaches:
        code = "SUSPEND_GUARDRAIL"
    elif stage < n_stages:
        code = "STOP_EARLY_EFFICACY" if lo > 0 else ("STOP_EARLY_HARM" if hi < 0 else "CONTINUE_TO_NEXT_STAGE")
    elif hurdle is None or target_halfwidth is None:
        code = "PARAMETERS_NOT_SET"
    elif lo > 0:
        code = "SCALE_UP_CONTROLLED" if est >= hurdle else "REDESIGN_BELOW_HURDLE"
    elif hi < 0:
        code = "STOP_NEGATIVE"
    elif (hi < hurdle + min_effect_of_interest) if min_effect_of_interest is not None else (halfwidth <= target_halfwidth):
        code = "STOP_NEGLIGIBLE"
    else:
        code = "UNDERPOWERED"
    warning = None
    if code in ("SCALE_UP_CONTROLLED", "REDESIGN_BELOW_HURDLE", "STOP_EARLY_EFFICACY") \
            and target_halfwidth is not None and halfwidth > target_halfwidth:
        warning = ("Presisi di bawah target (CI lebih lebar dari target). Signifikan pada eksperimen "
                   "underpowered cenderung melebih-lebihkan efek (winner's curse): gunakan batas bawah CI "
                   "untuk business case dan konfirmasi pada cohort berikutnya sebelum scale penuh.")
    return {"code": code, "penjelasan": DECISIONS[code], "ci_halfwidth": halfwidth,
            "peringatan_presisi": warning, "guardrail_breaches": guardrail_breaches or []}
