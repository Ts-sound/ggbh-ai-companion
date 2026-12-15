# AI 游戏同伴（外部服务）

与模组内桥接配合：模组提供 `GET /state`、`POST /command`（默认 `127.0.0.1:18765`），本服务负责 LLM 对话、主动建议和网页确认。

## 启动

```powershell
cd F:\workspace\dsh-ws\reverse\modwork\GGBHCheat\companion
uv sync
# 复制并填写配置（不要把真实 Key 提交到仓库）
Copy-Item config.example.json config.json
uv run python server.py
```

打开 `http://127.0.0.1:8765/`。服务启动后会轮询模组桥接；进入游戏存档后顶部显示“模组已连接”。

局域网访问：把 `config.json` 的 `host` 改为本机局域网 IP（当前为 `192.168.0.102`），即可用 `http://192.168.0.102:8765/` 从同一局域网的其它设备打开。模组桥接（`bridgeUrl`）与 Ollama 仍走本机回环地址，无需改。注意不要把该端口暴露到公网。

## 配置

`config.json` 字段与 `config.example.json` 相同：`bridgeUrl`、`llm.baseUrl/apiKey/model`、`persona`、`proactive`。
也可用环境变量覆盖：`COMPANION_LLM_BASE_URL`、`COMPANION_LLM_API_KEY`、`COMPANION_LLM_MODEL`、`COMPANION_BRIDGE_URL`。
LLM 需兼容 OpenAI `POST {baseUrl}/chat/completions` 并支持 tools/function calling。

本地 Ollama 示例（已实测，需模型支持工具调用）：

```json
"llm": {
  "baseUrl": "http://127.0.0.1:11434/v1",
  "apiKey": "",
  "model": "levon82/bonsai-2-uncensored:9b",
  "timeoutSec": 180
}
```

## 使用

在网页聊天：同伴会根据当前游戏状态回复。需要移动时它只会提出建议卡，你点击“确认执行”后主角才会寻路移动；“忽略”不会执行。血量低、进入战斗、切换场景时同伴可能主动提醒或提议（受冷却节流）。

第一阶段动作仅：状态读取、`move_to`、`stop`。战斗、对话、物品/任务尚未接入。

## 测试与模拟模组

```powershell
uv run pytest -q
# 无游戏时用模拟模组验证完整链路：
uv run python tests\mock_mod.py 18765   # 另一个终端
$env:COMPANION_BRIDGE_URL='http://127.0.0.1:18765'
uv run python server.py
```

## 已知限制

- 会话只保存在内存，重启服务会清空；建议卡也会丢失。
- 修改器面板打开时模组拒绝移动（`ui_blocking`）。
- LLM 延迟决定回复速度；主动建议不是实时控制。
- 仅监听本机回环地址；不要把端口暴露到局域网/公网。
