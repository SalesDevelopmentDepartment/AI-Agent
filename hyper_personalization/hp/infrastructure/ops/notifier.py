from __future__ import annotations

import json
import os
import smtplib
import urllib.request
from email.message import EmailMessage
from pathlib import Path

import pandas as pd


class Notifier:
    def __init__(self, outbox: Path, env: dict | None = None, post=None, smtp=None):
        self.outbox = Path(outbox)
        self.env = os.environ if env is None else env
        self._post = post or self._http_post
        self._smtp = smtp or smtplib.SMTP

    def channels(self) -> list[str]:
        out = ["outbox"]
        if self.env.get("HP_ALERT_WEBHOOK"):
            out.append("webhook")
        if self.env.get("HP_SMTP_HOST") and self.env.get("HP_ALERT_EMAIL_TO"):
            out.append("email")
        return out

    def send(self, alert: dict) -> dict:
        text = f"[PEPITO HP] {alert['title']}\n{alert.get('body', '')}".strip()
        sent = {"outbox": self._write(alert)}
        if "webhook" in self.channels():
            sent["webhook"] = self._try(lambda: self._post(self.env["HP_ALERT_WEBHOOK"], {"text": text}))
        if "email" in self.channels():
            sent["email"] = self._try(lambda: self._email(alert["title"], text))
        return sent

    def _write(self, alert: dict) -> str:
        self.outbox.mkdir(parents=True, exist_ok=True)
        f = self.outbox / f"{pd.Timestamp.now():%Y-%m-%d}.jsonl"
        with f.open("a", encoding="utf-8") as h:
            h.write(json.dumps({"at": pd.Timestamp.now().isoformat(timespec="seconds"), **alert}, ensure_ascii=False) + "\n")
        return "ok"

    @staticmethod
    def _try(fn) -> str:
        try:
            fn()
            return "ok"
        except Exception as e:
            return f"gagal: {type(e).__name__}: {e}"

    @staticmethod
    def _http_post(url: str, payload: dict) -> None:
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json; charset=UTF-8"}, method="POST")
        with urllib.request.urlopen(req, timeout=15) as r:
            r.read()

    def _email(self, subject: str, text: str) -> None:
        msg = EmailMessage()
        msg["Subject"] = f"[PEPITO HP] {subject}"
        msg["From"] = self.env.get("HP_SMTP_FROM") or self.env.get("HP_SMTP_USER") or "hp-engine@localhost"
        msg["To"] = self.env["HP_ALERT_EMAIL_TO"]
        msg.set_content(text)
        with self._smtp(self.env["HP_SMTP_HOST"], int(self.env.get("HP_SMTP_PORT", "25")), timeout=15) as s:
            if self.env.get("HP_SMTP_STARTTLS", "").lower() in ("1", "true", "yes"):
                s.starttls()
            if self.env.get("HP_SMTP_USER"):
                s.login(self.env["HP_SMTP_USER"], self.env.get("HP_SMTP_PASS", ""))
            s.send_message(msg)
