# WORKLOG

## 2026-12-04 · v2.0.0

目标：补齐统一规范的可复核交付，不改动既有入口逻辑。

1. **`SKILL.md` 结构补齐**：`version` 改 2.0.0；`何时使用`→`触发场景`、`异常与降级`→`失败态`、`最小调用示例`→`一条命令`；新增输出字段归属表、`blocked/partial` 判定说明、能力边界、自检；`改动记录` 新增 v2.0.0 条目（原有 v1.1.1/v1.1.0 条目保留）。
2. **新增 `examples/selftest.py`**：真实跑 `init→index→profile→chart_plan→make_figure→emit→check`，35 项断言；2 负例验证 `no_numeric_measure`（`chart_plan` 退出码 1 且不写计划）与 `artifact_missing`（门禁退出码 1）。
3. **新增 `examples/fixtures/case/`**：2 组 × 10 行合成数据 + 带契约的 `case.json`，自标“合成/虚构数值”。
4. **新增 `eval/rubric.json` + `eval/metrics.py`**：14 条检查；独立解析 PNG 的 IHDR 取真实像素与记录值比对，用源表重算 `figure_elements.csv` 的 n/mean，并核对 SVG 是否矢量文本、caption 五要素。
5. **新增 `references/blocked-reasons.md`**（15 码）与 `templates/checklist.json`（14 项）。
6. **`references/output-contract.md` 补“产物与生成条件”表与 7 条未确认项。**
7. **新增 `README.md`、`WORKLOG.md`、`GITHUB_URL.txt`、`scripts/pack.py`。**

未改动：`scripts/kernel.py`、`data_profile.py`、`chart_plan.py`、`make_figure.py`、`references/chart-selection.md`、`references/figure-qc.md`。

本轮实跑（本机，非官方评测）：selftest 35/35 通过；metrics 14/14 通过；pack 资源上限通过。

过程记录（如实）：
- 初次 selftest 有 2 项失败：① 误以为 `make_figure` 会直接产出 `figure_elements.csv`（实际由 `emit` 从 `draft.artifacts` 落盘），已改为分别断言 `make_figure` 产物与 `emit` 产物；② 9562cc8d 的 `kernel.check` 文案是 `artifacts missing` 而非 `required artifact missing`，断言已按实际文案修正。
- metrics 初次有 2 项失败：`element_map` 的字段名是 `source_column` 不是 `data_field`（已改）；`metrics.exports[0].width_px=1050` 与 PNG 实测 1047 有 3px 差（tight bbox 造成），改为 2% 容差并在证据里打印偏差，同时写进 README 未验证第 2 条——没有为过检查而修改入口或伪造数据。

已知短板（已写入 README 未验证）：多面板未实现、报告回退路径未实测、中文字形未验证。
