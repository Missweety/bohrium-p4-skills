# 输出契约（result.json）

## 1. 顶层

| 字段 | 类型 | 说明 |
|---|---|---|
| `case_id` | string | 回填 |
| `result` | object | `text` / `paragraphs` / `edits` / `protected` / `counts` |
| `evidence` | array | 改动片段 + 依据；保护句 + 记录引用 |
| `status` | `success` \| `blocked` | 状态 |
| `uncertainties` | array | 未处理项及原因（含数字保护、D05 首次出现、无可清理项） |
| `reason` | object \| array | 仅 blocked |
| `run` | object | 版本、argv、耗时、规则数、`text_modified` |

## 2. `result.text`

完整修订稿，段落之间以空行分隔；被整段删空的段落不出现。

## 3. `result.paragraphs[i]`

```json
{"para_id": "D2",
 "before": "尽管本研究存在一定的局限性，但结果仍具有一定参考价值。",
 "after": "结果仍具有一定参考价值。",
 "status": "edited"}
```

`status ∈ {edited, unchanged, removed, locked}`；`removed` 时 `after` 为空串。

## 4. `result.edits[i]`

```json
{"edit_id": "ED01",
 "para_id": "D2",
 "rule_id": "D01",
 "rule_name": "空泛让步",
 "before_fragment": "尽管本研究存在一定的局限性，但",
 "after_fragment": "",
 "sentence_before": "尽管本研究存在一定的局限性，但结果仍具有一定参考价值。",
 "sentence_after": "结果仍具有一定参考价值。",
 "basis": "让步分句未指向研究记录中的任何具体限制，属无据退让",
 "record_check": "研究记录中未找到与删除片段对应的限制或阴性结果"}
```

约束：`before_fragment` 必须是原稿子串；`after_fragment` 为删除时是空串；
`basis` 与 `record_check` 必填——这是“为什么能删”的可回查依据。

## 5. `result.protected[i]`

```json
{"para_id": "D5",
 "sentence": "未观察到严重不良事件，但不能排除偶然波动。",
 "reason": "句中限制/阴性结果/建议已在研究记录中报告，属必要限定，整句保留",
 "record_ref": [{"category": "negative_finding", "item": "未观察到严重不良事件"}]}
```

## 6. blocked

```json
{"status": "blocked",
 "reason": {"code": "missing_required_field",
            "detail": "输入缺少必需字段（研究记录必须显式给出已报告限制），不做猜测",
            "fields": ["research_record.reported_limitations"]},
 "result": {"text": "", "paragraphs": [], "edits": [], "protected": [], "counts": {}}}
```

blocked 时不得输出修订稿，`revised.md` 只含空内容。
