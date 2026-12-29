# README

题目：科研绘图 · S05 曲线图片的数据恢复与可编辑重绘（`challenge-c429b75d`，2026-12 玻尔月赛）。
本包只交 Skill，不含任何预制的 `data.csv` / `figure.svg` / `result.json` —— 这些必须由平台运行时执行生成。

版本：v2.0.0。

## 怎么跑

```bash
python3 digitize.py <图片> <meta.json> <输出目录>
python3 digitize.py <case目录> <输出目录>
python3 digitize.py --input <case目录> --out <输出目录>

python3 examples/selftest.py                  # 3 正例 + 4 负例（含 2 个注入缺陷）
python3 bench/run_bench.py                    # 5 用例 + 基线对照
python3 eval/metrics.py --out OUT --meta META [--reference REF]
python3 scripts/svg_verify.py --svg OUT/figure.svg --csv OUT/data.csv --meta META
python3 scripts/pack.py                       # 打包 + sha256 + 上限核对
```

依赖：Python 3.9+、Pillow。不依赖渲染器、不联网、不写死绝对路径。

## 复用 / 新写 / 未验证

### 复用

- SVG 生成与配色结构、`layer-*` 分层写法沿自本包 v1。
- 评测框架（rubric → 检查 → 证据）、自测脚本骨架、打包脚本沿自本包 v1 与 v2 早期版本。

### 新写

- 坐标框检测（长深色直线 → 四边；失败回退 `meta.plot_area`；两者皆无则 blocked）。
- 三种纵轴标定：线性、对数、按框高比例。
- 按 meta 颜色逐像素分离；颜色差 < 12 直接拒绝；缺失系列时**一次**保守放宽（110 + 归属裕度 0.6）并登记。
- 折线/竖棒两条提取路径、CSV 契约、17 个拒绝码、`result.json` 最小契约与字段映射表。
- 5 个合成夹具、生成器、自测脚本、基准与朴素基线。

### 未验证（不要当成已成立）

1. **meta.json 真实字段名未知**：只按别名表实现；官方样例若用别的键名会走拒绝路径。
2. **result.json 字段未与官方对齐**：题面只写"平台统一约定"，本包为最小集。
3. **未在真实赛题图上跑过**：夹具为纯色合成图，真实 PNG 的抗锯齿、浅色网格、图内图例未验证。
4. **曲线交叉/遮挡未做拓扑跟踪**：只按列取中位数，交点处可能取到交点像素。
5. **柱状图仅测单系列实心柱**：空心柱、误差线、分组柱未验证。
6. **横轴仅线性**：类别轴/日期轴会按数值处理，可能错位。
7. **图内刻度与 meta 冲突时不自动纠正**：只登记 issue 并保持 `partial`。

## 设计取舍

- 宁可 blocked 也不猜：范围错会让整张 CSV 错，而错数据比没数据更难被发现。
- 不做平滑、插值、峰识别：题面只要求"图上可辨认的曲线数据"。
- 不内嵌位图：`verify_report.json` 的 `no_bitmap` 会直接 fail。
- 不渲染 PNG/PDF：本题不需要，也避免引入不可用渲染器。

## GitHub

本题（S 系列）题面未提公开作品链接加分，`monthly_meta` 记录为 `github: 0`。
`GITHUB_URL.txt` 仍按格式生成，但**不构成加分项**，且当前包尚未推送到该仓库。
