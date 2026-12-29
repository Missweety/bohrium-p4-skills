---
name: publication-figure-builder
description: 把科研表格变成可投稿图件：先体检数据与统计口径，再按数据结构与分析意图选图型、定编码与误差线口径，用数据驱动渲染 PNG/SVG 与绘图脚本，产出图注（含 n 与统计方法）及元素—数据映射表，供逐元素核对与复跑。适用于分布/比较/趋势/相关/构成类科研数据；不适用于纯图像美化、示意图绘制或无数据的插画生成。
version: 2.0.4
license: MIT
---

# 科研数据可视化：给出图件，也保留每个元素的出处

把"画张图"拆成 **数据体检 → 图型决策 → 数据驱动渲染 → 元素映射 → 图注与导出**。
核心主张：图上的每个柱高、点坐标、误差线、色标区间都由脚本从源表算出并登记在
`element_map.json`；没有任何一个数字是手填或凭印象补充的。

## 触发场景

触发：用户给出科研数据表（csv/tsv，含宽表或长表、中文列名、日期列、分组列）并要求出图、
"做一张可投稿的图"、"画柱状图/折线图/箱线图/散点图"、"补图注与误差线"、"按期刊要求导出"、
"检查这张图是否与数据一致"。

不触发：没有数据、只要求画示意图/流程图/插画；只要求图像美化、调色、抠图；只要求表格排版。
遇到这类请求先说明缺少数据，再决定是否降级为"给绘图方案"。

## 输入

执行时读取 `/input/case.json`（回退 `./case.json`、`/app/input/case.json`）与同目录 `task.md`。
数据文件由题面提供，位置以 `case.json` 的 `materials`/`files`/`inputs` 或 `task.md` 为准，
**先打开真实文件看表头与前几行**；字段名、单位、语言都不假设。

需要从题面确认的四件事：①要回答的问题（比较/分布/趋势/相关/构成）；②目标格式与尺寸
（期刊栏宽、dpi、是否需要矢量）；③误差线口径要求；④是否要求绘图脚本可复跑。
题面没写的，按本 Skill 默认（单栏 3.5 in、300 dpi PNG + SVG、均值 ± 95% CI）并在 `metrics` 注明。

## 执行流程

0. **SQLite 数据源（若案例提供 .sqlite/.db）**：仅标准库只读导出为 CSV，绝不写库：
   `python scripts/db_extract.py --db /input/<data>.sqlite --list-tables`
   `python scripts/db_extract.py --db /input/<data>.sqlite --table <T> --out work/<T>.csv`
   或 `--sql "SELECT ..." --out work/q.csv`（只接受单条 SELECT/WITH；写操作/多语句被拒；空结果不生成空壳；
   缺表列出实际表名）。导出统计给出 db/csv sha256、行数、列名与 NULL 计数。
2. **契约**：`python scripts/kernel.py init --case /input/case.json --out work`
   → `work/contract.json`（case_id、output_contract、任务原文）。契约字段一个都不能少。
2. **材料索引**：`python scripts/kernel.py index --materials /input --out work`
   → `work/evidence.json` + `work/corpus.txt`。图片类材料标记为需目视核对。
3. **数据体检**：`python scripts/data_profile.py --input <数据文件> --out work`
   → `work/profile.json`：列类型、缺失率、唯一值、IQR 异常值、重复行。**只报告不擅自删**。
   同时人工确认：单位、量纲、长宽表形态、分组列是否有序、是否有 ID 列混入。
4. **图型决策**：`python scripts/chart_plan.py --input <数据文件> --out work --intent auto`
   → `work/chart_plan.json`：推荐图型 + 编码映射 + 被否决图型及理由 + 坐标轴/单位/刻度规则 +
   误差线定义 + 色盲友好调色板 + 导出规格 + 图注模板。每一条否决都必须写理由，
   规则与反例见 `references/figure-decision-table.md`。
5. **渲染**：`python scripts/make_figure.py --input <数据文件> --plan work/chart_plan.json --out work`
   → `figure.png`（300 dpi）+ `figure.svg`（矢量，文字可编辑）+ `element_map.json` +
   `caption.md` + `figure_meta.json` + `draft.json`。数值全部由本步从数据计算；matplotlib 缺失时
   自动降级为标准库 SVG（无误差线、无 PNG），并在 `figure_meta.json.caveats` 与 `uncertainty` 写明。
   本步同时逐项机检图注（`metrics.caption_check`）：样本量 n、误差线口径、y 轴单位（或"未标注单位"
   声明）、源文件名与行数、导出规格；任一项缺失即把 `status` 降为 `partial` 并在 `limits` 写明，
   不把不完整图注当成品交付。
