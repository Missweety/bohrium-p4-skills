---
name: latex-compile-repair
description: 从科研材料（事实底稿、数据表、图表、参考文献、已有 .tex 工程/模板）产出可编译的 LaTeX 源码：解析工程结构与宏包依赖，静态检查 \cite/\ref/标签/环境/括号，按实际引擎编译并从 .log 定位「文件:行号:根因」，多轮定点修复后交付源码、编译记录与错误摘要；编译不通时如实交付 .tex + 日志并标注未解决项。不适用于无材料的凭空写作、纯 PDF 阅读或纯排版美化。
version: 2.0.4
license: MIT
---

# LaTeX 写作与编译（writing 赛道）

把「写一篇 LaTeX 稿件」变成 **材料索引 → 工程盘点 → 静态检查 → 真实编译 → 报错分类 → 定点修复 → 可复现构建记录** 的闭环。
核心主张：**没有真实跑通编译，就不写"已编译成功"**；每一个编译结论都要能指到引擎、命令、轮次和日志行。

## 何时使用

触发（满足任一）：

- 案例提供事实材料、数据表、图、参考文献，要求产出 `.tex` 章节或整篇稿件；
- 要求把已有稿件迁入期刊/会议/学位论文模板并保持版式合规；
- 提供一个编译不过的工程，要求定位并修复错误；
- 要求为一次构建写清模板版本、宏包、引擎、命令与轮次，使他人可复现。

不触发：只阅读 PDF/摘要并作答（reading 赛道）；输出 Markdown/Word 即可、无 LaTeX 要求；
要求凭空生成实验数据或文献条目；环境里没有任何 TeX 引擎且用户只要成品 PDF（此时降级为
静态检查 + 源码交付，并明确说明未编译）。

## 输入

执行时读取 `/input/case.json`（回退 `./case.json`、`/app/input/case.json`）与同目录 `task.md`。
材料按题面提供：事实底稿（txt/md/docx/pdf）、数据表（csv/xlsx）、图片、`.bib`、模板
（`.cls`/`.sty`）、既有 `.tex` 工程。**先读真实文件再动手**，字段名不固定，用
`python scripts/kernel.py init` 做宽松识别，不要凭标签猜内容或凭记忆补模板必填项。

## 执行流程

1. **契约**：`python scripts/kernel.py init --case /input/case.json --out work`
   → `work/contract.json`（case_id、output_contract、任务原文）。契约字段一个都不能少。
2. **材料索引**：`python scripts/kernel.py index --materials <材料路径...> --out work`
   → `work/evidence.json` + `work/corpus.txt`。`readable: false` 的文件（扫描 PDF、加密文档）
   如实记录，**不得用领域常识补内容**。
3. **工程盘点**：定位主文件（含 `\documentclass`）、类文件/宏包、`.bib`、图片目录、
   模板必填字段（标题/作者/摘要/关键词/声明）。把待编辑源码放到 `work/src/`，不改原件。
4. **静态检查**：`python scripts/tex_lint.py --project work/src --out work/lint.json --prose work/prose.txt`
   → 检查 `\cite` 键是否都在 `.bib`/`\bibitem`、`\ref` 是否有对应 `\label`、环境与花括号
   是否闭合、`\input` 与图片文件是否存在、中文是否缺 `ctex/xeCJK`、`\bibliography` 目标是否存在、
   图/表是否缺 `\label`。**模板适配**：工程内若有 `.cls`，`\title`/`\author` 缺失按 error 处理，
   `abstract`/`\keywords` 缺失按 warning 处理并在 `uncertainty` 说明。先清零 `errors` 再编译，
   否则会被级联报错误导。`work/prose.txt` 是去命令后的正文，供第 8 步 verify 使用。
5. **编译**：`python scripts/build_tex.py --tex work/src/main.tex --out work/build.json`
   （`--engine auto` 默认：检测到 ctex/xeCJK/fontspec 用 xelatex，否则 pdflatex；有 latexmk 则用
   `latexmk -pdf`/`-xelatex`，否则运行 2 遍引擎）。有引擎时同时产出 `work/env.json`：
   引擎版本、宏包清单、源码 sha1、完整命令与 `repro` 字符串，供他人复现。
