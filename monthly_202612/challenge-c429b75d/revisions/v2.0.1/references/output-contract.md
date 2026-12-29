# 产物契约

三个必需产物由 `scripts/digitize.py` 在运行时生成，随包不预置任何结果文件；
另有两个证据文件（`verify_report.json`、`run.log`）用于复核。

## 0 文件一览

| 文件 | 必需 | 说明 |
|---|---|---|
| `data.csv` | 是 | 恢复的数据表 |
| `figure.svg` | 是 | 可编辑重绘 |
| `result.json` | 是 | 运行状态与证据 |
| `verify_report.json` | 否 | SVG 机检报告，由 `svg_verify.py` 生成 |
| `run.log` | 否 | 人读执行轨迹（argv、发现、各步状态、耗时） |
| `journal.jsonl` | 否 | 机读事件流，一行一个 `{ts,event,detail}` |
| `budget.json` | 否 | 预算记账；本包不调用模型，`model_requests` 恒为 0 |
| `result_snapshot.sha` | 否 | `result.json` 与所列产物的 sha256，一行一个 |

## 1 data.csv

- 编码 UTF-8，行尾 `\n`，逗号分隔，无索引列。
- 首行必须**恰为** `series,x,y`（小写、无空格、无 BOM）。
- 每行一个估读点：`series` 与 meta 的系列名称逐字一致；`x`、`y` 为十进制数，6 位有效数字。
- 同一系列内 `x` 严格递增；不同系列按 meta 顺序连续排列。
- 竖棒图为每根棒一行，`x` 取棒中心，`y` 取棒顶。

## 2 figure.svg

- 纯矢量，根元素 `<svg>` 带 `viewBox`。
- 必须分层：`<g id="layer-axes">`、`layer-data`、`layer-labels`、`layer-legend` 至少 3 类。
- 文字必须是 `<text>`，包括轴名称、刻度值、图例名称；不得把文字转成路径。
- 数据对象必须是 `<path>`（折线）或 `<rect>`（竖棒），带 `data-series` 与唯一 `id`；
  折线额外带 `data-points`。
- 坐标轴范围、刻度、轴名称、系列颜色须与 meta 一致。
- **禁止**出现 `<image>`、`data:image`、base64 位图或任何对原图的引用。
- 允许说明性 `<title>` / `<desc>`，但其中不得声称恢复的是原始测量记录。

## 3 result.json

最小字段集，见 `result-schema.md`。关键约束：

- `status=blocked` 时必须写 `reason.code` 与 `reason.detail`，`outputs` 为空数组。
- `status=partial` 时必须有至少一条 `issues` 记录，且 `checks` 里标明是哪项未达标。
- `checks` 每条含 `id`、`pass`、`evidence`，`evidence` 写实际数值或路径，不写“已检查”。

## 4 一致性要求

- `outputs` 列出的文件必须真实存在于输出目录。
- `issues_summary.total` 必须等于 `issues` 数组长度。
- `detected.box` 与 `detected.box_source` 必须与生成时使用的一致；`box_source=meta` 时状态不得为 `success`。
