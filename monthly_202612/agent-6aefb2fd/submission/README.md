# README

题目：多步骤科研数据分析（`agent-6aefb2fd`，2026-12 玻尔月赛）。
本包只交 Skill 与运行脚本，不含预制答案：清洗、统计/预测、图与报告全部由运行时真实数据生成。

版本：v2.0.0。

## 怎么跑

```bash
python3 scripts/pipeline.py --case /input/case.json --plan /app/work/plan.json --out /app/output

python3 examples/selftest.py     # 1 正例全流程 + 2 负例
python3 eval/metrics.py          # 独立复算（含用源表重算 Welch t），全过退出码 0
python3 scripts/pack.py          # 打包 + sha256 + 资源上限核对
```

前置：`plan.json` 必须由 Agent 按数据字典填写（`data`/`mode`/`features`/`target`/`basis`/`missing_values`/`drop_exact_duplicates`/`conversions`/`seed`），`compare` 另需 `independent_units=true`。
依赖：Python 3.10+，`numpy`/`pandas`/`scipy`/`matplotlib`；XLSX 需另装引擎，缺依赖时导出可追溯 CSV 并记录实际命令。不联网、无硬编码路径。

## 复用

- `scripts/pipeline.py`：v2.0.0 前既有，本轮一行逻辑未改（含 preflight 校验、契约字段映射、失败态写法）。
- `references/output-contract.md`、`references/example-output.md`：原有接口与示例说明保留，本轮补产物表与未确认项。

## 新写

- `examples/fixtures/`：**合成**夹具——`case/data.csv`（2 组 × 12 行、全部虚构数值）、`case/case.json`（带 `output_contract`）、`plan.json`（`mode=compare`，`independent_units=true`）。
- `examples/selftest.py`：34 项断言，真实跑 `pipeline.py` 全流程；负例为 `dataset_missing` 与 `target_in_features`，两者都要求 `status=failed`、写明原因、且不留下 `results-table.csv`/`figure.png`。正例目录由 selftest 生成 `run.log`、`journal.jsonl`、`result_snapshot.sha`。
- `eval/rubric.json` + `eval/metrics.py`：12 条检查；`statistics_recompute` 由 metrics 用源表自己算 Welch 的 difference/se/df/t 再比对，`p_consistent_with_ci` 交叉核对显著性结论。
- `references/blocked-reasons.md`：15 个拒绝码。
- `templates/checklist.json`、`scripts/pack.py`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt`。

## 未验证（不要当成已成立）

1. **未在官方案例上运行**：夹具只有 `compare` 模式（2 组 × 12 行合成数据）；`classification`/`regression`/`correlation`/`describe` 与 XLSX/SQLite 输入本轮未跑。
2. **失败时退出码为 0**：拒绝态只写在 `result.json.status`，若平台只看退出码会漏判（未改入口）。
3. **`plan.json` 是 Agent 手写的**：字段映射错了（如把分组当结局）自测不会发现。
4. **预测模式的泄漏检查未实测**：`group_id` 整组留出、训练集内插补/标准化只在代码路径上存在，无夹具验证。
5. **配对/重复测量未实现**，只在文本层提示。
6. **`statistics` 字段名与官方评测口径未对齐**（`difference`/`se`/`df`/`t`/`p`/`ci95`）。
7. **`output_contract` 别名映射未穷尽**：无产出者写 null 并降 `partial` 的路径未用真实契约逐字段验证。
8. **超预算（900s/64 请求）降级路径未实测**。
