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


class FrameRedemptionSource:
    def __init__(self, frame: pd.DataFrame | None):
        self.frame = frame

    def redemptions(self, experiment_id: str, start, end) -> pd.DataFrame | None:
        if self.frame is None:
            return None
        d = self.frame.copy()
        d["date"] = pd.to_datetime(d["date"])
        return d[(d["date"] >= pd.Timestamp(start)) & (d["date"] < pd.Timestamp(end))]


class FrameDeliverySource:
    def __init__(self, frame: pd.DataFrame | None):
        self.frame = frame

    def status(self, voucher_ids: list[str]) -> pd.DataFrame | None:
        if self.frame is None:
            return None
        return self.frame[self.frame["voucher_id"].astype(str).isin(set(map(str, voucher_ids)))]


class FrameExposureEventSource:
    def __init__(self, frame: pd.DataFrame | None):
        self.frame = frame

    def events(self, experiment_id: str, start, end) -> pd.DataFrame | None:
        return self.frame
