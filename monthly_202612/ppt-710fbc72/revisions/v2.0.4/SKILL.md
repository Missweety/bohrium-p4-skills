---
name: academic-deck-template-fitter
description: 解析学术 PPT 模板的版式槽位（标题/正文/图注/页脚/日期/页码）与母版主题（颜色、字体、画布比例），把页面内容映射到正确占位符，并输出槽位映射表与合规检查（字号下限、WCAG 对比度、留白覆盖率、每页字数上限、页脚一致性）。支持直接改起始演示稿、按图号插入图像/原生表格、补图注/页脚/页码，并把页级证据写进备注与 result.json。支持 .pptx（OOXML 解析）+ template.json；装有 python-pptx 时按模板母版生成可编辑 pptx，缺失时用标准库兜底生成文本版 pptx 并如实标注未继承母版。交付模板画像、槽位映射、证据映射、合规报告、幻灯片规格 JSON、Marp/Markdown 源与逐页讲稿。
version: 2.0.4
---

# 学术 PPT 模板与格式适配

## 触发场景

满足任一即触发：

- 用户给出 `.pptx` / `.potx` / `template.json`，要求"按这个模板做 / 套模板"；
- 要求检查字体、字号、对比度、留白、每页字数、页脚是否合规；
- 已有生成稿，需要落到指定版式并输出槽位映射；
- `case.json` 带 `template` / `template_path` / `theme` 等字段，或给了起始演示稿要接着改。

不触发：没有模板、只要求组织内容；要求自由视觉设计/动画；只做论文写作或科研绘图。

## 输入

读取 `case.json`（回退 `./case.json`、`/input/case.json`）与 `task.md`，**先打开真实文件**再判断任务。

| 语义 | 接受的别名 |
|-|-|
| 案例标识 | `case_id` / `caseId` / `id` / `task_id` / `case` |
| 模板文件 | `template` / `template_path` / `template_file` / `pptx` |
| 模板画像 | `template_profile` / `profile` / `theme` |
| 页列表 | `slides` / `pages` / `deck_outline` / `deck` |
| 受众/时长 | `audience` / `target_audience`；`duration_min` / `minutes` |
| 页数上限 | `max_slides` / `max_pages` / `slide_limit` |
| 字号要求 | `min_font_pt` / `font_floor` / `min_fonts` |
| 语言 | `language` / `lang` |

`output_contract` 三种形态都支持并能写出 `result.json`：对象（含 `required`）、
字符串数组、字段规格数组（`[{name,type,...}]`）。题面阈值优先于本包默认值。

缺字段时的行为：缺 `case.json` → `blocked`（退 1，写明尝试过的路径）；
缺 `output_contract` → 用内置默认契约并在 `limits` 注明；
模板未给或不可读 → 降级默认 16:9 槽位并标 `template.source=default`；
模板槽位没声明字号 → `warning` 并提示人工确认，不臆造。

## 输出

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `result.json` | 必需 | `case_id`、`status`、契约全部字段、`template`、`slot_map`、`evidence_map`、`compliance`、`render_log`、`self_check`、`uncertainty`、`limits` | 任何运行路径都写 |
| `template_profile.json` / `.md` | probe 后必需 | `slide_size{w_in,h_in}`、`theme.colors/fonts`、`layouts[].name`、`slots{title,body,caption,footer,date,number}`（placeholder/idx/font_pt/box） | 模板可解析；.pptx 走 OOXML，不需要 python-pptx |
| `slot_map.json` / `.md` | 必需 | 每页 `slide` / `kind` / `layout` / `slots` / `chars` | fit 之后 |
| `compliance.json` / `.md` | 必需 | `ok`、`errors`、`warnings`、`checks[{check,level,detail}]`、`max_chars` | fit 之后 |
| `deck_spec.json` | 必需 | 规范化后的页级规格（含 `layout`） | fit 之后 |
| `deck.md` / `speaker_notes.md` | 必需 | 逐页 Markdown 与讲稿 | fit 之后 |
| `deck.pptx` | 必需 | 可编辑演示稿，逐页套用模板版式，图表按 `visual.path` 插入、表格为原生表、证据写备注 | python-pptx 可用时 |
| `deck.pdf` / 预览 | 非必需 | 渲染件 | `soffice`/`lowriter` 可用时 |
| `draft.json` / `contract.json` / `evidence.json` / `corpus.txt` | 可选 | 中间产物，供复核与复算 | 各步骤产出 |

"哪个字段给谁看"：`result.json` 给评测方；`slot_map.json` 给设计师核对"这页用了哪个版式"；
`compliance.json` 给审稿人看哪条阈值没过；`speaker_notes.md` 给讲者；`deck.pptx` 给人继续改。

## 一条命令

```bash
python3 scripts/template_fit.py fit --spec work/deck_spec.json --out work \
    --template /input/materials/template.pptx --materials /input/materials \
  && python3 scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output \
  && python3 scripts/template_fit.py finalize --work work --out /app/output
```

前置两步（首次运行需要）：`python3 scripts/kernel.py init --case /input/case.json --out work`
与 `python3 scripts/kernel.py index --materials /input --out work`；
`template_fit.py fit` 内部会自动 `probe` 模板画像。
完整带复制与复核的版本见 `references/output-contract.md` 末尾。

## 失败态

`status` 取 `ok` / `partial` / `blocked` / `refused`；`fit` 遇硬错误时**退出码非 0**。

