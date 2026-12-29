# result.json 字段（非官方定义）

**重要：题面只写“符合平台统一约定的 result.json”，没有给字段表，本机也没有拿到官方样例。
下列字段是本包的最小集约定，不得声称与官方一致。** 拿到官方样例时应只改
`scripts/emit_result.py` 的写出函数与 `RESULT_MAP` 一处，不改其余逻辑。

```json
{
  "status": "success | partial | blocked",
  "reason": {"code": "...", "detail": "..."} ,
  "outputs": [{"path": "data.csv", "kind": "table", "rows": 1025}],
  "issues_summary": {"total": 0, "by_type": {}, "by_severity": {}},
  "issues": [{"type": "low_coverage", "severity": "warn", "detail": "...", "evidence": "image"}],
  "checks": [{"id": "csv_header", "pass": true, "evidence": "首行='series,x,y', 数据行=1025"}],
  "notes": ["数据为按像素标定估读的结果，不等于原始测量记录"],
  "detected": {"box": {...}, "box_source": "detected", "x_scale": "linear",
                "y_scale": "log", "x_range": [0, 10], "y_range": [10, 1000],
                "coverage": {"Counts": 0.98}, "series_points": {"Counts": 517}},
  "schema_note": "字段未经官方样例确认；status 取值 success/partial/blocked 为本包约定"
}
```

## 字段语义

| 字段 | 说明 |
|---|---|
| `status` | `success` 全部校验通过；`partial` 有降级（缺系列、低覆盖、坐标框取自 meta）；`blocked` 无法可信处理 |
| `reason` | 仅 `blocked` 时非空，`code` 见 `blocked-reasons.md` |
| `outputs` | 实际写出的文件，路径相对输出目录；`blocked` 时为空数组 |
| `issues_summary` | 按类型与严重度计数，`total` 等于 `issues` 长度 |
| `checks` | 每项带 `id`、`pass`、`evidence`；`evidence` 必须是数值/路径/原文，不能是“已检查” |
| `notes` | 对使用者的限制说明，至少包含“估读值≠原始记录” |
| `detected` | 标定与分离的中间结果，供评审复核，不作为分数声明 |

## 与平台 attempt 状态的区别

平台 bundle 的 `handoff.status`（success/partial/failed/stuck）用于提交包，不是本文件的字段。
本文件描述的是**一次运行的结果**；两者不要混用，也不要把本文件的 `status` 写成 `complete`。
