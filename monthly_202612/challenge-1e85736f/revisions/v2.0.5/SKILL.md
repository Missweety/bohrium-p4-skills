---
name: lit-window-tracker
description: 按订阅配置与固定时间窗在题面给定的本地文献库中识别"相对上次快照真正新增"的文献：稳定去重键合并预印本/正式版/同源重复，逐条给出版本链与新增证据（发布日字段值+来源），日期缺失标 unknown，输出增量清单、补抓清单、抑制清单、下一窗快照与可按时执行的追踪配置；不联网、不假装定时任务已经运行。
version: 2.0.5
license: MIT
---

# 最新文献发现与追踪：这一窗新增了什么，为什么算新

把"追新"拆成 **订阅配置 → 固定时间窗 → 本地库取数 → 单窗去重/版本链 → 与上次快照比对 →
增量/补抓/抑制三张清单 → 提醒合并与抑制 → 快照推进 → 可回放记录**。
核心主张：每条"新增"都要能回答 **哪一字段证明它是新的**（`published` 还是 `first_indexed`、
基线里没有还是版本变了）；答不出来的不许进增量清单。**执行期无网络**，所谓"订阅执行"=
在题面提供的本地库快照上跑一次窗口；`tracking_config.json` 是给调度器的配置，
**不是"已运行"的证据**。

## 触发场景（何时使用）

触发：用户/题面要求"跟踪某主题的最新文献/做定期订阅/按周按月增量/识别预印本转正式版/
压掉重复推送/给下一窗水位"；材料里已有本地文献库（Crossref/EuropePMC 导出、参考文献表、
组织方本地增量导入状态、PDF 文本）。

不触发：只要一次性的主题检索与排序（走 `literature-search-planner`）；只读单篇论文或写综述；
要求真实定时抓取/网页轮询（本 Skill 不联网，只能产出配置与一次窗口的执行结果）。

## 输入

`/input/case.json`（回退 `./case.json`、`/app/input/case.json`）与同目录 `task.md`。
开工前必须确认（找不到就写进 `uncertainty`，**不许默认**）：

1. **订阅对象**：主题概念块（术语+同义词）、限定条件（语言、文献类型、来源）。
2. **时间窗**：`[start, end)` 与**时区**；上次窗口结束 = 本次开始（无缝）还是显式补抓。
3. **基线**：是否提供上次快照/水位（`snapshot_prev.json` 或组织方的"已导入状态"）。
   **没有基线时，本窗只能报 `first_seen`，不得称为"新增"。**
4. **日期字段**：发布日（`published`/`issued`）与入库日（`first_indexed`/`created`）是否都可得；
   哪个算"新"的判据必须写清楚。
5. **输出契约**：`case.json.output_contract` 字段名逐个抄下，`result.json` 全回填。

## 一条命令（最小可运行）

```bash
python3 scripts/increment_audit.py --records work/records_raw.jsonl \
  --config work/tracking_config.json --snapshot work/snapshot_prev.json --out work
```

`records_raw.jsonl` 与 `tracking_config.json` 由执行者按"输入"与
`references/tracking-protocol.md` 准备；随后用 `kernel.py emit/check` 落盘 `result.json`。

## 执行流程

1. **契约**：`python scripts/kernel.py init --case /input/case.json --out work` → `work/contract.json`。
2. **语料索引**：`python scripts/kernel.py index --materials <材料路径...> --out work`
   → `work/evidence.json` + `work/corpus.txt`；不可读文件如实标记。
3. **订阅配置**：写 `work/tracking_config.json`（字段与反例见 `references/tracking-protocol.md`）：
   `subscription_id`、`timezone`、`window{start,end}`、`sources`、`blocks[]`、
   `dedupe.order`、`alert{max_items,min_blocks,priority}`、`date_field_priority`。
   时间窗左闭右开；`window.start` 必须等于上次 `snapshot.window.end`（补抓时显式写 `backfill_from`）。
4. **取数**：把本地库条目整理为 `work/records_raw.jsonl`（一条一行，保留真实字段），
   只搬语料中存在的条目；**不补摘要、不补 DOI、不补日期**。
5. **增量审计**：`python scripts/increment_audit.py --records work/records_raw.jsonl \
   --config work/tracking_config.json --snapshot work/snapshot_prev.json --out work`
   → `work/increment.jsonl`（本窗**完整**增量：`new` / `version_update` / `correction` / `retraction`）、
   `work/alerts.json`（按优先级排序、已按 `max_items` 截断的应投递提醒）、
   `work/backfill.jsonl`（本窗才入库但发布日早于窗口，属于延迟入库）、
   `work/suppressed.jsonl`（`duplicate` / `seen_before` / `no_date` / `future_date` /
   `off_topic` / `alert_cap`）、`work/window_report.json`、`work/snapshot_next.json`、
   `work/config_effective.json`（含生成的查询式与 `config_sha1`）。
   首次运行（无快照）时 `first_run: true`，增量类型统一降级为 `first_seen` 并在报告里点名。
