# play/：主线游玩脚本

像真人一样玩：每步先读屏（state + dialogue_state + ui_snapshot + probe_quests + scene_snapshot），
再按读到的任务目的地 / 对话文字 / 按钮清单决策，禁止盲点。

| 脚本 | 用途 | 备注 |
|---|---|---|
| `play_main_quest.py` | 读任务目的地 → path_check → 移动 → 到达后循环读屏推进（对话选项 / 确定按钮 / 战斗） | 关键词表只覆盖 确定/继续/前往/调查/查看/是/进入；遇到「接近山洞」等剧情选择会停下，需人工/用 `tools/ctl.py` 决策后续 |
| `play_fight.py` | 战斗续打：点「开始战斗」→ 轮换 `battle_skill` 左右槽 → 结束汇报 | 血量 < 100 停手；主线「太行山」战斗是**剧情必败**（约 27 秒后自动进入败北台词），不要误判为脚本失败 |

日常逐步操作优先用 `tools/ctl.py`（`obs / click / go / talk / adv / fight / scan`），
本目录脚本仅用于整段自动流程或复现历史游玩。

输出的日志在 `../debug_shots/`（`play_log.txt`、`play_cave_log.txt`、`play_fight_log.txt`、`play_latest.json` 等）。
主线游玩过程与结论记录在 `../../docs/play-log.md`。