6. **读报错**：打开 `work/build.json` 的 `errors[]`，**只处理第一条 error**：
   记录 `type / file / line / message / 根因 / 修法`，改一处，重跑第 5 步。
   最多 3 轮；第 3 轮仍失败进入降级（见异常表），保留最后一版最接近可编译的源码。
7. **内容落笔**：按 `task.md` 的体裁、受众、语言写正文；数字/单位/样本量/图表编号/引用
   只能来自材料索引。章节结构用 `\section/\subsection`，表用 `booktabs`/`tabularx`，
   图用 `figure` + `\caption` + `\label`，引用用 `\cite`。（规则见下一节）
8. **守恒自查**：`python scripts/kernel.py verify --text work/prose.txt --evidence-dir work --out work`
   → `unsupported_numbers`、`citations_not_in_sources` 清零或逐条写入 `uncertainty`。
   再做一次 `tex_lint.py`，确认 `errors` 仍为 0。
9. **产出**：写 `work/draft.json`（字段见 `references/output-contract.md`），
   `python scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output`；
   把最终源码与配套文件复制到 `/app/output/`（`main.tex`、`refs.bib`、`figures/`、`build/`），
   并在 `result.json` 顶层回填契约要求但 emit 未覆盖的字段（如 `compile_record`）。
10. **收尾**：`python scripts/kernel.py check --out /app/output --contract work/contract.json` 必须 PASS；
    该门禁会核对契约字段非空、`source_map/changes` 结构、`artifact_path` 实际存在、
    `status=ok ⇔ compiled=true 且有 PDF`、`partial/blocked` 必须写 `limits`。

## 领域规则表

| 主题 | 规则 |
|-|-|
| 编译得通 | 以**实际运行结果**为准：`build.json` 里 `pdf` 非空且 `verdict != fail` 才可写"编译通过"；报告引擎、命令、轮次、耗时 |
| 报错定位 | 用 `-file-line-error` 的 `file:line:` 与日志 `l.<num>` 定位到具体行；**不修最后一条报错**，只修第一条根因后重跑 |
| 模板适配 | 保留模板给的 `\documentclass` 与必填字段（标题/作者/单位/摘要/关键词/声明）；缺项写 `missing: true`，不私自换 class |
| 中文 | UTF-8 源文件 + `ctex`/`xeCJK` + xelatex；不要让 pdflatex 直接吃中文；不靠 `\usepackage[utf8]{inputenc}` 掩盖问题 |
| 引用 | `\cite` 的 key 必须存在于 `.bib` 或 `\bibitem`；缺条目只能标 `missing_citation` 并进 uncertainty，**不臆造 DOI/卷期页码** |
| 交叉引用 | 每个 `\ref` 有唯一 `\label`；编号靠编译解析，不手写 "图 3" 硬编码；标签命名 `fig:|tab:|eq:|sec:` |
| 公式 | 不改语义，只改排版（`align`/`equation`，单位用 `siunitx` 正体）；多行公式用 `&` 对齐并编号 |
| 表格 | 宽表用 `tabularx`/`longtable` + `booktabs` 三线表；**不靠 `\resizebox`/`\small` 掩盖溢出**，溢出要在 `changes` 说明 |
| 浮动体 | 图/表放在首次提及之后，`\caption` 在 `\label` 之前；不强行 `[H]` 造成大片空白 |
| 轮次与复现 | 引用/目录需 2 遍以上（latexmk 自动处理）；记录引擎版本、宏包、命令与轮次，写进 `compile_record` |
| 资料一致 | 稿件数字必须能在 `corpus.txt` 中查到；材料冲突时两值都保留并标 `conflict` |

## 硬性禁止

- 不伪造「已编译成功」、不伪造 PDF、不伪造引擎/宏包版本或耗时。
- 没有引擎或引擎报错未解决时，`status` 不得写 `ok`，`compile_record.compiled` 必须为 `false`。
- 不通过删除 `\cite`/`\ref`/整段内容来"消除"报错；确需删改必须写进 `changes` 并在正文或
  `uncertainty` 说明影响。
- 不新增材料外的数字、图表、文献条目或实验结论；不把"未找到"写成"没有"。
- 不提交预制答案；不读取 `.secrets/`；产物必须由本次实际读取的输入推导。

## 输出

`/app/output/` 下：

