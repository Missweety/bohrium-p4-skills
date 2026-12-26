# Worklog — challenge-1e85736f

## Round 3（2026-12-04）按统一规范 v2.0.0 补齐交付物

目标：把"单窗增量审计"从脚本 + 步骤说明，变成可复现、可机检的最小交付包；不改判定策略。

### 改了什么

1. 新增 `examples/fixture/`（合成：config.json、snapshot_prev.json、records_raw.jsonl、case.json）
   与 `examples/selftest.py`：真实调用 `increment_audit.py`，再用 `kernel.py emit/check` 落盘，
   1 正例 + 2 负例共 30 项断言，覆盖重复合并、延迟入库、无日期不推进快照、提醒截断。
2. 新增 `eval/rubric.json`（13 项）与 `eval/metrics.py`：独立复算计数闭合、why_new 四要素、
   抑制原因、快照推进与提醒优先级。
3. 新增 `references/blocked-reasons.md`：把异常与退出信号映射成拒绝码。
4. 新增 `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`；
   `GITHUB_URL.txt` 改为统一首行链接。
5. `SKILL.md` 版本升到 2.0.0，补齐规范要求的七段（新增"自检"与"能力边界"）；
   `references/output-contract.md` 追加"产物清单"与"以下字段未经官方样例确认"。

### 为什么

- 原包只有步骤清单，没有自动断言：selftest 把"窗口内到底发生了什么"变成可复现的计数。
- 追新类任务最怕"重复推送"和"漏检"，所以断言集中在去重键唯一、快照推进与 no_date 延后判定。
- 原包没有拒绝码表，负例无法判定是否按预期拒绝。

### 未解决

见 README 的"未验证"七条，核心是缺真实导出字段形态与平台固定案例。
