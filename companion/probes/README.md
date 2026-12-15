# probes/：历史接口实测脚本（第 1–11 轮）

用于逐轮验证模组桥接接口，**只留档，不再作为日常工具**（日常用 `tools/ctl.py`）。
前提：游戏已进存档并在地图内（`uv run python tools/debug_game.py flow` 进档）。
输出：`debug_shots/`；结论：`../../docs/api-test-results.md`。

| 脚本 | 轮次 | 验证内容 |
|---|---|---|
| `probe_test.py` | 1（v12） | 探针接口：`probe_units/probe_bag/add_money/probe_builds/path_check/chat/dialogue_*/use_item` |
| `probe_test2.py` | 2（v13） | 回血丹（`set_hp` + 六品化瘀丹 + 背包差分）、`give_item`、`enter_build`、`battle_start/skill/exit` |
| `probe_test3.py` | 3（v14） | 对话深读（画面文本/选项按钮）、选项映射、give 确认、战斗技能轮询+退出 |
| `probe_test4.py` | 4 | screen-aware：chat 按画面文字选选项；give 连读连点；attack 正规开战 |
| `probe_test5.py` | 5 | give 等打字完读选项再确认；走到 NPC 旁再 attack |
| `probe_test6.py` | 6 | give 等「确定」出现再点并验数量；相邻 attack |
| `probe_test7.py` | 7 | give 等打字完点下一句再确认；`battle_confirm` 模板点确定进战斗 |
| `probe_test8.py` | 8 | 每步先激活游戏窗口再截图/读界面/点击 |
| `probe_test9.py` | 9 | 全部走接口点击：`ui_click_text` 按文字 + `dialogue_option` |
| `probe_test10.py` | 10（v17） | screen-aware 决策循环：observe（state+dialogue+`ui_snapshot`）→ decide → act；give 全链、attack→VS→战斗→退出 |
| `probe_test11.py` | 11（v22） | 通用层 `invoke/get/scene_snapshot` + `probe_quests` 主线任务实读 |

> 第 10 轮起模板点击（`battle_confirm.png`）已弃用：窗口切到后台会截到别的程序；改为 `ui_click` 按元素 path/text 点击。
