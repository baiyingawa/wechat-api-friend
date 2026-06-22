"""
Session store — persists bot_token, get_updates_buf, context_tokens to disk.
Mirrors the state OpenClaw keeps in its account files, but simplified.
"""
import json
import os
from pathlib import Path
from typing import Optional


SESSION_FILE = Path.home() / ".wechat-ai-friend" / "session.json"


def _ensure_dir() -> None:
    SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)


def _load() -> dict:
    if not SESSION_FILE.exists():
        return {}
    try:
        with open(SESSION_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def _save(data: dict) -> None:
    _ensure_dir()
    with open(SESSION_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ── Public API ────────────────────────────────────────────

def save_login(
    bot_token: str,
    ilink_bot_id: str,
    ilink_user_id: str,
    base_url: str,
) -> None:
    """Persist login credentials after QR code auth."""
    data = _load()
    data["bot_token"] = bot_token
    data["ilink_bot_id"] = ilink_bot_id
    data["ilink_user_id"] = ilink_user_id
    data["base_url"] = base_url
    _save(data)


def get_bot_token() -> Optional[str]:
    return _load().get("bot_token")


def get_ilink_bot_id() -> Optional[str]:
    return _load().get("ilink_bot_id")


def get_ilink_user_id() -> Optional[str]:
    return _load().get("ilink_user_id")


def get_base_url() -> str:
    return _load().get("base_url", "https://ilinkai.weixin.qq.com")


def get_updates_buf() -> str:
    return _load().get("get_updates_buf", "")


def save_updates_buf(buf: str) -> None:
    data = _load()
    data["get_updates_buf"] = buf
    _save(data)


def get_context_token(account_user_id: str) -> Optional[str]:
    """Retrieve context_token for a specific user conversation."""
    data = _load()
    tokens = data.get("context_tokens", {})
    return tokens.get(account_user_id)


def save_context_token(account_user_id: str, token: str) -> None:
    """Cache context_token keyed by user_id (accountId + userId pattern)."""
    data = _load()
    if "context_tokens" not in data:
        data["context_tokens"] = {}
    data["context_tokens"][account_user_id] = token
    _save(data)


def get_longpoll_timeout() -> int:
    return _load().get("longpoll_timeout_ms", 35000)


def save_longpoll_timeout(ms: int) -> None:
    data = _load()
    data["longpoll_timeout_ms"] = ms
    _save(data)


def clear_session() -> None:
    if SESSION_FILE.exists():
        os.remove(SESSION_FILE)


def is_logged_in() -> bool:
    return bool(get_bot_token())
