from __future__ import annotations

import pandas as pd


EID_AL_FITR = {
    2022: "2022-05-02",
    2023: "2023-04-22",
    2024: "2024-04-10",
    2025: "2025-03-31",
    2026: "2026-03-20",
    2027: "2027-03-10",
    2028: "2028-02-27",
}


def ramadan_periods() -> list[tuple[pd.Timestamp, pd.Timestamp, pd.Timestamp]]:
    out = []
    for _, d in sorted(EID_AL_FITR.items()):
        eid = pd.Timestamp(d)
        out.append((eid - pd.Timedelta(days=30), eid - pd.Timedelta(days=1), eid))
    return out


def ramadan_flag(dates: pd.Series) -> pd.Series:
    dates = pd.to_datetime(dates)
    flag = pd.Series(False, index=dates.index)
    for start, end, _ in ramadan_periods():
        flag |= (dates >= start) & (dates <= end)
    return flag


def ramadans_fully_covered(start, end) -> int:
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    return sum(1 for s, e, _ in ramadan_periods() if s >= start and e <= end)


def overlaps_ramadan(start, end) -> bool:
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    return any(s <= end and e >= start for s, e, _ in ramadan_periods())