6. **人工复核（必做）**：从 `increment.jsonl` 抽 3–5 条回读 `corpus.txt`，核对标题、
   `published` 字段值与来源文件名；核对至少 1 条 `version_update` 的版本链（预印本 DOI/正式 DOI）；
   误判改回并记 `changes[]`。
7. **提醒组装**：按 `alert.priority`（retraction > correction > new > version_update）合并，
   同名/同 DOI 只留一条；`increment.jsonl` 保留完整增量，只有 `alerts.json` 按 `max_items` 截断，
   被截断项另记 `suppressed.jsonl(alert_cap)`。在 `answer` 写明"本窗 N 条，应投递 M 条，余下因上限未投递"。
8. **证据与核验**：`work/quotes.json` 写 `[{claim, source_path, line, quote}]`，
   quote 必须是 `corpus.txt` 中真实出现的片段（标题原文/日期字段原值），
   `python scripts/quote_check.py --evidence work/quotes.json --corpus work/corpus.txt --out work/quote_check.json`
   必须 `verdict=pass`。
9. **产出**：写 `work/draft.json`（字段见 `references/output-contract.md`）。
   `kernel.py emit` **只复制 `output_contract` 里列出的字段**，所以 `answer`、`evidence`
   也要作为 `draft.fields` 的同名字段写入（`evidence` 取自已通过核验的 `work/quotes.json`）；
   `python scripts/kernel.py verify --text work/summary.md --evidence-dir work --out work`；
   `python scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output`；
   `python scripts/kernel.py check --out /app/output` 必须 PASS。

## 领域规则表

| 环节 | 默认规则 | 依据 | 反例（判为不合规） |
|-|-|-|-|
| 窗口 | 左闭右开 `[start, end)`，时区随配置固定；窗口连续无重叠 | 可复算 | 每窗用"最近 7 天"，导致重复与漏检 |
| 水位 | `snapshot.window.end` 即下一窗 `start`；补抓写 `backfill_from` 并单列 | 增量可回放 | 无水位，每次全量重扫再叫"新增" |
| 去重键 | DOI（小写去 `doi.org` 前缀）→ arXiv ID → 归一化标题+首作者；保留首条并记 `merged_from` | 同文多源 | 按标题字面判重，放过大小写/标点差异 |
| 版本链 | 同标题同首作者视为同一作品的版本链：`preprint` → `published` → `revision`；保留两版 DOI 与关系 | 预印本转正式版 | 把正式版当"新文献"再推一次 |
| 日期判据 | 优先 `published`；只有入库日时用 `first_indexed` 并标 `date_field_used`；**年份级粒度标 `boundary_uncertain`** | 诚实标不确定性 | 把 `2023` 补成 `2023-01-01` 当精确日 |
| 缺失日期 | 标 `unknown`，进 `suppressed(no_date)`，不参与窗口判定；报告计数 | 不猜时间 | 用抓取时间冒充发布时间 |
| 延迟入库 | 发布日 < 窗口起点但本窗首次出现 → `backfill`，单独成表并说明 | 入库有延迟 | 直接丢弃或塞进"新增" |
| 撤稿/更正 | `pub_type`/`update_to`/关系字段含 retract/erratum/correction → 对应类型，优先级最高 | 信任与安全 | 当普通新文献推送 |
| 提醒抑制 | 同作品只推一条；按优先级 + `max_items` 截断；被截断的要记录 | 降噪 | 一窗推 40 条重复条目 |
| 幂等 | 同一输入+同一快照重跑，`increment` 的键集合与顺序不变；`run_id` 变化不算新增 | 重跑不二次推送 | 每次重跑都"发现新增" |
| 不假装运行 | 只输出配置与本次窗口结果，不写"已每日自动推送" | 不伪造状态 | 声称 cron 已部署但无记录 |

## 硬性禁止

- 不联网、不定时抓取；不声称"订阅已在运行"或"已推送至邮箱/Slack"，除非题面材料里有投递记录。
- 不编造条目、DOI、日期、被引次数、撤稿状态；日期缺失一律 `unknown`。
- 不用抓取时间/入库时间冒充发布时间；换字段必须标 `date_field_used`。
- 不把"基线里没有"直接等同于"新发表"：必须同时给日期证据和字段名。
- 不隐藏被抑制的条目：`suppressed.jsonl` 必须能解释每一条为什么没推。
- 不在无基线的首跑里写"新增 N 条"，只能写 `first_seen`。
- 不提交预制答案；所有增量必须由本次实际读取的语料与给定快照推导。

