from __future__ import annotations

import subprocess
import threading
import time
from pathlib import Path

SEP = "\x1f"
FIELDS = "%h%x1f%an%x1f%aI%x1f%s"


class GitActivity:
    def __init__(self, repo: str | Path, remote: str = "origin", main: str = "main", prefix: str = "modul/",
                 fetch_every: int = 120, ttl: int = 30, auto_pull: bool = False):
        self.repo = Path(repo)
        self.remote, self.main, self.prefix = remote, main, prefix
        self.fetch_every, self.ttl, self.auto_pull = fetch_every, ttl, auto_pull
        self._lock = threading.Lock()
        self._fetched = 0.0
        self._cached: tuple[float, dict] | None = None
        self.last_sync: dict = {"at": None, "pulled": False, "note": ""}

    def _git(self, *args: str, timeout: int = 20) -> str:
        try:
            r = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout)
        except (OSError, subprocess.SubprocessError):
            return ""
        return r.stdout if r.returncode == 0 else ""

    def _fetch_async(self) -> None:
        if time.time() - self._fetched < self.fetch_every:
            return
        self._fetched = time.time()
        threading.Thread(target=self.sync, daemon=True).start()

    def sync(self) -> dict:
        self._git("fetch", "--quiet", "--prune", self.remote, timeout=60)
        result = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "pulled": False, "note": "hanya membaca remote"}
        if self.auto_pull:
            result.update(self._fast_forward())
        self.last_sync = result
        self._cached = None
        return result

    def _fast_forward(self) -> dict:
        target = f"{self.remote}/{self.main}"
        if self._git("rev-parse", "--abbrev-ref", "HEAD").strip() != self.main:
            return {"note": f"server tidak berada di {self.main}"}
        dirty = bool(self._git("status", "--porcelain", "--untracked-files=no").strip())
        head, remote = self._git("rev-parse", "HEAD").strip(), self._git("rev-parse", target).strip()
        if not remote or head == remote:
            return {"note": "sudah terbaru"}
        if self._git("merge-base", "HEAD", target).strip() != head:
            return {"note": "riwayat server menyimpang dari remote"}
        self._git("merge", "--ff-only", "--quiet", target, timeout=60)
        pulled = self._git("rev-parse", "HEAD").strip() == self._git("rev-parse", target).strip()
        if pulled:
            return {"pulled": True, "note": "diperbarui dari remote"}
        return {"note": "perubahan lokal di server bentrok dengan main" if dirty else "gagal memperbarui"}

    def _commits(self, *rev: str, limit: int = 300) -> list[dict]:
        out = self._git("log", f"-n{limit}", f"--format={FIELDS}", *rev)
        rows = []
        for line in out.splitlines():
            parts = line.split(SEP)
            if len(parts) == 4:
                rows.append({"sha": parts[0], "by": parts[1], "at": parts[2], "subject": parts[3]})
        return rows

    def _branches(self, main_ref: str) -> dict:
        refs = self._git("for-each-ref", f"refs/remotes/{self.remote}/{self.prefix}", "--format=%(refname:short)")
        result = {}
        for ref in refs.split():
            name = ref[len(self.remote) + 1:]
            commits = self._commits(f"{main_ref}..{ref}", limit=100)
            result[name] = {"ahead": len(commits), "commits": commits,
                            "authors": sorted({c["by"] for c in commits})}
        return result

    def snapshot(self) -> dict:
        with self._lock:
            if self._cached and time.time() - self._cached[0] < self.ttl:
                return self._cached[1]
            self._fetch_async()
            main_ref = f"{self.remote}/{self.main}"
            if not self._git("rev-parse", "--verify", "--quiet", main_ref).strip():
                main_ref = self.main
            available = bool(self._git("rev-parse", "--verify", "--quiet", main_ref).strip())
            snap = {"available": available, "main": self._commits(main_ref) if available else [],
                    "branches": self._branches(main_ref) if available else {}}
            self._cached = (time.time(), snap)
            return snap
