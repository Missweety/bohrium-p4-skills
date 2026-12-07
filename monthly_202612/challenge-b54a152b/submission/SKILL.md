---
name: discussion-drafting-guard
description: 依据研究记录与提纲起草科研讨论正文，把研究事实、真实限制、待核实问题与未来建议分区表述，不把提纲里的待核实疑问写成研究缺陷、不添加无据退让；输出完整正文、论断溯源表与自检结果，缺字数范围或引用不存在记录条目时返回 blocked。
version: 1.0.0
---

# 讨论起草中的冗余防御性表达预防

讨论初稿最容易出问题的地方，不是写得少，而是**多写了没有依据的谨慎**：
提纲里一句“会不会还有别的因素”，落到正文就成了“本研究存在未控制的混杂”。
本 Skill 在生成阶段就分型：事实直述、限制写成边界、待核实写成“未评估/尚待验证”、
建议写成“后续研究可……”，并在生成后自检套话与论断溯源。

## 触发场景

- 已有研究记录 + 讨论提纲 + 文体与字数要求，需要一版可继续编辑的讨论正文。
- 需要防止把“待核实问题”写成“研究缺陷”、把“未报告信息”写成“具体不足”。
- 需要正文每条论断都能追到记录或提纲条目。

不适用于：已有成稿需要清理退让（改用去除防御性表达 Skill）、需要逐句保真改写。

## 输入

| 字段 | 必需 | 说明 |
|---|---|---|
| `case_id` | 是 | 案例编号 |
| `style.word_range` | 是 | `[min, max]`，中文字符数范围（不计空白） |
| `research_record` | 是 | 必含 `design`/`findings`/`negative_findings`/`limitations`；可选 `future_work` |
| `outline[]` | 是 | `{item_id, type, ref?, claim?}`，`type ∈ finding/negative/limitation/unverified/recommendation` |

`finding`/`negative`/`limitation` 必须给 `ref` 且能在记录中找到；
`unverified`/`recommendation` 用 `claim`，也可用 `ref` 指向 `future_work`。

## 一条命令

```bash
python3 scripts/main.py <case.json 或 案例目录> --out <输出目录>
```

产物：`result.json`（正文 + claim_ledger + self_check）、`draft.md`（纯正文）、`run.log`。
退出码：`0` 成功，`1` 部分完成（字数越界），`2` 无法处理，`3` 参数错误。

## 输出

`result.text`：完整讨论正文，三段结构——主要发现 / 研究边界 / 待验证问题与后续工作
（某类无条目则该段不出现）。

`result.claim_ledger[]`：每句的来源条目、类型、记录原文、强度、渲染规则（`TPL_*`）。
`result.self_check`：`forbidden_phrases_found`、`unverified_not_claimed_as_finding`、
`all_claims_traced`、`invented_numbers`。
`result.counts`：字符数、段落数、字数范围与是否在范围内。字段细则见 `references/output-contract.md`。

## 表述模板

| 提纲类型 | 模板 | 目的 |
|---|---|---|
| `finding` | “本研究发现，{记录原文}。”/描述性结果用“描述性结果显示，” | 事实直述，不改数值与方向 |
| `negative` | “本研究的阴性结果为：{记录原文}。” | 阴性结果保留，不写成“无意义” |
| `limitation` | “本研究的限制在于：{记录原文}。” | 边界如实写，不加码 |
| `unverified` | “关于{问题}，本研究未作评估，尚待后续研究验证。” | 疑问是待验证，不是缺陷 |
| `recommendation` | “后续研究可{建议}。” | 建议不反推当前结论 |

禁用套话清单（生成即自检）：可能存在其他未测量的混杂因素、可能不具有普适性、
由于各种原因、受限于客观条件、众所周知、在所有情况下、普遍适用于所有。

## 失败态

| 情形 | 产物 |
|---|---|
| 缺 `case_id`/`style`/`research_record`/`outline` 或 `style.word_range` | `blocked` / `missing_required_field` + `fields` |
| 提纲类型不在枚举内 | `blocked` / `unknown_outline_type` |
| `ref` 在记录中不存在 | `blocked` / `unknown_source_ref` + 条目与 ref |
| 条目既无 `claim` 也无 `ref` | `blocked` / `outline_item_incomplete` |
| 字数越界 | `status=partial`，不用套话凑字数 |

## 边界

- 只用给定研究记录；不补文献、不补数据、不生成记录里没有的数值。
- 不把计划、假设或示例写成已完成研究；`unverified` 一律按“未评估”表述。
- 模板化生成保证可溯源，但句式变化有限；作者仍需按领域习惯润色。
- 规则式为标准库实现，不调用模型、不联网。
