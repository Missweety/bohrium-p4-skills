# 评分维度与复算协议

题面 4 条维度，无公开权重，评审人工判断。本文件说明"每条维度对应哪个可复算证据"，
以及复算命令。**本协议不等于官方评分口径**，只是让我方交付可被逐项复核。

## 复算命令

```bash
python3 examples/selftest.py                       # 3 正例 + 2 负例
python3 bench/run_bench.py                         # 5 用例 + 基线对照
python3 eval/metrics.py --out OUT --meta META [--reference REF]
python3 scripts/svg_verify.py --svg OUT/figure.svg --csv OUT/data.csv --meta META
```

## 维度映射

| 维度 | 检查 id | 判定 | 证据 |
|---|---|---|---|
| D1 系列区分与标定 | `series_set`、`series_consistent`、`result_schema`、`frame_detected` | 集合相等且框来源明确 | CSV/meta 集合、`detected.box` |
| D2 数据合理 | `csv_header`、`rows_numeric`、`x_monotonic`、`y_in_range`、`reference_accuracy` | 严格递增、不越界、误差达标 | `data.csv`、`reference.csv` |
| D3 重绘对应 | `axis_labels`、`tick_labels`、`series_colors`、`point_counts` | 轴名/刻度/颜色/点数一致 | `figure.svg` 文本与属性 |
| D4 真正可编辑 | `layers`、`text_editable`、`no_bitmap`、`data_objects`、`ids_unique` | 分层、文本节点、无位图 | `verify_report.json` |

## 误差口径

- 折线与对数轴：中位**相对**误差，阈值 3%（仅用于合成夹具）。
- 竖棒：最大**绝对**偏差，阈值 0.25（y 轴 0–10）。
- 对数轴不把相对误差换算成线性误差后比较，避免小值端放大。

## 读报告的顺序

1. 先看 `result.json.status` 与 `reason`；
2. 再看 `checks` 里 `pass=false` 的项及其 `evidence`；
3. 最后看 `verify_report.json`，它只描述 SVG 自身，不描述数据正确性。

## 不做的事

- 不把"用例全过"写成"已达某某分"。
- 不引用他人分数、排名或奖池。
- 不在夹具里植入真实实验数据；全部为合成曲线。
