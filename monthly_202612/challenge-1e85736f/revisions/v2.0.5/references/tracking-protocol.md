# 追踪协议（tracking-protocol）：订阅配置、去重键、窗口与重放

本文件是 `increment_audit.py` 的输入约定。**执行期无网络**：一次"跟踪"= 在题面提供的本地库
上跑一个固定窗口，并与给定快照比对；本文件不描述任何联网抓取动作，也不承诺调度已部署。
字段语义不确定时留空并在 `uncertainty` 说明，**不要默认**。

## 1. 订阅配置 `tracking_config.json`

| 字段 | 必填 | 说明 | 反例 |
|-|-|-|-|
| subscription_id | 是 | 稳定标识，同一订阅跨窗口不变 | 每窗生成新 id，无法串起来 |
| timezone | 是 | 统一时区（`+08:00` / `UTC`）；决定窗口边界的解释 | 不写时区，跨窗边界错位一天 |
| window.start / window.end | 是 | `[start, end)`，`YYYY-MM-DD`；start 应等于上一快照的 end | 用"最近 30 天"滚动窗口 |
| backfill_from | 否 | 显式补抓起点；只用于缺口修复，正常窗口不填 | 每窗都带 backfill，重复计算 |
| sources | 是 | 本地来源文件名/来源类型清单，必须与语料一一对应 | 写 "crossref" 但材料里没有导出 |
| blocks[] | 是 | `[{id, terms[], synonyms[]}]`；块内 OR、块间 AND | 只写一个缩写词 |
| date_field_priority | 是 | 默认 `["published","first_indexed"]`；缺省字段必须在报告里体现 | 用抓取时间当发布时间 |
| dedupe.order | 是 | `["doi","arxiv","title+first_author"]` | 只按标题字符串相等判重 |
| alert.max_items | 否 | 单窗最多投递条数；超出进 `suppressed(alert_cap)` | 无上限，一窗推 50 条 |
| alert.min_blocks | 否 | 至少命中几个概念块才算相关；0 = 不过滤 | 设为 0 却声称"已过滤无关" |
| alert.priority | 否 | 默认 `retraction > correction > new > version_update` | 把撤稿混在普通新文献里 |

`config_effective.json` 会写回 `generated_query`（由 blocks 拼出的布尔式）与 `config_sha1`；
**它只是配置，不是"已运行"的证据**。

## 2. 去重键与版本链

| 优先级 | 键 | 归一化 | 说明 |
|-|-|-|-|
| 1 | DOI | 小写、去 `https://doi.org/`、去尾部标点 | 最稳；同一 DOI 不同来源必合并 |
| 2 | arXiv ID | 小写、去版本后缀 `v2` | 预印本主键 |
| 3 | 标题+首作者 | 小写、去标点、压空白、取 `sha1` 前 12 位 | 兜底；无 DOI 的出版社条目 |

版本链规则：

1. 同标题 + 同首作者、DOI 不同的两条 → **同一作品的两版**（preprint → published），
   保留两条 DOI，`merged_from` 记录来源；只推最新一版，`change_type: version_update`。
2. 同一 DOI、`pub_type`/`update_to` 变化 → `version_update`。
3. `pub_type`/`update_to`/关系字段含 `retract` / `erratum` / `correction` / `addendum`
   → `retraction` / `correction`，优先级最高，正文必须写"这是更正/撤稿，不是新发现"。
4. 标题同但首作者不同 → **不合并**（可能是同题不同团队），在 `uncertainty` 记一条。

反例：把预印本 `arXiv:2401.00001` 与正式版 `10.1016/j.xxx` 当两条新增推送 → 用户收到重复内容，
订阅价值下降。

## 3. 时间窗与日期判定

| 情况 | 判定 | 记录 |
|-|-|-|
| `published` 在 `[start, end)` 且键不在基线 | 新增 `new` | `date_field_used: published` |
| `published` 在窗口内、键在基线但签名变化 | `version_update` | `why_new.reason: version_changed` |
| 只有 `first_indexed` | 按入库日落窗，标 `date_field_used: first_indexed` | 正文提示"入库日非发布日" |
| `published` < start 但本窗首次出现 | `backfill`（延迟入库） | 单独成表，不计入新增 |
| 无任何日期字段 | `suppressed(no_date)`，`unknown` | `window_report.counts` 计数 |
| 只有年份（`2023`） | 保留，`date_granularity: year`、`boundary_uncertain: true` | 不补成 `2023-01-01` 当精确日 |
| 日期 ≥ end | `future_date`，抑制；其键不写入 `snapshot_next`，日期可用后下一窗仍可重新判定 | 可能是预发布/字段错误，人工确认 |
| 时区偏移 | 按日期字符串的年月日比较（当前不做偏移换算）；跨时区边界条目在 `uncertainty` 说明 | 不得声称已换算 |

窗口连续性检查：`continuity.seamless = (snapshot.window.end == window.start)`；
不连续时必须写缺口天数，并把缺口期内的条目按 `backfill` 处理，**不得并入新增**。

## 4. 提醒抑制

1. 同一 `dedupe_key` 只保留一条（版本链只留最新）。
2. 主题过滤：`alert.min_blocks > 0` 时，命中概念块不足的进 `suppressed(off_topic)`。
3. 排序：`alert.priority` 顺序 → 同日按日期倒序。
4. 截断：超过 `alert.max_items` 的进 `suppressed(alert_cap)`，`answer` 写明"顺延 N 条"。
5. **不得**把抑制项静默删除；每条都要能回答"为什么没推"。

## 5. 幂等与重放

- 输入（records + config + snapshot）不变 → 重跑得到的 `increment` 键集合与顺序不变；
  `run_id` 由 `config_sha1 + 窗口 + 增量键` 计算，重跑一致。
- 重跑结果不一致时：说明输入或语料变了，写 `changes[]` 并保留两份快照哈希，不覆盖旧记录。
- 回放一个历史窗口：用当窗的 `config_effective.json` + 当时的 `records_raw.jsonl` + `snapshot_prev.json`，
  命令见 SKILL.md 第 5 步；**不要**用当前语料回放历史窗口后声称"当时就是这些结果"。
- 每个窗口都保留：`window_report.json`、`snapshot_next.json`、`increment.jsonl`、`suppressed.jsonl`，
  构成可审计的窗口序列。

## 6. 反例合集（会被判为不合规）

1. 无快照的首次运行写"本周新增 12 篇"——应写 `first_seen` 并声明无基线。
2. 用 `retrieved_at`/抓取时间填 `published`——日期造假。
3. 全量重扫后把"上次没见过"当新增，不解释水位与窗口——无法回放。
4. 同一篇的预印本与正式版各推一次——去重/版本链失效。
5. 只输出配置就宣称"已部署每日追踪"——伪造运行状态。
6. 把 `2022` 的延迟入库条目塞进 2026-02 的新增量——窗口边界失效。
7. 抑制清单缺失，只给"精选 10 条"——评审无法判断漏推了哪些。
