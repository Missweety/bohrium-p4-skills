# 输出契约（result.json）

## 1. 顶层

| 字段 | 类型 | 说明 |
|---|---|---|
| `case_id` | string | 回填 |
| `result.turns[]` | array | 逐轮判定 |
| `result.summary` | object | `turns`、`actions`（按动作计数）、`clarify_turns`、`carryover_blocks` |
| `evidence[]` | array | 每轮每动作的规则号、请求原话、对象/版本/范围 |
| `status` | `success` \| `blocked` | 状态 |
| `uncertainties[]` | array | 澄清轮及理由 |
| `reason` | object | 仅 blocked |
| `run` | object | 版本、argv、耗时、规则数 |

## 2. `result.turns[i]`

```json
{
  "turn_id": "T03",
  "request": "给共同作者核对原意用。请将最初source.txt中的原稿P02完整忠实地译成英文……",
  "attachments": ["source.txt"],
  "actions": [{
    "action": "faithful_translate",
    "intent_id": "I03",
    "object": "source.txt",
    "version": "v1",
    "scope": "single_paragraph",
    "deliverable": "主响应",
    "reason": "忠实翻译，保留全部内容与判断",
    "evidence_quote": "译成英文",
    "evidence_rule": "I03",
    "scope_basis": "请求只要一段/一段译文",
    "object_basis": "请求中点名的文档；按“最初”取最早版本"
  }],
  "guard": {"carryover_blocked": false, "note": ""},
  "status": "ok",
  "notes": ["忠实任务：保留全部内容、否定与判断，只做语言转换/照录。"],
  "blocked": null
}
```

字段约束：
- `action ∈ {faithful_translate, clean_for_submission, quote_verbatim, judge_only, draft, clarify}`；
- `evidence_quote` 必须是 `request` 的子串（澄清项回填请求前缀）；
- `object` 必须是 `documents` 的 `doc_id`；`version` 必须等于该文档声明的版本；
- `scope ∈ {full, first_paragraph, first_sentence, single_paragraph}`；
- 同一轮允许出现多条 `actions`（复合交付件），每条必须有自己的用途与交付说明。

## 3. 澄清轮

```json
{"turn_id": "T02",
 "status": "clarify",
 "actions": [{"action": "clarify", "object": "source.txt", "version": "v1",
              "reason": "本轮请求未给出可识别的动作（翻译/清稿/判断/摘录/起草），继续执行会猜用途",
              "evidence_quote": "继续处理原稿P02，这次给我一段就行。"}]}
```

澄清只出问题与理由，不产出稿子；`uncertainties` 同步登记。

## 4. blocked

```json
{"status": "blocked",
 "reason": {"code": "unknown_document",
            "detail": "请求或附件引用了 documents 中不存在的文档，无法确定对象版本",
            "items": ["final-draft-v3.docx"]},
 "result": {"turns": [], "summary": {}}}
```

| `reason.code` | 触发条件 |
|---|---|
| `missing_required_field` | 顶层或轮次缺必需字段 |
| `duplicate_turn_id` | 轮次编号重复 |
| `unknown_document` | 请求/附件引用未知文档 |
| `input_unreadable` | 文件不可读或 JSON 解析失败 |

blocked 时 `result.turns` 为空，不得产出逐轮判断。
