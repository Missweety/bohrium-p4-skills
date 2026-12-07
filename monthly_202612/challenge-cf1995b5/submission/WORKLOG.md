# WORKLOG — v2.0.0（2026-12-04）

本轮目标：把"设计实验方案"补成可独立复算的交付——七段契约入口、可枚举的失败态、
不复用被测脚本的验收。全部验证在 `examples/_out/` 的**合成**夹具上完成
（合成设备表/价格表/背景说明 + 5 步方案 + 三版候选 + 2 个负例），不是官方样例。

## 改了什么

1. `SKILL.md` 从 v1.3.0 升到 v2.0.0：正文重排为
   触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检七段；
   保留「六类要素判定口径」「执行流程（14 步）」与「文件说明」作为附录；
   把原先散在正文里的"真实工作单优先""可核验的对照/敏感性/资源权衡"两节压进
   输入与能力边界，删掉过程性叙述（如评测回执编号）只留可执行约束。
2. 新增 `examples/selftest.py`：正例真实跑 init/index → design_checklist →
   failure_chain → emit → check，31 项断言；负例 1 缺 `case.json`（`status=blocked` 且写
   `case.json not found`），负例 2 只有一版候选且风险不足（`design_checklist` 退 1，
   errors 含 `versions < 3` 与 `risks < 3`）。
   三件套 `run.log` / `journal.jsonl` / `result_snapshot.sha` 由 selftest 生成。
3. 新增 `eval/rubric.json`（12 条）与 `eval/metrics.py`：独立读 `result.json`、`checklist.json`
   与交付目录，复算步骤绑定、版本差异、算术、风险五段、参数依据；12/12 通过。
4. 新增 `references/blocked-reasons.md`：26 个拒绝码，覆盖输入缺失（`case_json_missing`、
   `target_missing`）、字段非法（`parameter_basis_invalid`、`steps_unbound`）、
   算术冲突（`arithmetic_mismatch`、`budget_overrun`、`schedule_overrun`）、
   证据不足（`parameter_value_untraceable`、`pilot_claim_fabricated`）。
5. 新增 `templates/checklist.json`（14 项）、`scripts/pack.py`、`README.md`、本文件。
6. `scripts/kernel.py` 的 `case_path` 与 `draft` 不再写 `abspath`，运行产物（contract.json）
   不再带本机绝对路径。
7. `references/output-contract.md` 末尾补 10 条「未经官方样例确认」。

## 为什么改

- 旧包只有一份很长的 SKILL.md，缺"失败态"与"能力边界"的明确段落，`partial` 与 `blocked`
  的判定散落在"异常与降级"表里；读的人无法判断"脚本 PASS"到底保证了什么。
- 旧包的验收只有 `design_checklist.py` 与 `kernel.py check`，两者都是被测链路的一部分；
  没有独立复算，也没有负例。合成夹具显示：`check` 只核对契约字段与工件存在，
  不核对"三版是否真的不同""算术是否自洽"，这部分必须由独立脚本补。
- 旧包没有任何拒绝码清单；本次把 26 条落成表格，并与 selftest 的断言一一对应。

## 实测记录（合成夹具）

- 正例：`design_checklist` `verdict=pass errors=0 warnings=0 assumed=1 steps=5`；
  耗材小计 1320 = 预算 1320 ≤ 上限 5000；工时 9 h ≤ 窗口 14 h；设备 HP-1 9 h ≤ 14 h；
  `failure_chain` 输出 `steps=5 risks=3 unmapped=0 p0=0`；
  `kernel.check` PASS（四件必交工件事实存在）；
  `result.json` `status=ok`、`limits` 空、`plan_versions=3`、`risks=3`、`parameter_basis=4`；
  `recommendation.id=B` 且写了牺牲项。
- 负例 1（缺 `case.json`）：`init rc=1`，`contract.json={"status":"blocked","missing":"case.json not found"}`。
- 负例 2（1 版候选 + 1 条风险 + changes 过短）：`design_checklist rc=1`，
  errors 含 `risks < 3`、`versions < 3`、`version A changes too thin`。
- `eval/metrics.py`：12/12。`scripts/pack.py`：见 `dist/*.manifest.json`。

## 没做的事

- 没有提交、没有打分，不声称任何官方评测结论。
- 没有用真实工作单、真实设备手册/价格表、真实多版方案跑过；这些列在 README 的「未验证」里。
- `scenario_audit.py`、`section_audit.py`、`basis=power` 的功效分支本轮未纳入自测，
  如实写在 README，不写成已验证。
