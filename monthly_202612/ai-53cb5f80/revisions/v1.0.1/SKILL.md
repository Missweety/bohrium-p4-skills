---
name: ai-feature-context-judge
description: 对脚本圈出的疑似 AI 式表达逐项做“应修改/应保留”二元判断，输出形式特征、语境功能、可回查依据与处理方向，不改写原文、不扩大候选范围；输入缺必需字段或候选锚点无法逐字定位时返回 blocked。
version: 1.0.1
---

# 语境判别：AI 特征是否构成编辑问题

脚本能稳定找到“比较句、编号结构、强调语”，但判断不了它在本段里是不是真问题。
本 Skill 把**形式命中**与**编辑结论**分开：先记录观察到的特征，再用语境保护规则判断
该表达是否承担定义、方法顺序、证据限定、否定范围或定量结果，最后只输出二选一结论。

不改写原文。处理方向只写“该动什么、不能丢什么”，不产出替换稿。

## 触发场景

- 已有 Word 原稿 + 脚本候选清单，需要对候选项逐项判“改/不改”。
- 需要保护承担定义、方法步骤、证据与结论边界的正常学术表达，避免机械判错。
- 需要可回查的逐项理由（候选编号 → 原句 → 规则 → 结论）。

不适用于：需要直接产出改写稿（改用保真改写 Skill）、需要跨轮次判断任务边界（改用边界识别 Skill）。

## 输入

单个 JSON（默认 `case.json`，也接受 `input.json`）：

| 字段 | 必需 | 说明 |
|---|---|---|
| `case_id` | 是 | 案例编号，如 `C01` |
| `manuscript` | 是 | `[{"para_id","text"}]`，完整原稿分段 |
| `candidates` | 是 | `[{"candidate_id","para_id","text"}]`，脚本候选，`text` 必须能在该段逐字找到 |
| `locked_paragraphs` | 否 | 作者锁定段，段内候选一律保留 |
| `author_scope` / `notes` | 否 | 作者编辑范围与说明，仅记录 |

字段缺失、候选编号重复、候选文本无法逐字定位 → `blocked`，写明缺哪个字段/哪个候选，不做猜测。

## 一条命令

```bash
python3 scripts/main.py <case.json 或 案例目录> --out <输出目录>
```

输出目录得到 `result.json`（判断主结果）与 `run.log`（真实执行记录）。
退出码：`0` 全部判断完成，`1` 部分完成，`2` 无法处理（blocked），`3` 参数错误。

## 输出

`result.json` 顶层：`case_id` / `result` / `evidence` / `status` / `uncertainties`。
`result.judgments[]` 每项含：

- `candidate_id`、`verdict`（`revise` | `keep`）
- `observed_features[]`：命中的形式特征（`feature_id`、`name`、`matched`、`description`）
- `context_function`：该表达在本段承担的语境功能
- `evidence`：`locator`（`para_id` + `char_start/char_end` + `quote`）与 `basis`（命中的规则与片段）
- `boundary`：`protect`（保留时保护什么）或 `clean_only`（修改时只清什么、不能丢什么）
- `handling`：处理方向；`text_unchanged: true`

`result.edits` 恒为 `[]`，本题不产出改写。字段细则见 `references/output-contract.md`。

## 规则如何解释

形式特征表 `FEATURES`（F01 强调导入语 … F10 让步转折套式）只负责“观察”，
语境保护表 `GUARDS` 负责“定性”：

| 保护规则 | 保护对象 | 检查范围 |
|---|---|---|
| G01 正式定义 | 术语定义与判定阈值 | 候选句 |
| G02 方法步骤与顺序 | 步骤先后关系 | 候选句 |
| G03 证据与适用限定 | 样本、置信区间、非随机设计等边界 | 候选句 |
| G04 否定与排除结论 | 阴性结果与否定范围 | 候选句 |
| G05 定量结果陈述 | 数值、单位、P 值 | 所在段落 |
| G06 引文落点 | 引文归属 | 所在段落 |

判定顺序：锁定段 → 语境保护命中（`keep`）→ 仅形式命中（`revise`）→ 都未命中（`keep`，
记入 `uncertainties`，不扩大候选范围）。每条判断的 `basis` 都写明命中的规则号与命中片段。

## 失败态

| 情形 | 产物 |
|---|---|
| 缺 `case_id`/`manuscript`/`candidates` 或候选缺 `candidate_id`/`text` | `status=blocked`，`reason.code=missing_required_field`，`reason.fields` 列出路径 |
| 候选编号重复 | `blocked`，`duplicate_candidate_id` + 重复 ID |
| 候选文本不在原稿中 | `blocked`，`candidate_anchor_not_found` + 候选清单 |
| 输入文件不可读/非 JSON | `blocked`，`input_unreadable` |

blocked 时 `result.judgments` 为空，不输出任何猜测性判断。

## 边界

- 只处理给定候选；候选之外的句子不出评语，也不新增候选。
- 不判断“文本是不是 AI 写的”，只判断该表达在当前语境中是否构成编辑问题。
- 规则式为标准库实现，不调用模型、不联网；规则的覆盖面有限，未命中特征不等于文本无问题。
- 不改写、不生成替换句；需要成稿请配合保真改写 Skill。