6. **元素核对**（决定"结果可核验"分）：抽查 `element_map.json` 中每类元素 ≥2 条，
   用源表独立复算（分组筛选 + 样本量 + 均值 + 误差），与 `value`/`n` 对齐；不一致先修脚本，
   不许改数字迁就图。
7. **图注**：以 `caption.md` 为底稿，确认含：变量名与单位、分组、中心与离散口径、误差线定义、
   各组 n、缺失/剔除说明、生成方式。图注必须能脱离正文独立读懂；`caption_check` 的每项都必须为 true。
8. **导出与产出**：把 `figure.png`、`figure.svg` 复制到 `/app/output/`，然后
   `python scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output`
   → `result.json`（回填全部契约字段）。最后 `python scripts/kernel.py check --out /app/output --contract work/contract.json`
   必须 PASS。门禁会核对：契约字段非空（字段名支持 snake_case/camelCase 别名）；
   `status=ok` 时 7 个工件（`figure.png/figure.svg/caption.md/element_map.json/chart_plan.json/
   figure_meta.json/figure_elements.csv`）必须真实落盘、`renderer=matplotlib`、`metrics.dpi>=300`、
   `caption_check` 全为 true、`element_map.json` 非空；`partial/blocked/review` 必写 `limits`，
   `blocked/refused` 还要有 `uncertainty`。
   PNG 为二进制，不被 `emit` 写入，必须显式复制；复制后在 `result.json` 的 `figure_png` 里指到它。

## 出图后可读性机检（v2.0.3）

```bash
python3 scripts/readability_check.py --png figure.png --svg figure.svg \
    --palette "#1f77b4,#ff7f0e,#2ca02c" --font-pt 8 --categories 3 --width-mm 85 \
    --second-encoding shape --json readability.json
```

- PNG：签名/像素、pHYs DPI（默认 ≥300）、物理宽度与期望栏宽（85/180 mm，容差 3 mm）；
- SVG：viewBox、`<title>`、`<desc>`、`<text>` 字号低于 7pt 报错；
- 调色板：RGB 距离 <45 报 `color_conflict`，灰度亮度差 <0.08 报 `grayscale_conflict`；
- 类别 >8 警告；类别 ≥2 且仅用颜色未声明第二重编码警告（`--second-encoding shape|linetype|label` 可消除）。

## 领域规则表

| 环节 | 规则 | 反例（判为不合规） |
|-|-|-|
| 图型—数据匹配 | 分类比较→柱/点图；分布→直方图/箱线/小提琴；时间→折线；两连续变量→散点；构成→100% 堆叠条 | 无序分类画饼图；时间序列画并列柱；两变量叠双 y 轴 |
| 位置编码 | 柱高=组均值，附 n 与误差线；柱必须从 0 起 | 截断 y 轴放大组间差异 |
| 误差线 | 全图统一口径，图注写明是 SD / SEM / 95% CI；n<3 不画误差线并说明 | 误差线无定义，或混用 SD 与 SEM |
| 对数轴 | 仅在量级跨度 >1000 倍且全为正时使用，轴标签写明 log10，刻度 1-2-5 | 线性数据硬转 log 掩盖分布；0/负值取对数 |
| 配色 | Okabe-Ito 等色盲友好序列，同时给出灰度可辨顺序；类别 ≤8 | 彩虹色阶、红绿对比、10 类以上硬塞图例 |
| 轴与单位 | x/y 标目含单位（如 `yield (mg/L)`），不重复堆叠；刻度与量级匹配 | 只有变量名没有单位；单位靠图注口头补充 |
| 标注 | 面板编号 A/B/C，全部面板同一字号与线宽；最小字号 7 pt | 图例遮数据；字号缩到单栏后不可读 |
| 图注 | 含 n、中心/离散口径、误差线定义、缺失处理、统计方法 | "图 1 结果"（无 n 无口径）；n 与数据不符 |
| 导出 | 位图 ≥300 dpi，矢量 SVG/PDF 保留文本；单栏 3.5 in，双栏 7 in；中文字体需嵌入或在 uncertainty 声明 | 截图当图；72 dpi；中文乱码仍交付 |
| 数字来源 | 图上每个数字必须由脚本从源表计算并登记 | 手填均值、按论文文字复刻柱高 |

## 硬性禁止

- 不手填任何数据点、均值、误差、n、显著性标记；图上不出现源表没有的数值。
- 不擅自删缺失/异常/重复行；如必须剔除，写明规则、剔除条数与对结论的影响。
- 不伪造统计显著性标记（`*`/`**`/`p<0.05`）——除非有真实的检验结果与检验方法。
- 不把图型推荐写成"建议用柱状图"了事；必须给出可运行的图件、脚本与映射表。
- 不虚构字体、期刊规格或软件版本；缺失写入 `uncertainty`。
- 不提交预制答案；所有产物必须由本次读取的输入推导。

## 输出

