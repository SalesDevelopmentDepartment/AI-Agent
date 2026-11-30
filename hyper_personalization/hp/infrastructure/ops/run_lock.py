from __future__ import annotations

import json
import os
import time
from pathlib import Path


class AlreadyRunning(RuntimeError):
    pass


class RunLock:
    def __init__(self, path: Path, stale_hours: float = 6.0):
        self.path, self.stale = Path(path), stale_hours * 3600

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists() and time.time() - self.path.stat().st_mtime >= self.stale:
            self.path.unlink()
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as e:
            raise AlreadyRunning(f"Run harian lain masih berjalan ({self.path}).") from e
        with os.fdopen(fd, "w") as f:
            json.dump({"pid": os.getpid(), "started": time.time()}, f)
        return self

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)
        return False