| 情形 | status | 必须写明 |
|-|-|-|
| 空规格（`slides=[]`） | `partial`，fit 退 1 | "规格没有任何页；空稿不能判合规" |
| 字号低于下限（title 28 / body 18 / caption 12 / footer 9 pt） | `partial`，fit 退 1 | 版式名 + 槽位 + 实际字号 + 下限 |
| 每页字数 > 380 或留白 > 90% | `partial`，fit 退 1 | 页号 + 实际值 + 上限 |
| 缺 `python-pptx` | `partial` | 缺依赖 + 已降级为文本版 pptx，"未继承母版" |
| 缺 `soffice` / PDF 未生成 | `partial` | "未渲染"；`exports` 只列真实文件 |
| 模板缺失/损坏 | `partial` | 期望路径 + 已降级默认槽位 |
| 起始稿版式与期望不一致 | `partial` | 页号 + 实际版式 + 期望版式 |
| 模板与内容都不可读 | `blocked` | 缺哪个文件、哪一步失败 |
| 要求伪造模板信息或数据 | `refused` | 拒绝的具体对象，不产出该内容 |

22 个拒绝码（含 `empty_spec`、`font_floor_violation`、`contrast_low`、`slot_missing`、
`image_missing`、`render_unverified` 等）与每条 detail 必须包含的内容见
`references/blocked-reasons.md`。降级顺序：换版式 → 拆页 → 精简文字 → 调模板；
**不允许**为通过检查而压字号、改单位、删证据。

## 能力边界

- 不伪造模板信息：解析不到颜色/字号就写"未声明"，不填看似合理的值。
- 不压字号过关：正文不得低于 18 pt；投影场景宁拆页。
- 不静默改单位、数值、图号来凑字数或对比度；不把内容塞进图注/页脚槽位。
- 不声称"已按模板生成 pptx"而没有真实文件；没有 python-pptx 时明确标注未继承母版。
- 不支持跨母版自动迁移：起始稿与目标模板是不同文件时，不宣称模板已应用，
  只能返回未生成并注明原因（详见 `references/output-contract.md`）。
- 只检查**实际使用**的版式；模板里没用到的版式不参与字号/留白判定。
- 图表归属依赖 PDF 文本层与图号整词匹配；扫描件、跨页表需人工确认。
- 预算有限（900 秒 / 64 次请求），一次成型，不反复重跑全文抽取。

## 合规规则（对齐评分维度）

| 检查 | 阈值 | 级别 | 处理 |
|-|-|-|-|
| 字号下限 | title 28 / body 18 / caption 12 / footer 9 pt | 硬错误 | 换大字号版式或拆页 |
| 对比度 | 正文/背景 ≥4.5；强调色/背景 ≥3.0 | 硬错误/警告 | 换深色字或浅底 |
| 留白 | 槽位覆盖 ≤75%；>90% 硬错误 | 警告/硬错误 | 减内容或换版式 |
| 边距 | 左 ≥0.3 in、上 ≥0.25 in | 警告 | 调整版式 |
| 每页字数 | ≤380 字（标题+主张+要点） | 硬错误 | 拆页/精简 |
| 槽位覆盖 | 非标题页须有 title+body；图表页建议 caption | 硬错误/警告 | 换版式 |
| 页脚 | 整册统一 ftr | 警告 | 统一母版 |
| `slot_map` 完整性 | 条数 = 页数 | 硬错误 | 修版式选择 |

## 文件说明

- `scripts/kernel.py`：init / index / verify / emit / check，仅标准库，无网络。
- `scripts/spec_io.py`：别名容错、规格规范化、Marp/讲稿渲染、按模板构建 pptx。
- `scripts/pptx_min.py`：python-pptx 缺失时的标准库 pptx 兜底（文本版，不继承母版）。
- `scripts/template_fit.py`：probe / fit / check / finalize / selfcheck；OOXML 解析与合规检查。
- `scripts/quote_check.py`：证据引文逐字核验。
- `scripts/pack.py`：打包 + sha256 + 资源上限核对。
- `references/output-contract.md`：产物与字段、未确认项；`references/quality-rubric.md`：评分维度 → 检查项；
  `references/example.md`：合成模板与适配示例（非正式答案）；`references/blocked-reasons.md`：22 个拒绝码。

## 自检

```bash
python3 examples/selftest.py     # 1 正例 + 2 负例，打印「N 项断言，M 项失败」
python3 eval/metrics.py          # 按 eval/rubric.json 独立复算 12 项，全过退出 0
python3 scripts/pack.py          # 打包 + sha256 + 文件数/单文件/总量核对
```

`selftest.py` 在 `examples/_out/` 下用 python-pptx 现场生成**合成** 16:9 模板与示例页
（非官方样例），真实跑完六步流水线，并断言 `status=ok`、`slide_count`、`slot_map`、
`evidence_map`、`compliance.ok`、导出件与 `self_check`；两个负例分别是空规格与 14pt 模板。
`templates/checklist.json` 是 14 项交付前清单，未勾选项不得写成"已完成"。

## 本地复测 v2.0.4

fit 和 check 按 --corpus 指定的语料核对逐页引文，默认使用输出目录的 corpus.txt。存在引文而无语料时不能通过。

同名文件请写明相对路径。未指定来源且命中多个文件时须复核。命中行号仅用于查找，不能证明页码无误或原文支持结论。先运行 python3 examples/selftest.py，再使用 python3 examples/evidence_test.py 重跑 14 组合成案例。GITHUB_URL.txt 指向本版本源码。
