from __future__ import annotations

from pathlib import Path

from hp.application.state_backup_service import digest

TABLE = "ml_stg.hp_engine_file"


class LocalTree:
    def __init__(self, root: str | Path, include: set[str] | None = None):
        self.root = Path(root)
        self.include = include

    def _wanted(self, rel: str) -> bool:
        return self.include is None or rel in self.include

    def hashes(self) -> dict[str, str]:
        if not self.root.exists():
            return {}
        out = {}
        for f in self.root.rglob("*"):
            rel = f.relative_to(self.root).as_posix()
            if f.is_file() and not rel.endswith(".lock") and self._wanted(rel):
                out[rel] = digest(f.read_bytes())
        return out

    def read(self, path: str) -> bytes:
        return (self.root / path).read_bytes()

    def write(self, path: str, data: bytes) -> None:
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def remove(self, paths: list[str]) -> None:
        for path in paths:
            p = self.root / path
            if p.exists():
                p.unlink()
            for d in p.parents:
                if d == self.root or not d.exists() or any(d.iterdir()):
                    break
                d.rmdir()


class PgFileStore:
    def __init__(self, con, mirror: str, table: str = TABLE):
        self.con, self.mirror, self.table = con, mirror, table

    def hashes(self) -> dict[str, str]:
        with self.con.cursor() as cur:
            cur.execute(f"SELECT path, sha256 FROM {self.table} WHERE mirror = %s", (self.mirror,))
            return {p: h.strip() for p, h in cur.fetchall()}

    def read(self, path: str) -> bytes:
        with self.con.cursor() as cur:
            cur.execute(f"SELECT content FROM {self.table} WHERE mirror = %s AND path = %s", (self.mirror, path))
            return bytes(cur.fetchone()[0])

    def write(self, path: str, data: bytes) -> None:
        with self.con.cursor() as cur:
            cur.execute(f"INSERT INTO {self.table} (mirror, path, content, sha256, size_bytes) "
                        "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (mirror, path) DO UPDATE SET "
                        "content = EXCLUDED.content, sha256 = EXCLUDED.sha256, size_bytes = EXCLUDED.size_bytes, "
                        "updated_at = now()", (self.mirror, path, data, digest(data), len(data)))

    def remove(self, paths: list[str]) -> None:
        with self.con.cursor() as cur:
            cur.execute(f"DELETE FROM {self.table} WHERE mirror = %s AND path = ANY(%s)", (self.mirror, paths))
