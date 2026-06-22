"""
WeChat iLink Bot API client — direct implementation of the ClawBot protocol.
No OpenClaw dependency. Communicates with `ilinkai.weixin.qq.com` directly.

Protocol reference: https://kadaliao.github.io/posts/wechat-clawbot-protocol/
"""
import base64
import hashlib
import json
import os
import secrets
import time
import uuid
from typing import Optional

import requests

from session_store import (
    get_base_url,
    get_bot_token,
    get_context_token,
    get_ilink_user_id,
    get_updates_buf,
    mark_session_expired,
    save_context_token,
    save_login,
    save_longpoll_timeout,
    save_updates_buf,
    touch_session,
)

# ── Constants ─────────────────────────────────────────────

API_BASE = "https://ilinkai.weixin.qq.com"
CHANNEL_VERSION = "1.0.2"  # Hard-coded as per min req
TIMEOUT_LONGPOLL = 35
TIMEOUT_API = 15
TIMEOUT_CONFIG = 10


class SessionExpiredError(Exception):
    """Raised when the WeChat iLink session has expired and needs re-login."""
    pass


def _random_uin() -> str:
    """Generate X-WECHAT-UIN: base64(random uint32 decimal string)."""
    n = secrets.randbits(32)
    return base64.b64encode(str(n).encode()).decode()


def _build_headers() -> dict:
    return {
        "Content-Type": "application/json",
        "AuthorizationType": "ilink_bot_token",
        "Authorization": f"Bearer {get_bot_token()}",
        "X-WECHAT-UIN": _random_uin(),
    }


def _base_info() -> dict:
    return {"channel_version": CHANNEL_VERSION}


# ── Login ─────────────────────────────────────────────────

