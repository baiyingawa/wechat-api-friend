#!/usr/bin/env python3
"""
微信API好友 — 通过微信OpenClaw开放端口接入任意AI API

用法:
    python main.py          # 启动服务（自动处理登录/运行）
    python main.py login    # 仅扫码登录
    python main.py logout   # 清除登录凭证

环境变量（可选，覆盖配置文件）:
    WX_AI_API_KEY     AI API 密钥
    WX_AI_BASE_URL    AI API 地址
    WX_AI_MODEL       AI 模型名称

配置:
    ~/.wechat-ai-friend/config.yaml
    ~/.wechat-ai-friend/session.json
"""
import sys

from bridge_service import main as run_bridge
from session_store import clear_session, is_logged_in
from wechat_client import login_flow


def cmd_login():
    if is_logged_in():
        print("已登录，如需重新登录请先执行 python main.py logout")
        return
    login_flow()


def cmd_logout():
    clear_session()
    print("登录凭证已清除。")


def cmd_run():
    run_bridge()


def cmd_help():
    print(__doc__)


COMMANDS = {
    "login": cmd_login,
    "logout": cmd_logout,
    "run": cmd_run,
    "help": cmd_help,
    "--help": cmd_help,
    "-h": cmd_help,
}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    handler = COMMANDS.get(cmd, cmd_run)
    handler()
