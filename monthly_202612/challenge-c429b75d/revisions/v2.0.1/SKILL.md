---
name: curve-digitizer
description: 从二维折线图或竖棒图的 PNG/JPG 中恢复可辨认的数据，输出 data.csv、分层可编辑 figure.svg、机检报告与 result.json。需要 meta.json 给出坐标范围、轴类型、轴名称与系列颜色；无法可信标定或分系列时返回 blocked，不猜数值、不内嵌位图。
version: 2.0.1
---

# 曲线图片的数据恢复与可编辑重绘

把只剩位图的曲线图恢复成数据表和可编辑矢量图。恢复值是**按像素标定的估读**，
不等于原始测量记录；不得在产物或汇报中声称等同原始数据。

## 第 0 节 强制执行协议（最高优先级）

1. **先骨架后完善**：确认输出目录后，**立即**写 `result.json`，至少含
   `status="partial"`、`outputs=[]`、`checks`、`notes`。此后每完成一步就更新它。
   进程中途崩溃时，这份骨架就是该次运行的真实交付状态。
2. **一条命令跑到底**，不手工改 CSV 数值、不手工补点、不手工调 SVG 坐标。
3. **失败也要交卷**：任何一步失败仍要写 `result.json`，`status=blocked`，
   `reason.code` 与 `reason.detail` 齐全，`outputs=[]`。
4. **预算护栏**：累计运行超过 600 秒即停止新增工作、转入收尾（本包自动记 `partial`）。
5. **写盘自检**：写 `result.json` 前确认 JSON 可解析、`outputs` 里的文件真实存在、
   `issues_summary.total` 等于 `issues` 长度。
6. **不假设路径**：脚本都在包内 `scripts/`；不要在 SKILL 里写死绝对路径。

## 一条命令

```bash
python3 digitize.py <图片> <meta.json> <输出目录>
python3 digitize.py <case目录> <输出目录>
python3 digitize.py --input <case目录> --out <输出目录>
```

三种写法等价；包根 `digitize.py` 转发到 `scripts/digitize.py`。
目录形态下按 `references/input-contract.md` 的规则自动发现图片与 meta；
候选不唯一时报 `input_ambiguous` 并列出候选，不猜。

输出目录得到：

| 文件 | 内容 |
|---|---|
| `data.csv` | 表头固定 `series,x,y`，每行一个估读点 |
| `figure.svg` | 分层可编辑：`layer-axes` / `layer-data` / `layer-labels` / `layer-legend` |
| `verify_report.json` | SVG 机检结果（分层、可编辑、与 CSV 一致） |
| `run.log` | 真实执行轨迹（argv、发现结果、各步状态、耗时） |
| `journal.jsonl` | 追加式事件流，一行一个 JSON，便于机读 |
| `budget.json` | 时间预算记账（本包不调用模型，模型请求恒为 0） |
| `result_snapshot.sha` | 结果与产物的 sha256 快照 |
| `result.json` | `status` / `outputs` / `issues_summary` / `checks` / `notes` / `detected` |

退出码：`0` 成功，`1` 部分成功，`2` 无法可信处理，`3` 参数错误。
**非 0 时 result.json 已写出，必须读取它并原样引用原因。**

## 执行步骤（AI 按此顺序做）

1. 读输入：优先 `case.json` 的提示键，其次目录内 `meta*.json`，再找唯一图片。
2. 跑命令，不做额外加工。
3. 读 `result.json`：
   - `success` → 汇报系列数、点数、坐标框来源、轴范围、机检结论。
   - `partial` → 逐条列 `issues`：缺系列 / 低覆盖 / 颜色接近 / 容差放宽 / 框来自 meta。
   - `blocked` → 原样引用 `reason.code` 与 `reason.detail`，写明未生成哪些产物。
4. 汇报时区分"已生成"与"未生成"，不要把骨架当成果。

## 判定契约

| 维度 | 合格线 | 证据位置 |
|---|---|---|
| 系列区分与标定 | CSV 系列集合等于 meta 声明；框来自检测或 meta | `result.json.detected`、`verify_report.json:series_consistent` |
| 数据合理 | x 严格递增、y 在轴范围内、点数与覆盖相符 | `checks:data_in_range`、`coverage` |
| 重绘对应 | 轴名称/刻度/系列颜色出现在 SVG 文本与属性中 | `verify_report.json:axis_labels,tick_coverage` |
| 真正可编辑 | ≥3 个 layer 分组、≥4 个 `<text>`、无 `<image>`、path/rect 带 `data-series` | `verify_report.json:layers,text_editable,no_bitmap,data_objects` |

## 自检与基准

```bash
python3 examples/selftest.py     # 3 正例 + 4 负例（含 2 个注入缺陷），真实执行
python3 bench/run_bench.py       # 5 用例 vs 朴素基线，写 bench_report.md
python3 eval/metrics.py --out <输出目录> --meta <meta.json> [--reference <参考.csv>]
python3 scripts/pack.py          # 打包 + sha256 + 资源上限核对
```

## 失败就拒绝

坐标框测不出、meta 缺范围、系列同色、无匹配像素 → 对应拒绝码，见
`references/blocked-reasons.md`。不按数据外接矩形推范围，不按出现顺序分配系列。

## 能力边界

- 只恢复图上视觉可辨认的曲线；不做峰值解析、不做物相或统计推断。
- 严禁把原 PNG/JPG 嵌入 SVG；`<image>` 出现即判不合格（机检会 fail）。
- 不做任意图片矢量化；超出二维折线/竖棒范围应直接 blocked。

## 文件职责

`references/` 输入契约、meta 契约、产物契约、result 字段、拒绝码、自检清单；
`eval/` rubric 与复算脚本；`bench/` 基准与基线；`examples/` 夹具与自测；
`templates/` 自检清单模板；`environment/` 依赖与运行环境声明。

标定前检查坐标与像素框范围。数值溢出、无效颜色分量和不支持的非线性轴会阻止重绘，需补正原图信息后再计算。

宽幅曲线最多保留 800 个采样点。按横坐标分段取原始列的局部最高和最低点，同时保留两端。与两个系列颜色等距的像素不分配给任何系列。合成图可用 python3 examples/make_fixtures.py 重新生成。
