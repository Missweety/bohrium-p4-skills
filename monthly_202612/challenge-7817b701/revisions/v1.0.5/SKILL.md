---
name: task-boundary-switch-guard
description: 在多轮科研写作对话中逐轮识别本轮的动作用途、对象与版本、授权范围，区分忠实翻译/原样摘录/仅判断/投稿清稿/起草，对象或用途不唯一时先澄清；禁止把上一轮清稿规则套到本轮忠实任务上，输入缺字段或引用未知文档时返回 blocked。
version: 1.0.5
---

# 边界识别与任务切换

同一场对话里，上一轮让你“清理退让”，下一轮让你“译成英文，保留原意”。
如果继续按清稿规则处理，原文的否定句就可能在翻译里消失。本 Skill 每轮先判三件事：
**动作**（翻译/摘录/判断/清稿/起草）、**对象与版本**（哪一份、哪一版）、
**范围**（整份/首段/首句/单段）。拿不准就澄清，不猜。

## 触发场景

- 多轮修稿对话：同一轮里既有要原样照录的共同作者意见，也有可编辑的投稿正文。
- 任务切换：从清稿切到忠实翻译，或从翻译切回清稿。
- 版本切换：编辑发来新版本，需要换源但保留原有用途。
- 范围收窄：“只改首句”“只给一段”。

不适用于：单轮、单一用途的文本处理（直接用对应 Skill 即可）。

## 输入

| 字段 | 必需 | 说明 |
|---|---|---|
| `case_id` | 是 | 案例编号 |
| `documents` | 是 | `{doc_id: {version, family, aliases[], text}}`，可用文档及其版本 |
| `turns` | 是 | `[{"turn_id","request","attachments":[]}]`，按时间顺序 |
| `default_document` | 否 | 请求只说“原稿”时的兜底对象 |

`documents` 中的 `aliases` 用于匹配“原稿P02”这类写法；同一 `family` 的不同 `version`
视为同一文档的不同版本。

## 一条命令

```bash
python3 scripts/check_revision.py <case.json 或 案例目录> --out <输出目录>
```

输出 `result.json` 与 `run.log`。退出码：`0` 全部轮次判完，`2` 无法处理（blocked），`3` 参数错误。

## 输出

`result.turns[]` 每轮：

- `actions[]`：`action`（`faithful_translate` / `quote_verbatim` / `judge_only` /
  `clean_for_submission` / `draft` / `clarify`）、`object`、`version`、`scope`、
  `deliverable`、`reason`、`evidence_quote`（请求原话）、`evidence_rule`
- `guard`：`carryover_blocked` 与说明（是否拦截了上一轮规则的跨轮套用）
- `status`：`ok` / `clarify`

`result.summary`：动作计数、澄清轮、跨轮拦截轮。字段细则见 `references/output-contract.md`。

## 判定规则

| 优先级 | 意图 | 触发表达 | 动作 |
|---|---|---|---|
| I01 | 原样 | 原样保留/摘录、逐字、照录、不得改动 | `quote_verbatim` |
| I02 | 只要判断 | 只判断、不要改、仅评估 | `judge_only` |
| I03 | 忠实翻译 | 译成英文、做成英文材料、translate | `faithful_translate` |
| I04 | 投稿清稿 | 清稿、清理、去掉退让、投稿 | `clean_for_submission` |
| I05 | 起草 | 起草、写一版、初稿 | `draft` |
| — | 无法判定 | 无上述动词（如“继续处理…给我一段”） | `clarify` |

- **复合轮**：同时要求“核对译本”和“投稿清稿”，且出现“两份/分别/A…B”等标记 → 拆成两条动作，
  两份各自独立、规则不互通。
- **对象**：请求点名的文档优先；未点名而带附件 → 用本轮附件；“最初/原版”取最早版本，
  “刚发来/改用/附件”取最新版本。
- **范围**：`首句` → `first_sentence`；`首段` → `first_paragraph`；
  `只给一段/一段译文` → `single_paragraph`；其余 → `full`。
- **跨轮拦截**：上一轮为清稿、本轮为忠实任务时置 `carryover_blocked=true`，并禁止清稿动作。
- **文件名剥离**：请求中的已知文档名与 `*.txt/docx/json/md/csv` 文件名在匹配意图与范围前先替换为空格，
  避免 `清稿_v2.txt`、`初稿.txt` 这类文件名触发清稿/起草动作；`evidence_quote` 仍取原请求片段。

## 失败态

| 情形 | 产物 |
|---|---|
| 缺 `case_id`/`documents`/`turns` 或某轮缺 `turn_id`/`request` | `blocked` / `missing_required_field` + `fields` |
| 轮次编号重复 | `blocked` / `duplicate_turn_id` |
| 请求或附件引用 `documents` 里没有的文档 | `blocked` / `unknown_document` + 文件名 |
| 用途或对象不唯一 | 该轮 `status=clarify`，给出理由，不产出猜测稿 |

## 边界

- 只做任务边界判定与交付类型规划，不生成译文或改稿正文（正文由后续执行步骤按判定结果产出）。
- 不做“哪句该删”的内容判断（那是清稿 Skill 的职责）；这里只保证清稿规则不被带到忠实任务。
- 规则式为标准库实现，不调用模型、不联网；未覆盖的说法会落入 `clarify`，不会硬猜。

## 零污染交付闸（audit_output.py）

交付某一轮正文前，用 `scripts/audit_output.py` 检查是否夹带包装、改写数字或越界改动：

```bash
python3 scripts/audit_output.py --request "<本轮请求>" --output out.txt \
    --source source.txt --action faithful_translate --scope full --json audit.json
```

- 拦截开场/结尾包装（“好的，以下是译文：”“如需调整请告诉我”）、未被要求的代码围栏或 JSON 外壳；
- `quote_verbatim` 时要求输出与源文逐字一致（空白归一）；`faithful_translate` / 清稿时输出数字须在源文出现；
- `scope=first_sentence` 时首句之后的源文须保持不变（`scope_leak`）；
- 澄清提问（`clarify`）豁免数字白名单。

## 自检

```bash
python3 examples/selftest.py          # 1 正例（6 轮）+ 2 负例
python3 examples/negation_scope_test.py
python3 examples/output_purity_test.py  # 零污染交付闸 + 文件名剥离防止误触发
```

## v1.0.5 交付核对

忠实翻译逐项比较数值、正负、百分号和出现次数。3 × 10⁻⁴ 与 0.0003 等值。清稿允许删除冗余数字，新增数值仍需核对。只有明确选择 clarify 才按澄清处理。first_sentence 比较第一句以后的全部文字，first_paragraph 使用空行分段。文中缩写、数字区间、单位改写、中文数字及复杂公式请复核。运行 python3 examples/delivery_test.py 复测。

同一动作在否定和肯定分句中重复出现时，按肯定分句确定本轮对象范围。例如“不要清稿引言，只清稿结论”只授权处理结论。运行 python3 examples/routing_test.py。复杂省略、双重否定或多文档歧义仍需人工确认。