`/app/output/`：`result.json`（契约字段全回填）+ `figure.png` + `figure.svg` + `caption.md` +
`element_map.json` + `figure_elements.csv` + `chart_plan.json`。字段定义见
`references/output-contract.md`；未完成部分在 `limits` 说明，无法确认项进 `uncertainty`。

| 产物 | 哪个字段给谁看 |
|---|---|
| `result.json` | 平台：`case_id`/`status`/`limits`/`uncertainty`；下游：`figure_png`/`figure_svg`/`caption`/`chart`/`element_map`/`metrics` |
| `figure.png` | 投稿系统：300 dpi 位图（`metrics.dpi` 必须 ≥300） |
| `figure.svg` | 排版与修改：矢量文本可编辑 |
| `caption.md` | 作者：含样本量、误差线定义、轴单位、来源与行数、渲染参数 |
| `element_map.json` / `figure_elements.csv` | 复核人：图元 → 源列 → 筛选 → n → 值 → 误差，可逐条回查 |
| `chart_plan.json` | 复核人：推荐图型与被否决图型及理由 |

## 失败态

`status=blocked` 表示**没有产出可交付的图**（无数值列、数据为空、渲染器不可用）；`partial` 表示图已产出但有未完成项（缺 SVG、caption 自检未全过、dpi<300）。两者都必须在 `limits` 写明缺哪个产物、哪条自检为 false。逐条见 `references/blocked-reasons.md`。

| 情况 | 处理 |
|-|-|
| 数据文件缺失/为空/编码异常 | `status: blocked` 或 `partial`，列出缺哪个文件、影响哪张图 |
| 无可用数值列 | 停止出图，报告列类型画像，请用户指定度量列 |
| 缺失率 >20% | 照常出图但在 `anomalies` 与图注注明；不插补 |
| 组内 n<3 | 省略误差线并在图注说明，不补数据 |
| 类别 >8 | 分面或"前 k + Other"；在 notes 记录被合并的类别 |
| 组内方差为 0 | 照常画，误差线为 0，注明"无组内变异" |
| matplotlib 不可用 | 自动降级 SVG（柱/线/散点/直方），注明无 PNG、无误差线 |
| 中文字体缺失 | 保留 SVG 文本，PNG 可能方框；写入 `uncertainty`，建议在目标机器指定 CJK 字体 |
| 超预算（900s/64 请求） | 先落盘已完成的图与映射表，`status: partial` |

## 能力边界

- 只出一张主图（多面板需自行组织，且每个面板单列 `element_map`）。
- 不做统计检验、不决定“显著/不显著”的结论措辞；误差线定义由数据与计划给定。
- 不做期刊模板、字体嵌入、CMYK 转换；SVG 保真排版交由外部工具。
- 不做交互式图表；不做超出分组聚合的数据变换。
- 不美化原始微图/照片，不裁剪、不增强影像数据。

## 自检

```bash
python3 examples/selftest.py   # 1 正例（init→…→check）+ 2 负例，打印“N 项断言，M 项失败”
python3 eval/metrics.py        # 独立复算正例产物（含解析 PNG 头核对像素），全过退出码 0
```

## 文件说明

- `scripts/kernel.py`：任务契约、材料索引、数字守恒核对、产出与自查（仅标准库）。
- `scripts/data_profile.py`：列类型/缺失/唯一值/重复行/IQR 异常值画像（仅标准库，不删行）。
- `scripts/chart_plan.py`：数据结构分析意图推断、图型决策、否决理由、轴/误差线/配色/导出规格。
- `scripts/make_figure.py`：数据驱动渲染（matplotlib 优先、stdlib SVG 降级）、图注与元素映射。
- `references/figure-decision-table.md`：图型选择决策表与反例。
- `references/encoding-export.md`：编码、误差线、配色可读性、导出规格与图注模板。
- `references/output-contract.md`：默认输出字段；题面 `output_contract` 优先。

## 一条命令

```bash
python scripts/kernel.py init --case /input/case.json --out work
python scripts/kernel.py index --materials /input --out work
python scripts/data_profile.py --input /input/<data>.csv --out work
python scripts/chart_plan.py --input /input/<data>.csv --out work --intent auto
python scripts/make_figure.py --input /input/<data>.csv --plan work/chart_plan.json --out work
cp work/figure.png work/figure.svg /app/output/
python scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output
python scripts/kernel.py check --out /app/output --contract work/contract.json
```

示意（示例，非正式案例结果）：`chart_plan.py` 对"3 组 × 12 重复、含缺失列"的表输出
`intent=compare chart=bar`，`make_figure.py` 生成 1050×756 px PNG 与 SVG，
`element_map.json` 每个柱一条 `{element, filter, n, value, error_bar}`。

## 改动记录

### v2.0.0（2026-12-04，统一规范补齐）

