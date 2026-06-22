# 微信AI好友 — WeChat AI Friend

> 基于微信 iLink Bot 开放端口，接入任意 AI API。无需 OpenClaw 依赖。

## 原理

微信官方的「虾哥」插件使用 OpenClaw 协议连接微信和 AI。但该协议本质就是标准 HTTP JSON API——我们直接对接这些端口，把消息路由到你自己的 AI API（DeepSeek / OpenAI / 任何兼容接口）。

```
微信用户 → iLink Bot getUpdates (长轮询)
         → WeChat AI Friend (消息提取 + 上下文维护)
         → AI API /v1/chat/completions
         → iLink Bot sendMessage → 微信用户
```

## 特性

- **无 OpenClaw 依赖** — 直接对接微信 iLink Bot HTTP API
- **登录状态持久化** — 重启自动恢复，无需反复扫码
- **会话心跳检测** — session 过期自动检测并提示重新登录
- **多轮对话记忆** — 按用户独立维护 AI 对话上下文
- **任意 AI 模型** — 支持所有 OpenAI 兼容 API（DeepSeek/OpenAI/通义千问/智谱等）
- **零配置启动** — 环境变量或配置文件，选一种即可

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置 AI API Key（三种方式任选）
# 方式 A: 环境变量
export WX_AI_API_KEY="sk-your-key"
export WX_AI_MODEL="deepseek-chat"

# 方式 B: 配置文件
mkdir -p ~/.wechat-ai-friend
cp config.example.yaml ~/.wechat-ai-friend/config.yaml
# 编辑 config.yaml 填入 api_key

# 3. 启动
python main.py
# 扫码登录后自动进入消息监听
```

## 命令

| 命令 | 说明 |
|------|------|
| `python main.py` | 启动服务（默认） |
| `python main.py login` | 仅扫码登录 |
| `python main.py logout` | 清除登录凭证 |

## 支持模型

所有兼容 OpenAI Chat Completions API 的模型，包括但不限于：

- DeepSeek (deepseek-chat, deepseek-reasoner)
- OpenAI (gpt-4o, gpt-4o-mini)
- 通义千问 (qwen-plus, qwen-max)
- 智谱 GLM (glm-4-flash)
- 任何 `/v1/chat/completions` 端点

## iLink Bot API 端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/ilink/bot/get_bot_qrcode` | POST | 获取登录二维码 |
| `/ilink/bot/get_qrcode_status` | GET | 长轮询扫码状态 |
| `/ilink/bot/getupdates` | POST | 长轮询获取消息 |
| `/ilink/bot/sendmessage` | POST | 发送回复 |
| `/ilink/bot/sendtyping` | POST | 发送输入状态 |

## 项目结构

```
├── main.py             # 入口 (login/logout/run)
├── bridge_service.py   # 核心消息循环
├── wechat_client.py    # iLink Bot API 客户端
├── ai_client.py        # AI API 客户端 (对话历史管理)
├── session_store.py    # 凭证持久化
├── config.py           # YAML 配置管理
├── launcher.bat        # Windows 一键启动
└── requirements.txt
```

## 参考

- [ClawBot 协议分析](https://kadaliao.github.io/posts/wechat-clawbot-protocol/)
- [Tencent/openclaw-weixin](https://github.com/Tencent/openclaw-weixin)
