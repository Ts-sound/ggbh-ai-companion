"""GGBH 桥接交互工具包（读屏 + 动作）。

模块划分：
- bridge : 与模组 CompanionBridge（127.0.0.1:18765）的 HTTP 客户端
- screen : 结构化读屏（state / dialogue / UI 可交互元素 / 任务 / 场景 / HUD 读数）
- actions: 动作（移动、点击、对话推进、战斗、灵气扫描、截图）

入口：`companion/tools/ctl.py`（统一 CLI）。
"""
