from __future__ import annotations

from typing import Mapping, Protocol, Union

import pandas as pd

Artifact = Union[pd.DataFrame, dict, list, str]


class EngineStorage(Protocol):
    def load_state(self) -> dict | None: ...

    def save_state(self, state: dict) -> None: ...

    def new_run(self, as_of: pd.Timestamp, tag: str) -> str: ...

    def write(self, run_id: str, files: Mapping[str, Artifact]) -> None: ...

    def read_frame(self, run_id: str, name: str, dtype: dict | None = None) -> pd.DataFrame: ...


class MemberSource(Protocol):
    def extract(self, include_pii: bool = True) -> pd.DataFrame: ...


class MemberSink(Protocol):
    def load(self, members: pd.DataFrame, full_load: bool = True) -> list[str]: ...


class InventorySource(Protocol):
    def daily(self, skus: list[str], start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame: ...


class FeedbackSource(Protocol):
    def events(self, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame: ...


class RedemptionSource(Protocol):
    def redemptions(self, experiment_id: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame | None: ...


class DeliverySource(Protocol):
    def status(self, voucher_ids: list[str]) -> pd.DataFrame | None: ...


class ExposureEventSource(Protocol):
    def events(self, experiment_id: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame | None: ...
