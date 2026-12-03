from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[3] / "config" / "llm.json"


def settings() -> dict:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    return {"url": os.environ.get("HP_OLLAMA_URL") or cfg.get("url"), "chat_model": cfg.get("chat_model", "qwen3:14b"),
            "embed_model": cfg.get("embed_model", "bge-m3"), "timeout": float(cfg.get("timeout_seconds", 60)),
            "product_name_column": cfg.get("product_name_column")}


class OllamaClient:
    def __init__(self, url: str, chat_model: str, embed_model: str, timeout: float = 60.0):
        self.url, self.chat_model, self.embed_model, self.timeout = url.rstrip("/"), chat_model, embed_model, timeout

    @classmethod
    def from_settings(cls) -> "OllamaClient | None":
        s = settings()
        return cls(s["url"], s["chat_model"], s["embed_model"], s["timeout"]) if s["url"] else None

    def _post(self, path: str, body: dict) -> dict:
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def chat_json(self, system: str, user: str) -> dict:
        out = self._post("/api/chat", {"model": self.chat_model, "stream": False, "format": "json", "think": False,
                                       "options": {"temperature": 0},
                                       "messages": [{"role": "system", "content": system},
                                                    {"role": "user", "content": user}]})
        return json.loads(out["message"]["content"])

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._post("/api/embed", {"model": self.embed_model, "input": texts})["embeddings"]