## 输出

`/app/output/result.json`：`case_id`、`status`、`answer`（本窗结论：新增/更新/补抓/抑制条数 +
判据 + 未完成项）、`structured`、`evidence`、`uncertainty`、`limits`。
可复核件：

> 本 Skill 复用平台的 reading 契约（`answer/evidence/uncertainty/limits`），并**追加追踪场景必需的三类输出**：
> ① 时间窗与时区（`window_report{window, timezone, continuity, counts, run_id}`）；
> ② 每条"新增"的判据（`increment[].why_new{reason, field, window}` + `date_field_used/date_value`）；
> ③ 抑制与水位（`suppressed[].reason`、`snapshot_next{window.end, keys[]}`）。
> 若题面把这些放进 `output_contract`，字段名以题面为准。注意 `kernel.py emit` 产出的是**扁平键**
> （`increment`、`window_report` 等直接在 `result.json` 顶层），与本文所说的 `structured.*` 等价。

- `increment.jsonl` / `backfill.jsonl` / `suppressed.jsonl`（每条带 `dedupe_key`、`why_new`、`source_file`）
- `alerts.json`（应投递提醒，按 `alert.priority` 排序并按 `max_items` 截断；不代表已发送）
- `window_report.json`（窗口、时区、连续性、各计数、`alerts_dropped`、`snapshot_excluded_keys`、`run_id`、`config_sha1`）
- `snapshot_next.json`（`keys` 全集 + `window.end` 水位，供下一窗直接使用；`future_date` / `no_date`
  这类本窗未消费的记录键不写入，避免下一窗被 `seen_before` 吞掉）
- `config_effective.json`（订阅配置 + 生成的查询式，可复制给调度器）
- `tracking_runbook.md`（如何按窗口重放：命令、输入、预期产物、失败处理）

字段给谁看：

| 字段 | 读者 | 用途 |
|-|-|-|
| `status` / `limits` | 调用方 Agent | 判断本窗是否完整，是否需要人工接管 |
| `answer` | 用户 | 一句话结论：本窗新增/更新/补抓/抑制多少、判据是什么 |
| `window_report.counts` / `continuity` | 评审 | 核对窗口连续性与计数闭合，确认不是全量重扫 |
| `increment[].why_new` + `date_field_used` | 复核人 | 逐条确认"为什么算新"、用的是哪个日期字段 |
| `suppressed[].reason` | 复核人 | 确认被压掉的条目都有理由，不是静默丢弃 |
| `snapshot_next.keys` | 下一次运行 | 直接作为下一窗水位 |

`status`：`ok`（窗口完整、增量可判定）、`partial`（部分来源不可读、部分日期缺失、提醒被截断）、
`blocked`（无可用语料或无法建立基线且题面要求"新增"）、`refused`（要求真实联网定时抓取）。

## 失败态（blocked / partial）

| 情况 | 处理 |
|-|-|
| 无上次快照（首跑） | `first_run: true`，类型降级 `first_seen`；`answer` 说明"无基线，不能称新增"；照常产出 `snapshot_next.json` |
| 快照与本次窗口不连续（缺口/重叠） | `continuity.seamless=false` 并给出缺口天数；重叠时段按 `backfill_from` 单列，不重复计新增 |
| 日期缺失/只有年份 | `unknown` 或 `boundary_uncertain`；缺失进 `suppressed(no_date)`，年份级保留但标不确定 |
| 时区错位（`2026-03-01T23:30-05:00`） | 按日期字符串的年月日比较（当前不做偏移换算、不留时刻）；跨时区边界条目须在 `uncertainty` 说明 |
| 同作品预印本+正式版同时在库 | 合并为一个版本链，只推最新版本，`change_type: version_update`，附两版 DOI |
| 撤稿/更正记录 | 单独类型，优先级最高，正文注明"这是更正/撤稿，不是新发现" |
| 重复运行同一窗口 | `run_id` 不同但 `increment` 键集必须一致；若不一致，说明是输入变了，写 `changes[]` |
| 提醒量超上限 | `increment` 保留完整；`alerts` 按优先级截断并计数，被截断项进 `suppressed(alert_cap)`，不静默丢弃 |
| 日期晚于窗口/无日期 | 进 `suppressed(future_date/no_date)`，且其键**不写入** `snapshot_next`；日期可用后下一窗仍可重新判定 |
| 预算不足（64 请求 / 900s / 16k tokens） | 先落盘 `window_report.json` 与已判定增量，`status: partial`，`limits` 写未处理来源 |
| python 不可用 | 手工执行等价判定并在 `limits` 说明；不得编造增量或快照 |

## 自检

