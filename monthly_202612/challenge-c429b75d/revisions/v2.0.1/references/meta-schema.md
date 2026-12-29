# meta.json 契约

官方题面只说明 meta.json 提供“坐标刻度、轴类型、轴名称、各系列名称/颜色/图表类型”，未给字段名。
本包按下列规范字段读取，并对常见别名做回退；**两者都不匹配时拒绝执行，不使用默认坐标范围。**

## 规范字段

```json
{
  "chart_type": "line",
  "x": {"min": 0, "max": 10, "label": "Time (s)", "scale": "linear", "ticks": [0, 2, 4, 6, 8, 10]},
  "y": {"min": 0, "max": 1, "label": "Signal (a.u.)", "scale": "linear", "ticks": [0, 0.2, 0.4, 0.6, 0.8, 1]},
  "series": [
    {"name": "Sample A", "color": "#d62728", "type": "line"},
    {"name": "Sample B", "color": "#1f77b4", "type": "line"}
  ]
}
```

| 字段 | 必需 | 取值 | 说明 |
|---|---|---|---|
| `chart_type` | 否 | `line` / `bar` | 缺省按 `line`；含 bar/column/hist/柱 的写法识别为 `bar` |
| `x.min` `x.max` | **是** | 数值 | 横轴为线性；min=max 或 min>max 报错 |
| `y.min` `y.max` | **是** | 数值 | 对数轴要求 min>0 |
| `x.scale` `y.scale` | 否 | `linear` / `log` / `frame_ratio` | `frame_ratio` = 按坐标框高度比例，输出 0–1 |
| `*.label` | 否 | 字符串 | 缺省用 `x`/`y`；有 `unit` 时拼成 `label (unit)` |
| `*.ticks` | 否 | 数值数组 | 缺省自动生成；重绘时只用落在范围内的 |
| `series[].name` | **是** | 字符串 | 重复名称报错 |
| `series[].color` | **是** | `#rgb` / `#rrggbb` / `rgb(r,g,b)` / `[r,g,b]` / 常见颜色名 | 解析失败报错，不猜 |
| `series[].type` | 否 | `line` / `bar` | 与 `chart_type` 不一致时以 `chart_type` 为准 |
| `plot_area` | 否 | `{left,top,right,bottom}` 或 `[l,t,r,b]` | 仅供坐标框检测失败时兜底，用后状态降为 `partial` |

## 别名回退

轴对象键：`x` / `x_axis` / `xAxis` / `xaxis` / `axis_x` / `horizontal_axis`（y 同理）。
轴内字段：`min` / `minimum` / `lower` / `start` / `from` / `begin`；`max` / `maximum` / `upper` / `end` / `to`；
范围也可写成 `range` / `limits` / `extent` / `domain` / `value_range` 的两元素数组。
也可用扁平写法：`x_min` / `xmax` / `x_range`（大小写不敏感）。
系列数组键：`series` / `series_list` / `data_series` / `lines` / `items` / `legend` / `legends` / `curves`；
也接受 `{"A": "#ff0000"}` 这样的映射。
系列内名称：`name` / `label` / `legend` / `title`；颜色：`color` / `colour` / `hex` / `stroke` / `rgb` / `fill`。

## 关键取舍

- 宁可 `blocked`，也不用“图看起来像 0–100”这类猜测补范围：范围错了，整张 data.csv 都错。
- 刻度值只用于重绘与校验，不参与标定；标定只用坐标框两端 + 范围。
- 若 meta 的范围与图上刻度明显冲突，当前版本不自动纠正，会在 `issues` 中记录并保持 `partial`
  （见“未验证”清单）。
