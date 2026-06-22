"""
Configuration management — YAML config file + env vars.
"""
import os
from pathlib import Path
from typing import Optional


try:
    import yaml
except ImportError:
    yaml = None  # type: ignore


CONFIG_FILE = Path.home() / ".wechat-ai-friend" / "config.yaml"

DEFAULT_CONFIG = """
# ── 微信API好友 配置 ────────────────────────────────
# 将此文件复制到 ~/.wechat-ai-friend/config.yaml 并修改

# AI API 配置（支持 OpenAI 兼容接口）
ai:
  # API Key（优先使用环境变量 WX_AI_API_KEY）
  api_key: ""
  # DeepSeek / OpenAI 兼容 base URL
  base_url: "https://api.deepseek.com"
  # 模型名称
  model: "deepseek-chat"
  # 系统提示词
  system_prompt: "你是一个友好的 AI 助手，通过微信与用户交流。回答简洁、实用，使用中文。"
  # 最大输出 tokens
  max_tokens: 2048
  # 温度
  temperature: 0.7

# 服务配置
service:
  # 长轮询间隔（秒），消息到达后即时处理，无消息时等待
  poll_interval: 1
"""


def _ensure_config() -> Path:
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not CONFIG_FILE.exists():
        CONFIG_FILE.write_text(DEFAULT_CONFIG, encoding="utf-8")
    return CONFIG_FILE


def load_config() -> dict:
    """Load config from file, using env vars for sensitive fields."""
    path = _ensure_config()

    if yaml:
        with open(path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f) or {}
    else:
        # Fallback: JSON-compatible subset
        import json
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
        # Strip YAML comments (simple approach)
        lines = [l for l in raw.split("\n") if not l.strip().startswith("#")]
        config = json.loads("\n".join(lines))

    # Env var overrides
    ai = config.setdefault("ai", {})
    ai["api_key"] = os.environ.get("WX_AI_API_KEY") or ai.get("api_key", "")
    ai["base_url"] = os.environ.get("WX_AI_BASE_URL") or ai.get("base_url", "https://api.deepseek.com")
    ai["model"] = os.environ.get("WX_AI_MODEL") or ai.get("model", "deepseek-chat")

    return config
