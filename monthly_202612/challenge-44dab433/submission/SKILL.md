---
name: trim-defensive-boilerplate
description: 清理科研讨论稿中的冗余防御性表达——无据疑虑、先扩全称再否认的强主张、反复削弱结论的空泛退让——同时保住研究记录中已报告的限制、阴性结果与作者建议；逐条给出改动片段、依据与保护清单，可直接交回完整修订稿。
version: 1.0.0
---

# 去除稿件中的冗余防御性表达

讨论写完，作者只想把拗口的话改顺，结果稿子里多出一堆“谨慎”。难点不在删，
而在**分清哪句是空泛退让、哪句是真实边界**。本 Skill 逐句比对研究记录：
有记录支持的限定整句保护，没有支持的才清理，并逐条留下依据。

## 触发场景

- 已有完整讨论稿 + 研究记录（设计、已报告限制、阴性结果），需要清冗余退让。
- 需要交付可直接使用的完整修订稿，并说明主要改动与材料依据。
- 需要避免“清防御性表达”时把非随机设计、阴性结果、样本限制一起删掉。

不适用于：需要从材料起草新讨论（改用讨论起草 Skill）、需要逐句判改不改但不改稿。

## 输入

| 字段 | 必需 | 说明 |
|---|---|---|
| `case_id` | 是 | 案例编号 |
| `draft.paragraphs` | 是 | `[{"para_id","text"}]` 完整讨论原稿 |
| `research_record` | 是 | 必含 `design`、`reported_limitations`、`negative_findings`；可选 `recommendations` |
| `edit_requirements.locked_paragraphs` | 否 | 锁定段，不参与清理 |

`research_record.reported_limitations` 必须显式给出（可为空数组），缺失即 `blocked`——
没有记录就无法判断“哪句有据”，不做猜测。

## 一条命令

```bash
python3 scripts/main.py <case.json 或 案例目录> --out <输出目录>
```

输出 `result.json`（结构化结果 + edits + protected）与 `revised.md`（完整修订稿）。
退出码：`0` 成功，`2` 无法处理（blocked），`3` 参数错误。

## 输出

- `result.text`：完整修订稿正文
- `result.paragraphs[]`：逐段 `before`/`after`/`status`（`edited` / `unchanged` / `removed` / `locked`）
- `result.edits[]`：`edit_id`、`para_id`、`rule_id`、`before_fragment`、`after_fragment`、
  `sentence_before`、`sentence_after`、`basis`、`record_check`
- `result.protected[]`：被保护句 + 命中的研究记录条目（`record_ref`）
- `result.counts`：保留/清理/整句删除/保护/锁定句数

字段细则见 `references/output-contract.md`。

## 规则（D01—D06）

| 规则 | 目标表达 | 依据 |
|---|---|---|
| D01 | “尽管…存在一定局限，但…” | 让步未指向任何已报告限制 |
| D02 | “在所有/任何/一切情况下…” | 材料未支持全称前提 |
| D03 | “可能还存在其他未测量的混杂因素” | 列举材料未报告的干扰因素 |
| D04 | “不能排除…”（无具体机制） | 空泛免责，削弱已有发现 |
| D05 | “结论仍需谨慎解读”“尚待进一步验证” | 全文重复出现时，仅保留首次 |
| D06 | “未来仍需要更多大样本研究” | 未指向具体问题的空泛表态 |

判定顺序：句中若出现研究记录里的限制/阴性结果/建议关键词 → **整句保护**；
否则删除命中片段；命中片段含数字 → 不删（避免改动事实）；整句删空 → 该句删除。

## 失败态

| 情形 | 产物 |
|---|---|
| 缺 `case_id` / `draft.paragraphs` / `research_record` 或其中三个记录字段 | `blocked` / `missing_required_field` + `fields` |
| 段落编号重复 | `blocked` / `duplicate_para_id` |
| 锁定段 | 该段 `status=locked`，逐字保留 |
| 无可清理项 | `status=success`、`edits=[]`，并在 `uncertainties` 说明“原稿保持原样” |
| 命中片段含数字 | 不删，记入 `uncertainties` |

## 边界

- 只改 `draft.paragraphs` 内的文字，不新增段落、不补写数据。
- 不删除有记录支持的限制、阴性结果与作者建议（这些是必要科学边界，不是冗余设防）。
- 不按否定词数量或删除字数计“效果”；宁可少删，不误伤。
- 规则式为标准库实现，不调用模型、不联网；未命中的防御性表达不会被处理。
