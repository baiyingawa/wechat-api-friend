"""
Session store — persists bot_token, get_updates_buf, context_tokens to disk.
Tracks session health with timestamps for heartbeat-based auto-recovery.

Persistence: ~/.wechat-ai-friend/session.json
"""
import json
import os
import time
from pathlib import Path
from typing import Optional


SESSION_FILE = Path.home() / ".wechat-ai-friend" / "session.json"

# Session considered "alive" if last_active is within this window
SESSION_ALIVE_WINDOW_SEC = 3600 * 12  # 12 hours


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


# ── Session Metadata ─────────────────────────────────────

def touch_session() -> None:
    """Update last_active timestamp (call after every successful getUpdates)."""
    data = _load()
    data["last_active_at"] = int(time.time())
    _save(data)


def session_created_at() -> Optional[int]:
    return _load().get("created_at")


def session_last_active() -> Optional[int]:
    return _load().get("last_active_at")


def session_uptime_str() -> str:
    """Human-readable uptime since login."""
    created = session_created_at()
    if not created:
        return "未知"
    elapsed = int(time.time()) - created
    h, m = divmod(elapsed // 60, 60)
    if h >= 24:
        d = h // 24
        return f"{d}天{h % 24}小时"
    if h > 0:
        return f"{h}小时{m}分"
    return f"{m}分钟"


def is_session_expired() -> bool:
    """Check if session has been inactive too long (likely expired)."""
    last = session_last_active()
    if not last:
        return False
    return (time.time() - last) > SESSION_ALIVE_WINDOW_SEC


def mark_session_expired() -> None:
    """Clear the session state when a hard expiry is detected (errcode -14)."""
    data = _load()
    # Keep config tokens, just invalidate auth
    data["session_expired"] = True
    data["bot_token"] = None
    _save(data)


# ── Login Credentials ────────────────────────────────────

def save_login(
    bot_token: str,
    ilink_bot_id: str,
    ilink_user_id: str,
    base_url: str,
) -> None:
    """Persist login credentials after QR code auth."""
    now = int(time.time())
    data = _load()
    data["bot_token"] = bot_token
    data["ilink_bot_id"] = ilink_bot_id
    data["ilink_user_id"] = ilink_user_id
    data["base_url"] = base_url
    data["created_at"] = data.get("created_at") or now  # keep original if re-login
    data["last_active_at"] = now
    data["session_expired"] = False
    _save(data)


def get_bot_token() -> Optional[str]:
    data = _load()
    if data.get("session_expired"):
        return None
    return data.get("bot_token")


def get_ilink_bot_id() -> Optional[str]:
    return _load().get("ilink_bot_id")


def get_ilink_user_id() -> Optional[str]:
    return _load().get("ilink_user_id")


def get_base_url() -> str:
    return _load().get("base_url", "https://ilinkai.weixin.qq.com")


# ── Message State ─────────────────────────────────────────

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
    """Cache context_token keyed by user_id."""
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


# ── Full Reset ────────────────────────────────────────────

def clear_session() -> None:
    if SESSION_FILE.exists():
        os.remove(SESSION_FILE)


def is_logged_in() -> bool:
    return bool(get_bot_token())
