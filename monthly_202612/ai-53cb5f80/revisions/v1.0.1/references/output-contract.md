# 输出契约（result.json）

## 1. 顶层字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `case_id` | string \| null | 回填输入 `case_id`；无法读取时为 null |
| `result` | object | 主结果，见下 |
| `evidence` | array | 逐候选的回查证据，与 `result.judgments` 一一对应 |
| `status` | `success` \| `partial` \| `blocked` | 完成状态 |
| `uncertainties` | array | 未决项（未命中特征、锁定段等） |
| `reason` | object \| array | 仅 `blocked` 时出现 |
| `run` | object | 版本、argv、耗时、规则条数、`text_modified=false` |

## 2. `result`

```json
{
  "judgments": [ ... ],
  "counts": {"revise": 3, "keep": 3, "total": 6},
  "edits": []
}
```

`edits` 恒为空数组：本题只判断、不改写。任何写入 `edits` 的行为都视为越界。

## 3. `result.judgments[i]`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `candidate_id` | string | 是 | 原样回填输入编号 |
| `verdict` | `"revise"` \| `"keep"` | 是 | 严格二选一，不接受 `maybe`/`unclear` |
| `observed_features` | array | 是 | 可空；每项 `feature_id`/`name`/`description`/`matched`/`advice`/`must_keep` |
| `feature_ids` | array | 是 | 命中的形式特征编号，便于机检 |
| `context_function` | string | 是 | 语境功能，须能指回原句功能 |
| `evidence.locator` | object | 是 | `para_id`、`char_start`、`char_end`、`quote` |
| `evidence.basis` | array | 是 | 规则号 + 规则名 + 命中片段；未命中时写“未命中 FEATURES 中任何规则” |
| `boundary.type` | `"protect"` \| `"clean_only"` | 是 | `keep` → `protect`；`revise` → `clean_only` |
| `boundary.items` | array | 是 | `keep`：保护的定义/顺序/证据边界；`revise`：不得丢失的内容 |
| `handling` | string | 是 | 处理方向；`keep` 以“保留：”开头，`revise` 以“修改：”开头 |
| `text_unchanged` | bool | 是 | 恒为 true |

## 4. `evidence[i]`

```json
{"candidate_id": "C01-3", "para_id": "P2", "char_span": [3, 31],
 "quote": "将病灶稳定定义为连续两次随访中最大径变化不超过 2 mm",
 "rules": ["G01", "G05"], "verdict": "keep"}
```

机检约束：`quote` 必须是 `manuscript[para_id].text` 的子串，且
`manuscript[para_id].text[char_span[0]:char_span[1]] == quote`。

## 5. blocked

```json
{"status": "blocked",
 "reason": {"code": "missing_required_field",
            "detail": "输入缺少必需字段，不做猜测",
            "fields": ["candidates[0].candidate_id"]},
 "result": {"judgments": [], "counts": {"revise": 0, "keep": 0, "total": 0}, "edits": []}}
```

| `reason.code` | 触发条件 |
|---|---|
| `missing_required_field` | 顶层或候选缺必需字段 |
| `duplicate_candidate_id` | 候选编号重复 |
| `candidate_anchor_not_found` | 候选文本无法在指定段落逐字定位 |
| `input_unreadable` | 文件不存在或 JSON 解析失败 |

blocked 时不得输出任何 `judgments`。
