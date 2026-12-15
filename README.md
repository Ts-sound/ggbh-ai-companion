# GGBH AI Companion — 《鬼谷八荒》AI 同伴与修改器

为《鬼谷八荒》（1.2.104.259，MelonLoader / IL2CPP）制作的模组 `MOD_GGBH01`：
游戏内修改器面板 + 对话式 AI 游戏同伴。网页里用中文跟 AI 聊天，它会观察你的
角色状态、主动提建议（移动等），**经你确认后才通过游戏原生 API 执行**。

## 组件

| 目录 | 说明 |
|---|---|
| `ModProject/` | 模组本体（C#，netstandard2.1）：原生 UGUI 修改器面板（Insert 呼出，默认隐藏）、游戏内桥接服务（`127.0.0.1:18765`，状态/事件/命令） |
| `companion/` | 外部同伴服务（Python + FastAPI，uv 管理）：中文聊天网页、建议确认卡、主动建议、SSE 状态推送；LLM 走 OpenAI 兼容接口（本地 Ollama 即可） |
| `debug/` | 导出好的模组包（`Mod_GGBH01`），含预编译 DLL |

## 快速开始

1. 构建模组（需把 csproj 里的游戏 Managed DLL 路径改成你自己的）：
   `dotnet build ModProject/ModCode/ModMain/ModMain.csproj -c Release`
   将 DLL 放到游戏的 `Mod/GGBH01/.../dll/`（或用游戏内「模组→制作模组→编辑→进入游戏调试」流程加载，见下）。
2. 启动同伴服务（在 `companion/` 目录）：
   `uv sync && uv run python server.py`
   打开输出的局域网地址（如 `http://192.168.0.102:8765/`），配置见 `companion/config.example.json` → 复制为 `config.json`。
3. 进游戏后按 **Insert** 呼出/隐藏修改器面板。想自己操控测试可用 `companion/debug_game.py flow`
   （pynput + pyautogui + OpenCV 模板匹配，自动走「模组→制作模组→编辑→进入游戏调试→是→进入八荒→第一个存档」）。

> ⚠️ 同伴服务无鉴权、只适合绑本机/可信局域网地址，**不要做端口映射暴露到公网**。
> 模组桥接只监听回环地址 `127.0.0.1:18765`，不要改成局域网 IP（游戏内以外的进程连不上）。

## 桥接 API（模组侧，`http://127.0.0.1:18765`）

- `GET /health`、`GET /state?since=<seq>`（状态 + 事件增量）、`POST /command`
- 命令：`move_to{x,y}`（`SelectPosi`+`MovePlayerPosi` 组合）、`stop`，以及实测探针
  `probe_units / probe_bag / probe_builds / chat / dialogue_* / use_item / give_item / path_check / add_money / set_hp / god / enter_build / close_all_ui / battle_*`
- 关键数据：灵石 = 背包条目 propsID **10001** 的 count（不在 UI 显示列表里）

逐项接口的签名盘点见仓库外文档记录；实测结论（移动/背包/灵石/对话/吃药等）已沉淀在开发记录中。
