# WORKLOG

## 2026-12-04 · v2.0.0

目标：补齐统一规范的可复核交付，不改动既有入口逻辑。

1. **`SKILL.md` 结构对齐**：`version` 改 2.0.0；`何时使用`→`触发场景`、`异常与降级`→`失败态`、`最小调用示例`→`一条命令`；补“输出字段归属表”、`blocked/review/partial` 的判定说明、“能力边界”、“自检”三段。原有“执行流程”“领域规则表”“硬性禁止”“文件说明”“改动记录”保留。
2. **新增 `examples/selftest.py`**：真实跑 `init→index→profile→stat_report→emit→check`，29 项断言；2 负例分别验证 `value_column_missing`（`status=blocked` + 退出码 1）与 `artifact_missing`（门禁退出码 1）。
3. **新增 `examples/fixtures/case/`**：3 组 × 10 行合成数据 + 带契约的 `case.json`，文件内自标“合成/虚构数值”。
4. **新增 `eval/rubric.json` + `eval/metrics.py`**：15 条检查；`descriptives_recompute` 用源表逐组重算 mean/sd/n，`n_total_matches_source` 做三方对照，`no_forbidden_phrasing` 检查“无差异/完全相同/无效”这类禁止句式（以“≠”作否定说明的行不计）。
5. **新增 `references/blocked-reasons.md`**（19 码）与 `templates/checklist.json`（14 项）。
6. **`references/output-contract.md` 补“产物与生成条件”表与 7 条未确认项。**
7. **新增 `README.md`、`WORKLOG.md`、`GITHUB_URL.txt`、`scripts/pack.py`。**

未改动：`scripts/kernel.py`、`data_profile.py`、`stat_core.py`、`stat_report.py`、`references/stat-test-selection.md`、`references/reporting-rules.md`。

本轮实跑（本机，非官方评测）：selftest 29/29 通过；metrics 15/15 通过；pack 资源上限通过。

过程中修正的一个自测误报：`no_forbidden_phrasing` 原先把报告里“不显著 ≠ 无差异”这句正确否定也判成违规，已改为排除含“≠/不等于”的行（这是断言口径修正，不是放宽结论）。

已知短板（已写入 README 未验证）：配对/重复测量未实现、事后比较未做、与 scipy 的一致性本轮未重测。
