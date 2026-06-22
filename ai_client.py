"""
AI API client — supports any OpenAI-compatible API (DeepSeek, OpenAI, etc.).
Direct connection, bypassing OpenClaw entirely.
"""
from typing import Optional


class AIClient:
    """
    Generic client for OpenAI-compatible chat completion APIs.
    Tested with: DeepSeek, OpenAI, and any /v1/chat/completions endpoint.
    """

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com",
        model: str = "deepseek-chat",
        system_prompt: Optional[str] = None,
        max_tokens: int = 2048,
        temperature: float = 0.7,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.system_prompt = system_prompt or "你是一个友好的 AI 助手，通过微信与用户交流。回答简洁、实用，使用中文。"
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._conversations: dict[str, list[dict]] = {}  # user_id -> message history

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def chat(self, user_id: str, message: str) -> str:
        """
        Send a message to the AI and get a response.
        Maintains per-user conversation history.
        """
        import requests

        # Retrieve or create conversation history
        if user_id not in self._conversations:
            self._conversations[user_id] = [
                {"role": "system", "content": self.system_prompt}
            ]

        history = self._conversations[user_id]
        history.append({"role": "user", "content": message})

        # Keep history manageable (last 20 messages + system prompt)
        if len(history) > 21:
            history = [history[0]] + history[-20:]
            self._conversations[user_id] = history

        body = {
            "model": self.model,
            "messages": history,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }

        resp = requests.post(
            f"{self.base_url}/v1/chat/completions",
            headers=self._headers(),
            json=body,
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()

        reply = data["choices"][0]["message"]["content"]
        history.append({"role": "assistant", "content": reply})
        self._conversations[user_id] = history

        return reply

    def clear_history(self, user_id: str) -> None:
        """Reset conversation for a user."""
        self._conversations.pop(user_id, None)