- `main.tex`（+ `refs.bib`、`figures/`、必要时 `sections/*.tex`）：可继续编辑的源码，`artifact_path`
- `BUILD_REPORT.md`：引擎、命令、轮次、通过/未通过、错误分类与修复记录（人可读）
- `build/`：`main.log`、`main.pdf`（若有）、`work/build.json` 摘要与 `work/env.json`
  （引擎版本/宏包/sha1/`repro` 命令）
- `result.json`：`case_id` + 契约全部字段 + `compile_record` + `changes` + `uncertainty` + `limits`

`compile_record` 至少含：`engine`、`engine_version`（实在拿不到就写 `unknown`，不编）、
`command`、`passes`、`compiled`（bool）、`pdf`（路径或 `null`）、`errors_unresolved`（int）。

## 异常与降级

| 情况 | 处理 |
|-|-|
| 无 TeX 引擎（`which` 全空） | `status: partial`，`compile_record.compiled=false`，交付 `.tex` + `lint.json` + 可复现编译命令，**明确写"未在本环境编译"** |
| 缺 `.cls`/`.sty` | 先 `kpsewhich` 确认；缺失则列出包名、`tlmgr install`/发行版安装方式，标 `blocked` 或 `partial`，不改用替代 class 冒充 |
| 缺字体（fontspec 报错） | 记录缺失字体名，降级到默认字体并标注版式差异；不声称模板合规 |
| 报错级联 | 只修第一条根因后重跑；不从最后一条错误下手，不批量删代码 |
| 语法错误无法自动修 | 交付带 `% TODO(file:line)` 批注的源码 + 精确错误清单，`status: partial` |
| 图片/`.bib` 缺失 | 该图/该引用标 `missing`，正文用中性表述，不伪造文件 |
| 材料与任务冲突或缺口 | 保留两值标 `conflict`，进 `uncertainty`，正文不做单方裁决 |
| 超预算（900s / 64 请求） | 先落盘当前可编译版本与 `BUILD_REPORT.md`，再增量修复；未完成项写 `limits` |
| python 不可用 | 手工执行等价检查并记录命令，在 `limits` 说明降级 |

## 文件说明

- `scripts/kernel.py`：init / index / verify / emit / check，仅标准库，无网络。
- `scripts/tex_lint.py`：静态检查（cite/ref/label/环境/括号/input/图片/CJK），不需 TeX。
- `scripts/build_tex.py`：真实编译并解析 `.log`，输出引擎、轮次、错误分类；不臆造成功。
- `references/latex-troubleshooting.md`：报错分类 → 根因 → 修法的对照表与反例。
- `references/output-contract.md`：默认输出字段；题面 `output_contract` 优先。

## 最小调用示例（示例，非正式案例结果）

```bash
python scripts/kernel.py init --case /input/case.json --out work
python scripts/kernel.py index --materials /input/materials --out work
python scripts/tex_lint.py --project work/src --out work/lint.json --prose work/prose.txt
python scripts/build_tex.py --tex work/src/main.tex --out work/build.json
python scripts/kernel.py verify --text work/prose.txt --evidence-dir work --out work
python scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output
python scripts/kernel.py check --out /app/output
```

示意输出（示例）：`lint.json` → `{"verdict":"review","errors":[],"warnings":[{"type":"cjk_without_ctex"...}]}`；
`build.json` → `{"engine":"xelatex","compiled":true,"passes":2,"errors":[]}`；
`result.json` → `{"case_id":"demo","status":"ok","artifact_path":"main.tex","compile_record":{"engine":"xelatex","passes":2,"compiled":true}}`。

## 失败态（blocked / partial 怎么判、必须写什么）

退出码：`init`/`index` 拒绝时退 1；`tex_lint` 有 error 退 1；`build_tex` 未编译成功退 1；
`emit` 有契约字段产不出退 1；`check` 有任何问题退 1。原因码见 `references/blocked-reasons.md`。

