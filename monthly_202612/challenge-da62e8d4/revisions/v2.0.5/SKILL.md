---
name: paper-reproduction-audit
version: 2.0.5
description: 从论文材料中重建复现计划（数据/环境/参数/代码/命令），并对原文报告的 t、z、百分比变化做确定性复算，逐条给出可复现/部分复现/不可复现/不可核验判定与原文证据。适用于论文复现、方法验证、结果可复现性审查类任务。
---

# 论文复现与方法验证（paper-reproduction-audit）

目标不是“讲一遍论文”，而是回答：**这篇论文的结论，用纸面信息能独立复现到哪一步？**
每条判定必须附原文段落与引文；没有给出的数据/代码/参数，明确标 missing，绝不补默认值。

## 何时使用

- 要求“复现论文结果”“验证方法是否可复现”“检查报告数值是否自洽”。
- 输入是论文正文/方法段/结果段，可能附代码片段或数据说明。
- 需要区分“我们真算过”与“作者声称过”。

不适用：需要训练模型或下载外部数据（本 Skill 不联网、不训练）；需要原始数据重跑完整流水线。

## 一键运行

脚本任意 cwd 可用，默认路径与平台一致：

```bash
python3 scripts/run_case.py
python3 scripts/run_case.py --input /input --work /app/work --output /app/output
```

可选 `--case <case.json>`。退出码恒为 0（参数错误除外）；材料缺失、case.json 损坏也会写出
降级 `result.json`，原因写入 `limits`。

产物：

| 路径 | 内容 |
| --- | --- |
| `/app/output/result.json` | 契约全字段结果 |
| `/app/output/reproduction_report.md` | 人读版复现报告（计划 + 逐条判定 + 边界） |
| `/app/work/reproduction.json` | 计划、claims、checks、conflicts 原始结构 |
| `/app/work/checks.csv` | 每项复算的输入/计算值/报告值/判定/容差 |
| `/app/work/audit.json` | 独立复核报告 |

## 判定词表（互斥）

| status | 含义 |
| --- | --- |
| `recomputed_consistent` | 用原文给出的 t/df、z、前后值复算，与报告值在报告精度内一致，且数据/环境/参数/命令/代码均有原文依据 |
| `recomputed_inconsistent` | 复算与报告值超出容差；写入 conflicts |
| `partially_reproduced` | 统计关系复算一致，但缺少关键依赖（数据/代码/参数等） |
| `not_reproducible` | 无可复算关系且依赖缺失，无法独立复现 |
| `not_checkable` | 陈述存在但缺 df/p/数值，无法核验 |

复算方法（仅标准库，可逐行复算）：

- 双侧 t 检验 p 值：`p = I_{df/(df+t²)}(df/2, 1/2)`（不完全 Beta，连分式实现）；
- 双侧正态：`p = erfc(|z|/√2)`；
- 百分比变化：`(to - from)/from × 100`，原文若写“下降/减少”，先核对方向，再比较变化幅度；
- 容差取“报告值的小数精度”，例如 `p = 0.02` 容差 0.005，`p < 0.001` 按不等式判定。

## 计划抽取（只认原文）

| 类别 | 识别内容 | 缺失时 |
| --- | --- | --- |
| data | dataset / GSE 编号 / participants / samples | 标 missing |
| environment | Python/R 版本、框架、CUDA、软件版本 | 标 missing |
| parameters | learning rate、batch size、epochs、seed、α | 标 missing |
| commands | `$ ...`、`python x.py`、`Rscript`、运行命令 | 标 missing |
| code | 仓库 URL / “code is available at…” | “available on request” 也标 missing（未提供） |

## 交付要求

1. `result.json` 含 output_contract 每个字段（`contract_check.missing` 为空）。
2. 每条 claim 带 `paragraph_id` + `quote`；quote 必须能在材料中检索到。
3. 每条检查带 `inputs`、`computed_*`、`reported_*`、`tolerance`、`verdict`，可离线复算。
4. `conflicts` 与 `summary` 计数必须与列表长度一致。
5. `limits` 说明缺哪些依赖、哪些结论只能算部分复现。
6. 不写绝对机器路径、token；不联网；不声称未真实运行的复现结果。

## 失败态（blocked / partial 怎么判、必须写什么）

退出码恒为 0，因此"被拒绝"只能看 `status` 与原因文本；原因码与措辞见
`references/blocked-reasons.md`。

