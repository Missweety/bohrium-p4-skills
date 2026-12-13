---
name: slides-02-academic-deck-authoring
description: "Generate or edit an academic presentation. Use for 学术 PPT 生成与编辑 / deck authoring: keeps master and layout consistent, tracks per-slide content and revision history, and renders a preview for inspection."
version: 2.0.3
---

# 学术 PPT 生成与编辑

## 执行顺序

先读 /input/task.md、case.json 的全部约束和真实材料。列出任务是新建、套版还是局部编辑，要求保留哪些页面、图表、母版、时长和页数。用 python3 /skills/weekly-skill/scripts/run_case.py --input /input --output /app/output --work /app/work 生成第一稿。即使契约仅列出通用字段，也要实际交付可编辑演示稿。先保存可用版本，再做以下工作。

1. 逐页核读原文并完善主张、图表和解释。把原图同题注一起核对。禁止用相似示意图替代实际结果。检查数字、条件、限制和来源定位，修订时同步更新 slide_evidence.json、讲稿与 result.json。
2. 起始稿用 starting_deck、start_deck 或 existing_deck 指定。脚本仅按顺序填充同页数起始稿的标题和正文占位符，保留其余对象。遇到指定只改某几页、母版不同、页数不一致、无占位符等情况，在工作目录复制原稿，用 python-pptx 逐项处理指定对象，核对未指定页面，不得把自动初稿直接当终稿。
3. 打开渲染后的每页，逐页检查越界、文字遮挡、字号、图表清晰度、数字和讲稿。修改后用 soffice 重新导出 PDF 并用 pdftoppm 生成预览，再比对交付目录、页数、引用和任务约束。若尚有不符，将状态设为 partial 并逐条说明。不要用演示样例代替正式材料。

## 触发场景

- 输入目录里有论文（PDF/TeX/DOCX/Markdown）或提纲，要求生成 10 分钟级别的组会/答辩汇报稿。
- 要求「按组织方模板套版」或「在起始稿上继续改」，同时保留可编辑源文件与渲染预览。
- 要求把字段级结论（目标字段表）与页级主张一起交付，且每条结论要能回到原文定位。
- 要求多轮编辑后仍能追溯到"哪一页来自哪一段原文、哪一版改了什么"。

不适用：扫描件无文本层、材料缺失、需联网检索、或要求生成原文没有的数据与图表。
这类按「失败态」如实降级，不猜测。

## 输入

| 输入 | 是否必需 | 说明 |
|---|---|---|
| `/input/case.json` | 必需 | `case_id`、`output_contract`、可选的模板/起始稿路径、`max_slides`、`duration_min`、`materials` |
| `/input/task.md` | 可选 | 题面原文，仅用于理解要求，不参与字段抽取 |
| 论文正文 / 结果段落 | 必需 | 可抽取文本的 PDF/TeX/DOCX/Markdown；纯文本会标 `tier=plain-text` |
| 组织方模板（pptx） | 可选 | 给了就继承母版/版式/占位符；没给就如实标"使用默认母版" |
| 起始稿（pptx） | 可选 | 与模板同名共存时优先 `template.pptx`/母版命名，避免起始稿顶替模板 |
| `target-fields.json` | 可选 | `{"fields":[{"field_id","description","type"}]}`；也接受 `fields.json`/顶层数组 |
| 输出/工作目录 | 必需 | 由命令行 `--output` / `--work` 指定 |

缺 `case.json` 时**无法知道契约**，直接 `status=failed`；缺字段表时只按契约通用结构装配，
不编造字段名。字段本身缺值一律 `not_reported`，不填 0、不填空串。

