# WORKLOG

## 2026-12-04 · v2.0.0

目标：补齐统一规范的可复核交付，不改动既有入口逻辑。

1. **`SKILL.md` 结构补齐**：frontmatter 加 `version: 2.0.0`（正文版本号同步）；`三种请求与首要成品`→`触发场景`、`一键执行`→`一条命令`、`验收与边界`→`能力边界`；新增 `输入`、`输出`（字段归属表）、`失败态`、`自检`；`能力边界` 内补验收要点与四条边界。原有“五段实际执行”“改动记录（1.0.1 等）”全部保留。
2. **新增 `examples/selftest.py`**：真实跑 `pipeline.py`，34 项断言；2 负例为 `dataset_missing` 与 `target_in_features`。
3. **新增 `examples/fixtures/`**：2 组 × 12 行合成数据 + 带契约的 `case.json` + `plan.json`，自标“合成/虚构数值”。
4. **新增 `eval/rubric.json` + `eval/metrics.py`**：12 条检查；`statistics_recompute` 用源表独立重算 Welch 的 difference/se/df/t（容差 1e-6），`p_consistent_with_ci` 交叉核对“p<0.05 ⇔ 区间不含 0”。
5. **新增 `references/blocked-reasons.md`**（15 码）与 `templates/checklist.json`（14 项）。
6. **`references/output-contract.md` 补“产物与生成条件”表与 7 条未确认项。**
7. **新增 `README.md`、`WORKLOG.md`、`GITHUB_URL.txt`、`scripts/pack.py`。**

未改动：`scripts/pipeline.py`、`references/example-output.md`。

本轮实跑（本机，非官方评测）：selftest 34/34 通过；metrics 12/12 通过；pack 资源上限通过。

过程记录（如实）：
- 初次 selftest 有 2 项失败：① 把输出目录放在夹具目录内，被入口的 `output_inside_input` 规则拒绝（这条规则原来不在我的预期里，是跑出来的），已改为 `input/` 与 `output/` 分离；② 误以为失败时不写 `result.json`，实测失败时会写 `status=failed` + `error` 的失败记录，断言已按实际行为改为“失败记录必须存在且 status=failed，且不得留下 results-table.csv/figure.png”。
- 另修一处自测自身的格式化 bug（`% CI` 被当成格式符）。

已知短板（已写入 README 未验证）：只覆盖 `compare` 模式；失败退出码恒为 0，需读 JSON。
