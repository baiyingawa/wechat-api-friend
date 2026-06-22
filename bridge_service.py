"""
Bridge service — the core loop that connects WeChat iLink Bot API to AI API.
Messages flow: WeChat → iLink getUpdates → AI API → iLink sendMessage → WeChat

No OpenClaw dependency — uses WeChat's open iLink Bot ports directly.
"""
import logging
import signal
import sys
import threading
import time
from typing import Optional

from ai_client import AIClient
from config import load_config
from session_store import is_logged_in, session_uptime_str
from wechat_client import (
    SessionExpiredError,
    extract_context_token,
    extract_from_user,
    extract_text,
    get_updates,
    is_user_message,
    login_flow,
    send_text_message,
    send_typing,
)

logger = logging.getLogger("bridge")


class WeChatAIBridge:
    """
    Main bridge service.
    - Long-polls getUpdates for incoming WeChat messages
    - Forwards text to AI API (DeepSeek/OpenAI)
    - Sends AI responses back via sendMessage
    """

    def __init__(self):
        self._running = False
        self._ai: Optional[AIClient] = None
        self._poll_thread: Optional[threading.Thread] = None

    def start(self) -> None:
        # Ensure authenticated
        if not is_logged_in():
            print("未检测到登录凭证，开始扫码登录…")
            if not self._do_login():
                print("登录失败，退出。")
                sys.exit(1)

        # Load config and init AI client (preserves history across re-logins)
        self._init_ai()

        self._running = True
        print("\n════════════════════════════════════════════")
        print("  微信AI好友 服务已启动")
        print(f"  会话: 已在线 {session_uptime_str()}")
        print(f"  AI 模型: {self._ai.model}")
        print(f"  API 地址: {self._ai.base_url}")
        print("  等待微信消息中…")
        print("════════════════════════════════════════════\n")

        # Main polling loop
        try:
            while self._running:
                self._poll_once()
        except KeyboardInterrupt:
            print("\n收到中断信号，正在关闭…")
        finally:
            self._running = False
            print("服务已停止。")

    def _init_ai(self) -> None:
        """Lazy-init AI client (preserves existing instance on re-login)."""
        if self._ai is not None:
            return
        config = load_config()
        ai_cfg = config["ai"]
        if not ai_cfg.get("api_key"):
            print("错误：未设置 AI API Key。")
            print("请在 ~/.wechat-ai-friend/config.yaml 中填写 api_key")
            print("或设置环境变量 WX_AI_API_KEY")
            sys.exit(1)
        self._ai = AIClient(
            api_key=ai_cfg["api_key"],
            base_url=ai_cfg.get("base_url", "https://api.deepseek.com"),
            model=ai_cfg.get("model", "deepseek-chat"),
            system_prompt=ai_cfg.get("system_prompt"),
            max_tokens=ai_cfg.get("max_tokens", 2048),
            temperature=ai_cfg.get("temperature", 0.7),
        )

    def _do_login(self) -> bool:
        """Login + re-init AI client on success."""
        ok = login_flow()
        if ok:
            self._init_ai()
        return ok

    def _poll_once(self) -> None:
        """Single polling cycle: get messages, process each one."""
        try:
            msgs = get_updates()
        except SessionExpiredError:
            print("\n⚠ 微信会话已过期，需要重新扫码登录…")
            self._do_login()
            return
        except Exception as e:
            logger.error(f"getUpdates 异常: {e}")
            time.sleep(3)  # backoff on network errors
            return

        if not msgs:
            return

        for msg in msgs:
            self._handle_message(msg)

    def _handle_message(self, msg: dict) -> None:
        """Process a single incoming WeChat message."""
        # Only process user messages (not bot echoes)
        if not is_user_message(msg):
            return

        from_user = extract_from_user(msg)
        text = extract_text(msg)
        ctx_token = extract_context_token(msg)

        if not from_user or not text:
            return

        # Log incoming message
        display_user = from_user.split("@")[0] if "@" in from_user else from_user
        print(f"\n📩 [{display_user}]: {text}")

        if not self._ai:
            return

        # Send typing indicator
        if ctx_token:
            send_typing(from_user, ctx_token, is_typing=True)

        try:
            # Get AI response
            reply = self._ai.chat(from_user, text)

            # Stop typing indicator
            if ctx_token:
                send_typing(from_user, ctx_token, is_typing=False)

            # Send reply
            success = send_text_message(from_user, reply)
            if success:
                print(f"📤 [{display_user}]: {reply[:80]}{'…' if len(reply) > 80 else ''}")
            else:
                print(f"⚠ 回复失败: {from_user}")

        except Exception as e:
            # Stop typing on error
            if ctx_token:
                send_typing(from_user, ctx_token, is_typing=False)

            logger.error(f"处理消息失败: {e}")
            send_text_message(from_user, "抱歉，处理你的消息时出错了，请稍后再试。")


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    bridge = WeChatAIBridge()
    bridge.start()


if __name__ == "__main__":
    main()