## 输出

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `result.json` | 必需 | `case_id`、`status`、`output_contract` 全部必填字段、`sources`、`uncertainty`、`change_log`、`audit` | 任何运行路径都写，异常也写 |
| `deck.md` | deck 类契约必需 | 逐页 Markdown（标题/主张/要点/讲稿/证据） | 有可用的正文材料 |
| `slide_evidence.json` | deck 类契约必需 | `slide_no`、`title`、`claim`、`evidence[]`（`ref`/`quote`/`locator`） | 同上 |
| `deck.pptx` | deck 类契约必需 | 可编辑演示稿；`render_log.template` 写明是否继承模板 | 同上，优先 python-pptx |
| `deck.pdf` / `preview/*.png` | 非必需 | 渲染件 | 有 `soffice`/`lowriter` 时才生成，否则 `partial` 并写明 |
| `work/doc.json` | 可选 | 页/节/句/表/图注/数值 + 锚点 | 主材料抽取成功后 |
| `work/field_results.json` | 可选 | 每字段一行：`value/unit/statistic/condition/comparator/paragraph_id/quote/status` | 提供目标字段表时 |
| `work/review_sheet.json` | 可选 | 每字段一行 + ≤3 条候选引文 | 同上，供人工抽检 |
| `work/audit.json` | 必需 | 独立进程复核：契约齐备、锚点可定位、引文逐字命中、数值保真 | 每次运行 |

字段与状态的**给谁看**：`result.json` 给评测方与 Harness 读；`deck.md` 给人改；
`slide_evidence.json` 给审稿人抽查"这句话出自哪一段"；`uncertainty` 给下游判断可信度。

## 一条命令

```bash
python3 scripts/run_case.py --input /input --output /app/output --work /app/work
```

这一条命令即产出完整且已自检的结果：契约字段逐项到位、每页主张带锚点与逐字引文、
自动再跑 `lane_slides.py` 并把页级结果与导出件合并进 `result.json`。

## 失败态

`status` 只取 `success` / `partial` / `failed`；字段级另有
`reported` / `not_reported` / `source_conflict` / `extraction_failed`。

- `failed`：无 `case.json`、`case.json` 非法、无任何可读文档、主材料抽取抛错。
  必须在 `uncertainty.notes` 写明缺哪个文件/哪个路径，`sources` 留空，契约字段以占位出现。
- `partial`：产物可用但有开放项——某页缺证据、正文编号与图注清单不一致、
  导出降级（未继承模板 / 无 PDF）、字段 `not_reported` 或 `extraction_failed`。
  必须把每一项写进 `uncertainty.unresolved` 或 `uncertainty.notes`。
- `success`：契约字段齐全、`audit.pass=true`、`uncertainty.unresolved` 为空、导出成功。

完整拒绝码（`case_json_missing`、`no_readable_document`、`field_value_unverifiable`、
`export_dependency_missing` 等 14 条）与每条 detail 必须包含的内容见
`references/blocked-reasons.md`。铁律：**猜出来的值不算抽取；引文逐字命中不等于语义正确。**

## 能力边界

- 不做语义等价判定：脚本只保证"有据可查"（value 逐字出现在同一行 quote 里、锚点可定位）。
  是否答对由人工抽检，`review_sheet.json` 只给每字段一行 + ≤3 条候选。
- 不生成原文没有的数字、图表、结论；`visual.ref` 指向不存在的编号时进 `unresolved`。
- 不联网检索、不调用外部模型；抽取与复核只用 Python 3 标准库。
- 跨页表格只能定位到「页 + 表 + 行」，续表行归属需人工判断并记入 `uncertainty`。
- 渲染质量依赖本机 `soffice`/`lowriter` 与字体；缺依赖时降级为 `partial`，不假装已渲染。
- 不承诺一次生成就符合组织方视觉规范（字号层级、配色、页脚），需人工过一遍母版。

## 自检

```bash
python3 examples/selftest.py     # 1 正例 + 2 负例，打印「N 项断言，M 项失败」
python3 eval/metrics.py          # 按 eval/rubric.json 独立复算 12 项，全过退出 0
python3 scripts/pack.py          # 打包 + sha256 + 文件数/单文件/总量核对
```

自检在 `examples/_out/` 下现场生成**合成**论文（非官方样例），真实跑入口并断言
契约字段、页数、导出件、字段行与两个负例的拒绝态。`templates/checklist.json`
是 14 项交付前清单，未勾选项不得写成"已完成"。

## 本地复核 v2.0.2

短引文须在原文中出现。双栏文字回查仅允许明确落在当前单页的章节，无法定位的引文报错。数值核对保留正负号、小数点和完整数字。跨页章节仍需人工核对，测试不衡量版面质量。

运行 python3 examples/edge_cases.py 可复测合成案例。GITHUB_URL.txt 指向当前版本。
