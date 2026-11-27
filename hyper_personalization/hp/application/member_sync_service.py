from __future__ import annotations

from hp.application.ports import MemberSink, MemberSource


def dry_run(source: MemberSource) -> dict:
    df = source.extract(include_pii=False)
    return {"dry_run": True, "rows": len(df), "app_activated": int(df["mobile_app_activated"].sum()),
            "missing_mobile": int(df["mobile_no"].isna().sum())}


def sync_members(source: MemberSource, sink: MemberSink, full_load: bool = True, include_pii: bool = True) -> dict:
    df = source.extract(include_pii=include_pii)
    notices = sink.load(df, full_load=full_load)
    return {"extracted": len(df), "app_activated": int(df["mobile_app_activated"].sum()), "notices": notices}
