# WORKLOG

## 2026-12-04 · v2.0.0

目标：补齐统一规范的可复核交付，不改动既有入口逻辑。

1. **`SKILL.md` 结构对齐**：`version` 改 2.0.0；`何时使用`→`触发场景`、`异常与降级`→`失败态`、`最小调用示例`→`一条命令`；新增“输出字段归属表”（每个产物给谁看）、“能力边界”、“自检”三段；`失败态` 前补 blocked/partial 的判定说明。原有“执行流程”“领域规则表”“硬性禁止”“文件说明”“改动记录”全部保留。
2. **新增 `examples/selftest.py`**：按文档顺序真实跑 `init→index→profile→clean→flag→report→emit→check`，32 项断言；2 负例分别验证 `empty_table`（clean_pipeline 退出码 1 + `status=blocked`）与 `artifact_missing`（check 门禁退出码 1）。此前只有人工 SMOKE。
3. **新增 `examples/fixtures/`**：10 行合成表 + 清洗规则 + 带契约的 `case.json`，文件内自标“合成/虚构数值”。
4. **新增 `eval/rubric.json` + `eval/metrics.py`**：13 条检查，行数守恒、缺失前后、异常标记、规则覆盖、报告数字、输入/结果两处哈希全部由 metrics 自行重算。
5. **新增 `references/blocked-reasons.md`**（14 码）与 `templates/checklist.json`（14 项）。
6. **`references/output-contract.md` 补“产物与生成条件”表和 7 条未确认项。**
7. **新增 `README.md`、`WORKLOG.md`、`GITHUB_URL.txt`、`scripts/pack.py`。**

未改动：`scripts/kernel.py`、`data_profile.py`、`clean_pipeline.py`、`flag_outliers.py`、`make_dq_report.py`、`references/cleaning-rulebook.md`。

本轮实跑（本机，非官方评测）：selftest 32/32 通过；metrics 13/13 通过；pack 资源上限通过（17 个文件）。

已知短板（已写入 README 未验证）：夹具规模小、字典口径未对齐、多表合并未实现。
