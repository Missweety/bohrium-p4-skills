---
name: fidelity-preserving-rewrite
description: 对已圈定的科研段落做保真改写，逐段交付可直接替换的成稿与保真核对表；清理强调导入语、重复报道动词、名词化与冗余量词，同时守住数字、引文、否定与论断力度，不守恒即回退为“不改”并说明原因。
version: 1.0.0
---

# 保真改写：AI 特征如何改得更好

问题不是“改不改”，而是改完还能不能直接替换原文。本 Skill 只动圈定目标段，
规则式改写后强制跑一遍保真核对：数字、引文、否定词、认识情态词、义务情态词
任何一项不守恒，该目标立刻回退为原文并写明原因——**宁可交原文，不交漂移稿**。

## 触发场景

- 已有圈定编号段（E01…E08）与编辑目标，需要逐段替换稿。
- 需要同时给出“改了什么、依据哪条规则、保真核对是否通过”。
- 需要防止改写过程中丢数字、丢引文、把否定改成肯定、把“可能”改成“必然”。

不适用于：只需要判断改不改（改用语境判别 Skill）、需要从材料起草新正文（改用讨论起草 Skill）。

## 输入

| 字段 | 必需 | 说明 |
|---|---|---|
| `case_id` | 是 | 案例编号 |
| `targets` | 是 | `[{"target_id","text","para_id","edit_goal"}]`，逐段待改写文本 |
| `locked_paragraphs` | 否 | 锁定段，段内目标一律不改 |
| `language` / `genre` | 否 | 语言与体裁，仅记录 |

缺 `case_id`/`targets`，或某目标缺 `target_id`/`text` → `blocked` 并列出字段路径。

## 一条命令

```bash
python3 scripts/main.py <case.json 或 案例目录> --out <输出目录>
```

退出码：`0` 全部目标处理完成（含“不改”），`1` 部分完成，`2` 无法处理，`3` 参数错误。

## 输出

`result.json`：

- `result.replacements[]`：`target_id`、`verdict`（`replaced`/`no_change`）、`before`、`after`、
  `rules[]`、`reason`（不改时必填）、`fidelity`
- `result.edits[]`：**逐条改动**，含 `edit_id`、`rule_id`、`before_fragment`、`after_fragment`、
  `rationale`——可直接打印“改前→改后”
- `result.fidelity_checklist[]`：每段数字/引文/否定/力度前后对照与状态
- `evidence[]`：按目标汇总的规则级证据

字段细则见 `references/output-contract.md`。

## 改写规则（A01—A09）

| 规则 | 动作 | 依据 |
|---|---|---|
| A01 | 删除句首强调导入语 | 标记不承载命题 |
| A02 | 删除空泛铺垫（众所周知等） | 无具体出处 |
| A03 | 合并同句重复报道动词 | 保留首个归因 |
| A04 | “对X进行了Y”→“Y了X” | 名词化转动词，语义不变 |
| A05 | “具有一定的X”→“有X” | 去空泛量词 |
| A06 | 删除总结套语 | 其后结论保留 |
| A07 | 删除机械序号词 | 并列项已有分号分隔 |
| A08 | 删除同句重复主语 | 第二次出现可省 |
| A09 | 删除括号内重复数值说明 | **受保真核对约束，数值丢失即回退** |

## 保真核对（不通过即回退）

| 检查 | 判定 |
|---|---|
| `numbers_conserved` | 数值多重集合完全一致 |
| `citations_conserved` | `[n]` / `(Author, 2020)` 完全一致 |
| `negations_conserved` | 否定词数量一致（不增不减） |
| `epistemic_not_weakened` | 可能/或许/似乎等不减少 |
| `report_verb_kept` | 原句有报道动词时改写后仍保留 ≥1 |
| `modals_conserved` | 应当/必须/需要数量一致 |

回退时 `verdict=no_change`、`after == before`、`reason.code=fidelity_break`，
并在 `reason.failed_checks` 列出未守恒项。

## 失败态

| 情形 | 产物 |
|---|---|
| 缺必需字段 | `blocked` / `missing_required_field` + `fields` |
| 目标编号重复 | `blocked` / `duplicate_target_id` |
| 目标段在锁定范围 | 该目标 `no_change` / `locked_paragraph` |
| 无规则命中 | 该目标 `no_change` / `no_rule_matched`（不硬改） |
| 改写破坏保真 | 该目标 `no_change` / `fidelity_break` |

## 边界

- 只处理 `targets` 中的段；段外文字不进入 `edits`。
- 不新增事实、不补引文、不把“计划/示例”写成“已完成”。
- 不调整结论力度（不删“可能”、不把“支持”改成“证明”）；需要调整力度时输出不改并说明。
- 规则式为标准库实现，不调用模型、不联网；改写幅度限于局部套话与句式，不做整段重写。
- 保真核对只覆盖可字符串比对的项（数字、引文、否定、情态）；语义级保真需人工复核。