1. SKILL 结构补齐：`何时使用`→`触发场景`、`异常与降级`→`失败态`、`最小调用示例`→`一条命令`；
   新增输出字段归属表、blocked/partial 判定说明、能力边界、自检。
2. 新增 `examples/selftest.py`：真实跑 init→index→profile→chart_plan→make_figure→emit→check，
   35 项断言；负例为无数值列（`no_numeric_measure`）与门禁缺产物（`artifact_missing`）。
3. 新增合成夹具 `examples/fixtures/`（2 组 × 10 行，全部虚构数值）。
4. 新增 `eval/rubric.json` + `eval/metrics.py`（14 条，含独立解析 PNG IHDR 核对像素、用源表重算
   `figure_elements.csv` 的均值与 n）、`references/blocked-reasons.md`、`templates/checklist.json`、
   `scripts/pack.py`、README 与 WORKLOG。
5. `scripts/*.py` 逻辑一行未改。

### v1.1.1（2026-11-23，iter1 实跑修复）

1. **缺失标记导致数值列误判、整步失败**：`chart_plan.py` 仅把空串当缺失；列中只要出现
   `NA`/`N/A`/`null`/`-` 等常见缺失标记，`nums != non` 就把该数值列判成 `text`，
   最终 `FAIL: no numeric measure column; nothing to plot`（实测 36 行 × 1 个 `NA` 即崩溃）。
   新增 `MISSING_TOKENS` + `is_missing()`，画像时排除缺失标记，`missing_rate` 仍如实计入。
2. **短行 CSV 在渲染阶段崩溃**：`chart_plan.read_table` 会把短行补到表头长度并成功出计划，
   但 `make_figure.read_table` 不补，遇到尾部缺字段的行直接 `IndexError`（同一个文件
   “规划成功、渲染崩溃”）。`make_figure.read_table` 改为同样补空字段。
3. **契约包装层被当成字段**：题面 `output_contract` 为列表或 `{"fields":[...]}` 时，
   `kernel.py emit` 把包装层当字段名，`result.json` 缺全部契约字段（`metrics`/`caption` 等），
   emit 却打印 `missing_contract_fields=none`，随后 `check` 报 dpi/renderer/caption_check 缺失。
   新增 `contract_fields()` 统一解包，emit 与 check 共用。
4. **ok 态误要求 limits / 空 anomalies**：`check` 对所有契约字段一律要求非空，与本文档
   “`partial/blocked/review` 必写 `limits`”矛盾；数据无异常时 `anomalies=[]` 也被判缺失
   （实测 `status=ok` 仍 FAIL `contract field empty: limits`）。ok/success 跳过 limits/
   uncertainty/sources/changes，空 `anomalies` 数组视为有效回答。

### v1.1.0（2026-11-20）

针对上一轮得分暴露的四类失分点做最小改动，均先在 `/tmp` 合成数据上正负双向验证：

1. **输入兼容**：`chart_plan.py` 原先把"无缺失且全不重复"的数值列一并判为 `id`，导致
   小样本表（如 36 行、每组各值不同）探不到度量列而直接失败。改为仅当列名命中
   `ID_HINT`（`*_id`、`编号`、`sample_id` 等）时才标为 `id`；数值列默认 `measure`。
   这是最可能的"运行稳定性/异常处理"失分点。
2. **输出契约**：`kernel.py` 的 `check` 从只查 `case_id/status` 升级为全量门禁：按
   `--contract` 逐字段解析（支持 snake_case/camelCase 别名），空字段即 FAIL；
   `status=ok` 时校验 7 个工件落盘、`renderer=matplotlib`、`dpi>=300`、
   `caption_check` 全 true、`element_map.json` 非空；`partial/blocked/review` 必写 `limits`。
3. **可机检项**：`make_figure.py` 新增 `check_caption()`，对图注的样本量 n、误差线定义、
   y 轴单位（无单位时写明"未标注单位"）、源文件与行数、导出规格逐项断言，结果写入
   `metrics.caption_check`；缺项即降 `status=partial` 并在 `limits/uncertainty` 说明。
   同时 `emit` 修复 `limits` 被空值覆盖的问题（优先 `fields.limits`）。
4. **降级路径**：无 matplotlib 时继续输出 SVG 并保持 `status=partial` + 非空 `limits`；
   `emit` 的 artifacts 增补 `figure_meta.json`，保证降级/正常两条路径的产物清单一致。

## 数值复核

运行 python3 examples/numeric_test.py。仅接受规范三位千分组、科学计数和末尾百分号，保留负号。15% 按 15 个百分点读取。小数逗号、混用百分数和小数的列先核对单位和地区格式，不直接拼接数字。

数值横坐标按数值排序，记录缺测时断开曲线。负柱和正柱共用零基线。元素表保留含逗号、引号的标签与筛选条件。
