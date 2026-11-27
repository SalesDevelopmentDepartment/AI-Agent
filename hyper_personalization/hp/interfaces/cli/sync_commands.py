from __future__ import annotations

from hp.application.member_sync_service import dry_run, sync_members
from hp.infrastructure.db.connections import mssql_connect, pg_connect
from hp.infrastructure.db.member_repository import MssqlMemberSource, PostgresMemberSink
from hp.interfaces.cli.common import to_json


def cmd_sync_member(a):
    ms = mssql_connect()
    try:
        source = MssqlMemberSource(ms)
        if a.dry_run:
            print(to_json(dry_run(source)))
            return
        pg = pg_connect()
        try:
            print(to_json(sync_members(source, PostgresMemberSink(pg), full_load=not a.incremental)))
        finally:
            pg.close()
    finally:
        ms.close()


def register(sub) -> None:
    s = sub.add_parser("sync-member", help="sinkron master member DBWH -> PEPI_AI.public.dim_member")
    s.add_argument("--dry-run", action="store_true", help="hanya extract & hitung, tidak menulis")
    s.add_argument("--incremental", action="store_true", help="jangan nonaktifkan member yang tidak ada di sumber")
    s.set_defaults(f=cmd_sync_member)