| status | 判定条件 | 必须写明 | 不得做 |
| --- | --- | --- | --- |
| `blocked` | case.json 缺失/非法，或材料一个都没索引到 | `contract.json` 的 `status=blocked` + `missing`；`evidence.json` 的文件清单为空 | 不猜任务、不生成无来源正文 |
| `partial` | 无 TeX 引擎 / 编译失败 / lint 有 error / 契约字段产不出 | `limits` 写清缺哪个引擎或哪一步失败；`compile_record.compiled=false` 且带 `errors`；`lint.verdict=fail` 且带 `errors` | 不把没编译的写成功 |
| `ok` | `compile_record.compiled=true`（PDF 落盘、`%PDF-` 头、`passes>=1`、`errors_unresolved==0`）、lint 无 error、`check` PASS | `compile_record.pdf` 指向真实文件；`self_check` 记录 lint/verify 计数 | 无 PDF 时不写 ok |
| `refused` | 明确拒写（如材料要求伪造数据） | `limits`/`uncertainty` 写拒写理由 | 不静默留空 |

`uncertainty`/`changes` 允许空数组（合法结论）；`source_map` 为空视为没有来源绑定，`check` 判失败。

## 自检

```bash
python3 examples/selftest.py                                       # 1 正例 + 2 负例，真实执行全链
python3 eval/metrics.py --out /app/output --work work               # 按 rubric 独立复算
python3 scripts/kernel.py check --out /app/output --contract work/contract.json   # 必须 PASS
```

- `examples/selftest.py`：合成 LaTeX 项目（article + 一张表 + 一条 bib），正例核对契约、产物、
  编译记录与 lint 结论；负例覆盖"坏源码被 tex_lint 判 fail""手写 ok 但无 PDF 被 check 拒绝"；
  打印 `N 项断言，M 项失败`。
- `eval/metrics.py`：不 import 入口，自己数 `.tex` 的括号与环境配对、核对 PDF 文件头与体量、
  检查 status/lint/compile_record 三者一致；全过退 0。

## 改动记录

- **v1.1.0**（复核 60 分反馈后的迭代）
  - 失分点「结果可核验性 / 交付可用」：`kernel.py check` 原只查 `case_id`/`status`，无法拦住
    契约字段缺失、`artifact_path` 不落盘、`status=ok` 但无 PDF 的情况。现升级为全量门禁：
    契约字段非空 → `source_map/changes` 结构与定位键 → 产物实际存在 → `ok ⇔ compiled` →
    `partial/blocked` 必须有 `limits`。
  - 失分点「模板必填项逐项覆盖」：`tex_lint.py` 新增 `\title`/`\author`（有 `.cls` 时按 error）、
    `abstract`/`\keywords`、图/表 `\caption` 缺 `\label`、`\bibliography` 文件缺失检查。
  - 失分点「复现得了」：`build_tex.py` 新增 `env.json`（引擎版本、宏包清单、源码 sha1、
    `command`、`repro` 字符串），编译记录可直接交给他人复跑。

- **v1.2.0**（本地合成夹具复核后的迭代）
  - 失分点「守恒自查 / 引用误报」：`kernel.py verify` 把 `\cite{chen,li}` 当成整串去材料里查，
    当材料只分别出现 `chen`、`li` 时必定报 `citations_not_in_sources`，逼使用户把正常多键引用
    写进 `uncertainty`。现按逗号拆键、`[3,5]` 按数字拆分后逐键核对；单键与作者年份引用行为不变。
  - 失分点「静态检查 / 误报」：`tex_lint.py` 只排除 `verbatim` 等环境，未排除行内 `\verb|{|`，
    把其中的花括号计成未闭合，产出 `unbalanced_braces` 假错误。现同时剥离行内 `\verb` 后再做
    括号配对与正文抽取。

## 本地复核 v2.0.2

只核对正文实际声明的文献库与内嵌条目。识别重复键、找不到的文献库和多标签引用。代码示例内的演示命令不计入正文。静态检查无法展开任意自定义宏，也不能替代实际编译。

运行 python3 examples/edge_cases.py 可复测合成案例。GITHUB_URL.txt 指向当前版本。

## v2.0.4 多文件稿件

请将入口文件和各章节一同放入工程目录。嵌套输入优先相对主文件解析，再检查当前章节目录。静态检查按实际路径去重，逐层核查深层引用，并区分行内代码里的百分号与正文注释。运行 python3 examples/nested_test.py 可复测。自定义宏、动态路径及同名文件的解析顺序仍需对照实际编译日志。模拟引擎的测试只检查构建状态处理。
