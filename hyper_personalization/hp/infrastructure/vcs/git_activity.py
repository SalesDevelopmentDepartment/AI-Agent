from __future__ import annotations

import subprocess
import threading
import time
from pathlib import Path

SEP = "\x1f"
FIELDS = "%h%x1f%an%x1f%aI%x1f%s"


class GitActivity:
    def __init__(self, repo: str | Path, remote: str = "origin", main: str = "main", prefix: str = "modul/",
                 fetch_every: int = 300, ttl: int = 30):
        self.repo = Path(repo)
        self.remote, self.main, self.prefix = remote, main, prefix
        self.fetch_every, self.ttl = fetch_every, ttl
        self._lock = threading.Lock()
        self._fetched = 0.0
        self._cached: tuple[float, dict] | None = None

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
        threading.Thread(target=self._git, args=("fetch", "--quiet", "--prune", self.remote), kwargs={"timeout": 60},
                         daemon=True).start()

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
