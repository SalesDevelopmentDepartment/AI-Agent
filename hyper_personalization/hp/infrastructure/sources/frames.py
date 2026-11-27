from __future__ import annotations

import pandas as pd


class FrameInventorySource:
    def __init__(self, frame: pd.DataFrame):
        self.frame = frame

    def daily(self, skus: list[str], start, end) -> pd.DataFrame:
        d = self.frame[self.frame["sku"].isin(skus)].copy()
        d["date"] = pd.to_datetime(d["date"])
        return d[(d["date"] >= pd.Timestamp(start)) & (d["date"] < pd.Timestamp(end))]


class FrameFeedbackSource:
    def __init__(self, frame: pd.DataFrame):
        self.frame = frame

    def events(self, start, end) -> pd.DataFrame:
        d = self.frame.copy()
        d["date"] = pd.to_datetime(d["date"])
        return d[(d["date"] >= pd.Timestamp(start)) & (d["date"] < pd.Timestamp(end))]
