# 输出契约（analysis / 可视化）

`case.json` 若提供 `output_contract`，**以题面为准**；本文件只做补全与映射说明。
`result.json` 必须包含 `case_id` 与 `status`，其余按下列字段回填。

| 字段 | 类型 | 必填 | 来源 | 说明 |
|-|-|-|-|-|
| case_id | string | 是 | contract.json | 原样回填，不改写 |
| status | enum | 是 | draft | ok / partial / blocked / refused |
| figure_png | string | 否 | make_figure | 位图相对路径（`figure.png`，300 dpi） |
| figure_svg | string | 是 | make_figure | 矢量源文件（`figure.svg`） |
| caption | string | 是 | make_figure | 图注全文，含 n、口径、误差线定义 |
| chart | string | 否 | make_figure | bar / line / scatter / histogram |
| element_map | array | 是 | make_figure | `[{element, source_column, filter, n, value, unit, error_bar}]` |
| result_table | string | 否 | make_figure | 元素—数值表 `figure_elements.csv` |
| metrics | object | 是 | chart_plan + make_figure | 图型、意图、n、误差线口径、dpi、导出规格、被否决图型 |
| code_path | string | 是 | 本 Skill | 可复跑脚本（`make_figure.py`），命令行见 SKILL.md |
| data_snapshot | object | 否 | make_figure | `{file, sha1, rows}` |
| anomalies | array | 是 | chart_plan | 缺失/重复/异常/类别过多等及处置 |
| uncertainty | array | 是 | 各步骤 | 字体缺失、口径不明、无法核实项 |
| limits | string | 否 | draft | partial 时说明缺哪张图/哪项规格 |

## 题面字段与本地字段的映射

- 题面要 `image`/`figure`/`chart_path` → 填 `figure_svg`（或 `figure_png`，按题面格式）。
- 题面要 `script`/`code` → 填 `code_path`。
- 题面要 `legend`/`caption_text` → 填 `caption`。
- 题面要 `data_mapping`/`elements` → 填 `element_map`。
- 题面出现的其它字段名，在 `work/draft.json` 的 `fields` 里用**题面原名**补一条即可，
  `kernel.py emit` 会按键名原样搬运。

## 产物落盘

| 路径 | 内容 | 是否由 emit 写出 |
|-|-|-|
| `/app/output/result.json` | 上表字段 | 是 |
| `/app/output/figure.svg` | 矢量图 | 否（需 `cp`） |
| `/app/output/figure.png` | 300 dpi 位图 | 否（需 `cp`） |
| `/app/output/caption.md` | 图注 | 是（artifacts） |
| `/app/output/element_map.json` | 元素映射 | 是（artifacts） |
| `/app/output/figure_elements.csv` | 元素—数值表 | 是（artifacts） |
| `/app/output/chart_plan.json` | 图型决策与规格 | 是（artifacts） |

自查：`python scripts/kernel.py check --out /app/output` 打印 PASS；`result.json` 中
`missing_contract_fields=none`（emit 输出行）。图片未复制是最常见的 partial 原因。

## 产物与生成条件

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `result.json` | 必需 | 上表契约字段 + `case_id` | `kernel.py emit` 读 `work/draft.json` + `work/contract.json` 后写出 |
| `figure.png` | 必需（`status=ok`） | — （位图本体） | `make_figure.py` 渲染；`metrics.dpi` ≥300、单边 ≤2750px |
| `figure.svg` | 必需（`status=ok`） | — （矢量本体，文本可编辑） | 同 `make_figure.py` |
| `caption.md` | 必需（`status=ok`） | 样本量、误差线定义、轴单位、来源与行数、渲染参数 | `make_figure.py` 生成后由 Agent 按模板改写 |
| `element_map.json` | 必需（`status=ok`） | 每条 `element/source_column/filter/n/value/unit/error_bar` | 同 `make_figure.py`；`emit` 时作为契约字段写入 |
| `figure_elements.csv` | 必需（`status=ok`） | 与 `element_map` 同构的表格形式 | `emit` 由 `draft.artifacts` 落盘 |
| `chart_plan.json` | 必需（`status=ok`） | `intent`/`recommendation`/`candidates`/`rejected`/`alternatives` | `chart_plan.py` |
| `figure_meta.json` | 必需（`status=ok`） | 尺寸、dpi、渲染器、哈希 | `make_figure.py` |
| `profile.json` / `evidence.json` | 可选（工作区） | 列画像、材料索引 | `data_profile.py` / `kernel.py index` |

字段归属：`status`/`limits`/`uncertainty` 给平台；`figure.png`/`figure.svg` 给投稿与排版；`caption.md` 给作者；`element_map.json`/`figure_elements.csv`/`chart_plan.json` 给复核人回查。

## 以下字段未经官方样例确认

1. `case.json` 的真实键名（`case_id`/`id`/`caseId`/`task_id` 仅按别名兼容）。
2. `output_contract` 的嵌套写法（裸列表、`fields`、`required` 已兼容）。
3. 平台要求的固定文件名（本包默认 `result.json` + 七件套）。
4. `status` 的官方枚举（本包用 `ok`/`partial`/`blocked`/`refused`）。
5. `metrics.caption_check` 的键名是否被平台直接采信。
6. `metrics.exports[].width_px` 是名义宽度（in × dpi），与 PNG 实测可差 3px（tight bbox）；平台是否要求精确相等未确认。
7. 题面对图的像素尺寸上限（本包按单边 ≤2750px 自检）未与官方对齐。