| status | 判定条件 | 必须写明 | 不得做 |
| --- | --- | --- | --- |
| `blocked` | `--input` 里没有任何可读文本材料（`materials=0` 或全部不可读） | `answer` 含「未能读取任何论文材料」+ 可读文件数；`limits` 含「没有可读的论文材料」与 `materials`/`paragraphs` 计数；`claims` 为空 | 不编造数据/环境/复现结果，不生成任何 claim |
| `partial` | 有材料，但缺依赖（data/environment/parameters/commands/code 任一为 missing）、或有 `recomputed_inconsistent`、或有 `not_checkable` 陈述、或复核报错 | `limits` 逐项写缺哪类依赖、几条冲突、几条不可核验；`uncertainty` 逐条写非确定判定；相关 claim 标 `partially_reproduced`/`not_reproducible`/`not_checkable` | 不把"作者声称"写成"已复现"，不补齐缺的 df/p |
| `success` | 五类依赖都有原文依据、全部 claim 为 `recomputed_consistent`、独立复核 `pass=true` | `limits` 为空或写「无」；`audit.pass=true` | 不省略该项判定依据 |
| `failed` | 入口内部异常（非输入问题） | `limits`/`uncertainty` 含异常信息 | 不留下空 `result.json` |

`partial` 不是失败：能算的都算了，只是依赖不全；必须让读者一眼看出"缺哪一项导致只能部分复现"。

## 能力边界

- 只复算原文**已给全输入**的关系：t(df)→p、z→p、前后值→百分比变化；F、卡方、回归系数、CI 重叠等不复算。
- 不训练模型、不下载数据、不联网；`success` 表示"纸面关系自洽且依赖齐全"，不等于端到端复现成功。
- 不判断两篇论文的实验条件是否真的可比；不做领域结论的正确性判断（只做数值与引文一致性）。

## 异常处理

| 情况 | 行为 |
| --- | --- |
| 无可读材料 | `status=blocked`，不生成复现结论 |
| 无结果陈述 | `status=partial`，明确“未定位到可判定陈述” |
| t 有而 p 缺 | `not_checkable`，不替作者补 p |
| 报告 p 与复算冲突 | `recomputed_inconsistent`，列入 conflicts，不修改原文数字 |
| 数据/代码缺失 | `partially_reproduced` 或 `not_reproducible` |
| case.json 非法 | 回退默认契约，`partial`，`limits` 说明 |
| 内部异常 | `failed`，仍写出降级 result.json |

## 自检

```bash
python3 examples/selftest.py                                                  # 1 正例 + 2 负例，真实执行入口
python3 eval/metrics.py --out examples/_out/positive --case <合成输入目录>     # 按 rubric 独立复算
```

- `examples/selftest.py`：合成论文夹具（非真实文献），正例核对契约、claims、复算、计划、
  证据、审计与报告，负例核对"空材料被 blocked""纯叙述被判 not_reproducible"；
  打印 `N 项断言，M 项失败`，有失败返回非 0。
- `eval/metrics.py`：不 import 入口，用数值积分独立重算 t 尾概率、erfc 重算 z、按定义算百分比，
  并核对引文逐字性、summary 计数与 status 诚实度；全过退 0，否则退 1。

运行期的独立复核（与 metrics 互补）：

```bash
python3 scripts/audit_result.py --result /app/output/result.json --doc /app/work/doc.json \
  --plan /app/work/reproduction.json --case /input/case.json
```

审计会**从存储的输入重新计算** t→p、z→p、百分比变化，与存储结果比对，防止手写数值；
同时检查契约字段、claim 状态、quote 逐字性与 summary 计数。详见 references/。

## 本地候选版的复测范围

按原文顺序逐项复算，同一 p 值不会分给前后两项检验。等号按报告精度比较，严格与非严格不等号分别处理。对单侧检验、歧义 p 值、非法自由度和零基线单独标记不可核验，并继续核对其余结果。百分比先核对增减方向。原因写入报告与 checks.csv。

运行 python3 examples/boundary_test.py 可复测 20 个合成输入。此项检查不判断研究设计是否合理，不能可靠解析跨句对应、复杂表格和调整后的多重检验。

GITHUB_URL.txt 指向本版源码。

## v2.0.3 复核方法

区间反推仅适用于同一个估计量的双侧、对称正态 Wald 区间。多组混排、估计不在区间中心、单侧或 bootstrap 区间、百分号形式的 p 值均需复核。遇到因四舍五入看似不对称的区间，应索取未舍入值或标准误，不直接判定原文算错。

运行 python3 examples/scope_test.py 验证上述边界，再运行 python3 examples/selftest.py 检查完整流程。

## v2.0.5 复算前的对应检查

核对 p 值是否经过多重检验校正。若报告为校正值，需要检验族与校正方法，原始双侧 p 值只能作为参考。对于风险比等比值尺度，请确认零假设与变换方式。变化百分数与组别、时间点或分句对应不清时暂停判断，不能将 95% CI 的 95% 当作变化率。检查只覆盖明确写出的常用表达。运行 python3 examples/adjustment_test.py 复测。

双侧检验在浮点下溢时保留待复核状态。报告为零的 p 值需核查精度。置信区间旁带百分号的 p 值不可直接当作比例值。