```bash
python3 examples/selftest.py   # 真实调用入口 + kernel emit/check：1 正例 + 2 负例，30 项断言
python3 eval/metrics.py --out examples/_out/positive --config examples/fixture/config.json
python3 scripts/pack.py        # 打包 + sha256 + 文件数/单文件/总量核对
```

夹具在 `examples/fixture/`，标注为**合成**；负例分别制造"records 不存在"与"config 缺 window"。
`metrics.py` 只读输出目录独立复算，退出码 0 表示全部通过。

## 能力边界（不做什么）

- 不联网、不定时抓取；不声称"订阅已在运行"或"已推送"。
- 不做全文阅读、不自动写综述；不把提醒内容当作科学结论。
- 不替代数据库：只对题面提供的本地库快照与快照水位负责。
- 不在无基线时把 `first_seen` 说成"新增"。

## 文件说明

- `scripts/kernel.py`：init / index / verify / emit / check，仅标准库。
- `scripts/window_io.py`：日期解析（保留年/月/日粒度）、记录归一化、去重键与版本链聚类，仅标准库。
- `scripts/window_rules.py`：单窗判定策略（新增/版本更新/更正撤稿/补抓/抑制），纯函数、可单测。
- `scripts/increment_audit.py`：调用上述模块并与快照比对，产出完整增量、应投递提醒、报告、下一窗快照与配置；
  `max_items` 只截断 `alerts`，未消费（future_date/no_date）记录的键不推进快照，仅标准库。
- `scripts/quote_check.py`：引文逐字核验（容忍连字、软连字符、换行）。
- `references/tracking-protocol.md`：订阅配置字段、去重键与版本链规则、窗口/时区/重放约定与反例。
- `references/output-contract.md`：默认输出字段；题面 `output_contract` 优先。

## 变更记录

- **1.1.0（2026-11-23）**
  1. 修复：`alert.max_items` 截断的是 `increment` 本身，导致 `increment.jsonl` 不是完整增量，
     且契约要求的 `alerts` 从未产出；被截断项下一窗还会被 `seen_before` 吞掉，违背"顺延"承诺。
     现在 `increment` 保留全部本窗增量，新增 `alerts.json` 只对提醒截断，`window_report.counts`
     增加 `alerts / alerts_dropped`。
  2. 修复：`snapshot_next` 无条件收录 `future_date` / `no_date` 记录的键，未来日期条目进入窗口后
     会被判 `seen_before` 永久丢失。现在这两类未消费记录的键不推进快照，报告新增
     `snapshot_excluded_keys`。
  3. 修复（与 search 题共享的 `kernel.py`）：`case.json` 缺 `output_contract` 时 `emit` 丢失
     `answer/structured/evidence` 且 `check` 仍 PASS；现在回退默认契约、缺字段返回非零并由 `check` 拦截。
- 1.0.0：初版。

## 最小调用示例

```bash
python scripts/kernel.py init --case /input/case.json --out work
python scripts/kernel.py index --materials /input --out work
# 手写 work/tracking_config.json；把本地库条目整理为 work/records_raw.jsonl
python scripts/increment_audit.py --records work/records_raw.jsonl \
  --config work/tracking_config.json --snapshot work/snapshot_prev.json --out work
python scripts/quote_check.py --evidence work/quotes.json --corpus work/corpus.txt --out work/quote_check.json
python scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output
python scripts/kernel.py check --out /app/output
```

`work/tracking_config.json` 示意（示例，非案例答案）：

```json
{"subscription_id": "sub-demo", "timezone": "+08:00",
 "window": {"start": "2026-02-01", "end": "2026-03-01"},
 "sources": ["crossref-export", "europepmc-export"],
 "blocks": [{"id": "B1", "terms": ["microbial electrolysis cell"], "synonyms": ["MEC"]}],
 "dedupe": {"order": ["doi", "arxiv", "title+first_author"]},
 "date_field_priority": ["published", "first_indexed"],
 "alert": {"max_items": 10, "min_blocks": 1, "priority": ["retraction", "correction", "new", "version_update"]}}
```

示意输出（节选，示例）：

```json
{"change_type": "new", "title": "<语料内真实标题>", "doi": "10.xxxx/yyyy",
 "dedupe_key": "doi:10.xxxx/yyyy", "date_field_used": "published", "date_value": "2026-02-14",
 "why_new": {"reason": "key_absent_in_snapshot", "field": "published",
             "window": "[2026-02-01, 2026-03-01)", "source_file": "<导出文件名>"}}
```

## v2.0.5 复核说明

先核实 --snapshot 指向上一窗已保存的文件。若给出的文件不存在，程序停止，避免把全部文献误报为首次发现。未来或缺日期的更新保留已有版本签名，待日期可用再判断。相同标题按各自的摘要筛选。题名和首作者相同但强编号不同的论文不再仅按题名归并。跨库的版本关系仍需人工确认。
