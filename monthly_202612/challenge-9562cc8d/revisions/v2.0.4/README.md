# README

题目：科研数据可视化与制图（`challenge-9562cc8d`，2026-12 玻尔月赛）。
本包只交 Skill 与运行脚本，不含预制答案：图必须由平台运行时读取真实数据渲染生成。

版本：v2.0.0。

## 怎么跑

```bash
python3 scripts/kernel.py init --case /input/case.json --out work
python3 scripts/kernel.py index --materials /input --out work
python3 scripts/data_profile.py --input /input/<data>.csv --out work
python3 scripts/chart_plan.py --input /input/<data>.csv --out work --intent auto
python3 scripts/make_figure.py --input /input/<data>.csv --plan work/chart_plan.json --out work
cp work/figure.png work/figure.svg work/caption.md work/element_map.json work/chart_plan.json \
   work/figure_meta.json /app/output/
python3 scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output
python3 scripts/kernel.py check --out /app/output --contract work/contract.json

python3 examples/selftest.py     # 1 正例全链路 + 2 负例
python3 eval/metrics.py          # 独立复算正例产物（含解析 PNG 头），全过退出码 0
python3 scripts/pack.py          # 打包 + sha256 + 资源上限核对
```

依赖：Python 3.9+，标准库 + `matplotlib`（缺 matplotlib 时回退 `reportlab`，再不行则 `FAIL` 而不静默降级）。不联网、无硬编码路径。

## 复用

- `scripts/kernel.py`、`data_profile.py`、`chart_plan.py`、`make_figure.py`：v2.0.0 前既有，本轮一行逻辑未改。
- `references/chart-selection.md`、`references/figure-qc.md`：原有图型判定与被否决理由清单保留。
- `references/output-contract.md`：原有字段表保留，本轮补产物表与未确认项。

## 新写

- `examples/fixtures/case/`：**合成**夹具——`data.csv`（2 组 × 10 行、全部虚构数值）与带 `output_contract` 的 `case.json`。
- `examples/selftest.py`：35 项断言，真实跑 `init→index→profile→chart_plan→make_figure→emit→check`；负例为“无数值列 → `no_numeric_measure`”与“门禁缺产物 → `artifact_missing`”。正例目录由 selftest 生成 `run.log`、`journal.jsonl`、`result_snapshot.sha`。
- `eval/rubric.json` + `eval/metrics.py`：14 条检查；其中 `figure_png_valid` 与 `png_meta_matches_file` 由 metrics 自己解析 PNG 的 IHDR 得到真实像素，`element_values_recompute` 用源表重算均值与 n。
- `references/blocked-reasons.md`：15 个拒绝码。
- `templates/checklist.json`、`scripts/pack.py`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt`。

## 未验证（不要当成已成立）

1. **未在官方案例上运行**：夹具为 2 组 × 10 行合成数据；多组、含缺失列、时间序列、真实测量误差的图未验证。
2. **`metrics.exports[].width_px` 与 PNG 实测有 3px 差**：前者是名义宽度（in × dpi），后者受 `bbox_inches="tight"` 影响。metrics 按 2% 容差核对——平台若要求精确相等会不一致。
3. **matplotlib 缺失时的 `reportlab` 回退路径本轮未实测**（本机有 matplotlib）。
4. **多面板/子图未实现**，`element_map` 只覆盖单图。
5. **字体与中文渲染未验证**：本机用默认 DejaVu，中文可能缺字形。
6. **`status` 枚举与 `metrics.caption_check` 键名未与平台对齐**。
7. **像素上限 2750 为本包自定**，题面真实上限未知。
8. **超预算降级路径未实测**（900s/64 请求）。

## 本轮可复核迭代（2.0.3）

- 新增 `scripts/db_extract.py`：只读 SQLite → CSV（拒绝写操作/多语句，空结果不生成空壳，输出 SHA256 血缘）。
- 新增 `scripts/readability_check.py`：PNG DPI/栏宽、SVG title/desc/字号、配色近似/灰度冲突与类别警告。
- 新增 `examples/db_readability_test.py`（17 项本地检查，非官方评分）。

```bash
python3 examples/db_readability_test.py
python3 examples/selftest.py
```
