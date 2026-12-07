# 输出契约（result.json）

## 1. 顶层

| 字段 | 类型 | 说明 |
|---|---|---|
| `case_id` | string | 回填输入 |
| `result` | object | `replacements` / `edits` / `fidelity_checklist` / `counts` |
| `evidence` | array | 规则级证据汇总 |
| `status` | `success` \| `partial` \| `blocked` | 完成状态 |
| `uncertainties` | array | 未命中规则的段等 |
| `reason` | object \| array | 仅 blocked |
| `run` | object | 版本、argv、耗时、规则数、`text_modified` |

## 2. `result.replacements[i]`

```json
{
  "target_id": "E01",
  "para_id": "P1",
  "verdict": "replaced",
  "before": "值得注意的是，结果表明，结果显示，处理组株高增加 12%。",
  "after": "结果表明，处理组株高增加 12%。",
  "edit_goal": "清理重复报道动词与强调导入语",
  "rules": [{"rule_id": "A01", "rule_name": "删除强调导入语",
             "before_fragment": "值得注意的是，", "after_fragment": "",
             "span": [0, 7], "rationale": "句首强调标记不承载命题，删除后主句不变"}],
  "reason": null,
  "fidelity": {"checks": [{"check_id": "numbers_conserved", "ok": true, "detail": "..."}],
               "passed": true,
               "before": {"numbers": ["12"], "citations": [], "negations": 0,
                          "epistemic": 0, "report_verbs": 1, "modals": 0},
               "after": {"numbers": ["12"], "citations": [], "negations": 0,
                         "epistemic": 0, "report_verbs": 1, "modals": 0}}
}
```

约束：
- `verdict=replaced` ⇒ `after != before` 且 `fidelity.passed=true`；
- `verdict=no_change` ⇒ `after == before`，`reason` 必填，`reason.code ∈ {locked_paragraph, no_rule_matched, fidelity_break}`；
- `span` 相对于“该规则应用时的中间文本”，仅用于定位，不保证对应原文偏移。

## 3. `result.edits[i]`

```json
{"edit_id": "E01-ED1", "target_id": "E01", "para_id": "P1",
 "rule_id": "A01", "rule_name": "删除强调导入语",
 "before_fragment": "值得注意的是，", "after_fragment": "",
 "span": [0, 7], "rationale": "..."}
```

`edits` 是给人看的“改前→改后”清单，也是可解释性证据：每条改动都能追到规则号与依据。
`before_fragment == after_fragment` 的条目视为空操作，不应出现。

## 4. `result.fidelity_checklist[i]`

```json
{"target_id": "E01",
 "numbers": {"before": ["12"], "after": ["12"]},
 "citations": {"before": [], "after": []},
 "negations": {"before": 0, "after": 0},
 "claim_strength": "未改动（未引入删改力度副词或增删否定）",
 "status": "verified"}
```

`status ∈ {verified, unchanged, locked}`。

## 5. blocked

```json
{"status": "blocked",
 "reason": {"code": "missing_required_field", "detail": "...", "fields": ["targets[0].target_id"]},
 "result": {"replacements": [], "edits": [], "fidelity_checklist": [],
            "counts": {"replaced": 0, "no_change": 0, "total": 0}}}
```

blocked 时不得产出任何替换稿。
