# 输出契约（result.json）

## 1. 顶层

| 字段 | 类型 | 说明 |
|---|---|---|
| `case_id` | string | 回填 |
| `result.text` | string | 完整讨论正文，段落间空行 |
| `result.paragraphs[]` | array | `para_id`、`role`、`text`、`item_ids` |
| `result.claim_ledger[]` | array | 逐句溯源 |
| `result.counts` | object | `chars`、`compact_chars`、`sentences`、`word_range`、`within_range`、`paragraphs` |
| `result.self_check` | object | 套话、待验证、溯源、虚构数字四项自检 |
| `evidence[]` | array | 条目级证据（记录原文 + 渲染句） |
| `status` | `success` \| `partial` \| `blocked` | 状态 |
| `uncertainties[]` | array | 字数越界、命中套话等 |
| `reason` | object \| array | 仅 blocked |
| `run` | object | 版本、argv、耗时、模板数、`network=offline` |

## 2. `result.claim_ledger[i]`

```json
{"sentence": "本研究发现，干预组症状评分较对照组下降 2.4 分（P=0.03）。",
 "item_id": "O1", "type": "finding", "record_ref": "F1",
 "record_text": "干预组症状评分较对照组下降 2.4 分（P=0.03）",
 "strength": "significant", "render_rule": "TPL_FINDING"}
```

约束：`sentence` 必须逐字出现在 `result.text` 中；`finding/negative/limitation`
的 `record_ref` 必填；`unverified` 的 `sentence` 必含“未作评估”“尚待”，不得含“本研究发现”。

## 3. `result.self_check`

```json
{"forbidden_phrases_found": [],
 "unverified_not_claimed_as_finding": true,
 "all_claims_traced": true,
 "invented_numbers": []}
```

- `forbidden_phrases_found`：正文命中的禁用套话，理想为空；
- `invented_numbers`：正文出现但研究记录中没有的数字（防止编造数据）；
- `all_claims_traced`：每条论断都有 `record_ref` 或属待验证/建议类。

## 4. `result.counts`

```json
{"chars": 200, "compact_chars": 162, "sentences": 6,
 "word_range": [80, 600], "within_range": true, "paragraphs": 3}
```

## 5. blocked

```json
{"status": "blocked",
 "reason": {"code": "unknown_source_ref",
            "detail": "O2 引用的 F9 不在 research_record 中",
            "items": [{"item_id": "O2", "ref": "F9"}]},
 "result": {"text": "", "paragraphs": [], "claim_ledger": [], "counts": {}, "self_check": {}}}
```

| `reason.code` | 触发条件 |
|---|---|
| `missing_required_field` | 缺字段（含 `style.word_range`） |
| `unknown_outline_type` | 提纲类型不在枚举内 |
| `unknown_source_ref` | `ref` 不在研究记录中 |
| `outline_item_incomplete` | 条目缺 `claim`/`ref` |
| `input_unreadable` | 文件不可读 |

blocked 时 `result.text` 必须为空。