def get_qrcode() -> dict[str, str]:
    """
    Step 1: POST to get_bot_qrcode. Returns {qrcode_img_content, qrcode}.
    qrcode_img_content = public URL of QR image (open in browser)
    qrcode = opaque token for polling
    """
    url = f"{API_BASE}/ilink/bot/get_bot_qrcode?bot_type=3"
    body = {"local_token_list": []}
    resp = requests.post(url, json=body, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    return {
        "qrcode_img_content": data.get("qrcode_img_content", ""),
        "qrcode": data.get("qrcode", ""),
    }


def poll_qrcode_status(qrcode_token: str, verify_code: str = "") -> dict:
    """
    Step 2: GET long-poll for status (35s timeout). Returns raw response dict.
    Response status values: wait, scaned, confirmed, expired, ...
    """
    url = f"{API_BASE}/ilink/bot/get_qrcode_status"
    params = {"qrcode": qrcode_token}
    if verify_code:
        params["verify_code"] = verify_code
    resp = requests.get(url, params=params, timeout=40)
    resp.raise_for_status()
    return resp.json()


def _display_qrcode(qrcode_url: str) -> None:
    """Show QR code to user — try terminal QR, fallback to URL."""
    # Always print the URL as fallback
    print(f"\n  📱 请在微信中扫描以下二维码：\n")
    print(f"  {qrcode_url}")
    print()

    # Try terminal QR rendering
    try:
        import qrcode_terminal
        qrcode_terminal.generate(qrcode_url, small=True)
    except ImportError:
        pass  # URL already printed


def login_flow() -> bool:
    """
    Full QR code login flow, mirroring openclaw-weixin login-qr.ts.
    Returns True when authenticated, persists credentials.
    """
    print("\n═══════════════════════════════════════════")
    print("  微信 AI 桥接 — 扫码登录")
    print("═══════════════════════════════════════════")

    # Step 1: Get QR code (POST, returns qrcode_img_content + qrcode)
    print("\n[1/3] 正在获取二维码…")
    qr_data = get_qrcode()
    qrcode_img_url = qr_data["qrcode_img_content"]
    qrcode_token = qr_data["qrcode"]

    if not qrcode_img_url or not qrcode_token:
        print("  ✗ 获取二维码失败：API 返回数据异常")
        print(f"    {json.dumps(qr_data, ensure_ascii=False)}")
        return False

    _display_qrcode(qrcode_img_url)

    # Step 2: Long-poll for status (35s timeout per request)
    print("[2/3] 等待扫码确认（35s 长轮询）…")
    last_status = ""
    verify_code = ""

    while True:
        status = poll_qrcode_status(qrcode_token, verify_code)
        cur = status.get("status", "")

        if cur != last_status:
            if cur == "scaned":
                print("  👤 已扫码，请在手机上确认…")
            elif cur == "wait":
                pass  # silent
            elif cur != "confirmed":
                print(f"  ⏳ 状态: {cur}")
            last_status = cur

        if cur == "confirmed":
            break

        if cur == "expired":
            print("  ✗ 二维码已过期")
            return False

        if cur == "canceled" or cur == "rejected":
            print(f"  ✗ 登录被取消: {cur}")
            return False

    # Step 3: Save credentials
    print("[3/3] 登录成功，保存凭证…")
    bot_token = status.get("bot_token", "")
    ilink_bot_id = status.get("ilink_bot_id", "")
    ilink_user_id = status.get("ilink_user_id", "")
    base_url = status.get("baseurl", API_BASE)

    if not bot_token:
        print("  ✗ 登录失败：响应中缺少 bot_token")
        return False

    save_login(bot_token, ilink_bot_id, ilink_user_id, base_url)
    print(f"  ✓ Bot ID: {ilink_bot_id}")
    print(f"  ✓ User ID: {ilink_user_id}")
    return True


# ── Message Receive ───────────────────────────────────────

def get_updates(abort_on_empty: bool = False) -> list[dict]:
    """
    Long-poll for new messages.
    Returns list of WeixinMessage dicts.
    """
    buf = get_updates_buf()
    timeout_ms = TIMEOUT_LONGPOLL * 1000

    body = {
        "get_updates_buf": buf,
        "base_info": _base_info(),
    }

    try:
        resp = requests.post(
            f"{get_base_url()}/ilink/bot/getupdates",
            headers=_build_headers(),
            json=body,
            timeout=timeout_ms / 1000,
        )
        resp.raise_for_status()
        data = resp.json()

        # Check for session timeout
        if data.get("errcode") == -14:
            mark_session_expired()
            raise SessionExpiredError("iLink session expired (errcode -14)")

        # Touch session on success
        touch_session()

        # Update buf for next poll
        new_buf = data.get("get_updates_buf", buf)
        save_updates_buf(new_buf)

        # Dynamic timeout adjustment
        lpt = data.get("longpolling_timeout_ms")
        if isinstance(lpt, int) and lpt > 0:
            save_longpoll_timeout(lpt)

        msgs = data.get("msgs", [])
        for msg in msgs:
            _cache_context_token(msg)

        return msgs

    except requests.exceptions.Timeout:
        # Expected: long-poll timed out, no messages
        return []
    except requests.exceptions.ConnectionError as e:
        print(f"⚠ 连接错误: {e}")
        time.sleep(3)
        return []


def _cache_context_token(msg: dict) -> None:
    """Cache context_token for future replies."""
    token = msg.get("context_token")
    from_user = msg.get("from_user_id")
    if token and from_user:
        save_context_token(from_user, token)


# ── Message Send ──────────────────────────────────────────

def send_text_message(to_user_id: str, text: str) -> bool:
    """
    Send a text message back to the user.
    Requires context_token from the incoming message.
    """
    ctx_token = get_context_token(to_user_id)
    if not ctx_token:
        print(f"⚠ 无 context_token for {to_user_id}，无法回复")
        return False

    client_id = str(uuid.uuid4()).replace("-", "")

    body = {
        "msg": {
            "to_user_id": to_user_id,
            "client_id": client_id,
            "message_type": 2,  # BOT
            "message_state": 2,  # FINISH
            "context_token": ctx_token,
            "item_list": [
                {
                    "type": 1,  # TEXT
                    "text_item": {"text": text},
                }
            ],
        },
        "base_info": _base_info(),
    }

    try:
        resp = requests.post(
            f"{get_base_url()}/ilink/bot/sendmessage",
            headers=_build_headers(),
            json=body,
            timeout=TIMEOUT_API,
        )
        resp.raise_for_status()
        return True
    except requests.exceptions.RequestException as e:
        print(f"⚠ 发送消息失败: {e}")
        return False


def send_typing(to_user_id: str, context_token: str, is_typing: bool = True) -> bool:
    """
    Send typing indicator to the user.
    Requires a typing_ticket obtained via get_config.
    """
    ilink_user_id = get_ilink_user_id()
    if not ilink_user_id:
        return False

    # Step 1: Get typing ticket
    config_body = {
        "ilink_user_id": ilink_user_id,
        "context_token": context_token,
        "base_info": _base_info(),
    }
    try:
        resp = requests.post(
            f"{get_base_url()}/ilink/bot/getconfig",
            headers=_build_headers(),
            json=config_body,
            timeout=TIMEOUT_CONFIG,
        )
        resp.raise_for_status()
        data = resp.json()
        typing_ticket = data.get("typing_ticket")
        if not typing_ticket:
            return False
    except requests.exceptions.RequestException:
        return False

    # Step 2: Send typing status
    typing_body = {
        "ilink_user_id": to_user_id,
        "typing_ticket": typing_ticket,
        "status": 1 if is_typing else 2,
        "base_info": _base_info(),
    }
    try:
        resp = requests.post(
            f"{get_base_url()}/ilink/bot/sendtyping",
            headers=_build_headers(),
            json=typing_body,
            timeout=TIMEOUT_CONFIG,
        )
        resp.raise_for_status()
        return True
    except requests.exceptions.RequestException:
        return False


# ── Message Parsing ───────────────────────────────────────

def extract_text(msg: dict) -> Optional[str]:
    """Extract plain text from a WeixinMessage."""
    item_list = msg.get("item_list", [])
    text_parts = []
    for item in item_list:
        if item.get("type") == 1:  # TEXT
            ti = item.get("text_item", {})
            t = ti.get("text", "")
            if t:
                text_parts.append(t)
    return "\n".join(text_parts) if text_parts else None


def extract_from_user(msg: dict) -> Optional[str]:
    return msg.get("from_user_id")


def extract_context_token(msg: dict) -> Optional[str]:
    return msg.get("context_token")


def is_user_message(msg: dict) -> bool:
    """Check if this is an incoming USER message (not a BOT echo)."""
    return msg.get("message_type") == 1  # USER
