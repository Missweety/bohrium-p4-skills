# 拒绝码与措辞

本包有三处拒绝落点：

- `audit.py prepare`：写 `preparation.json`（`status=failed`）与 `evidence.json.unreadable`，退出码 0（入口固定 0，拒绝状态写在文件里）。
- `audit.py render`：拒绝项写 `validation.rejected`，整体降为 `status=partial`；只有 `status=failed` 时才退出码 1。
- `check_statistics.py`：出现无法解析的行即退出码 1。

| code | 触发条件 | detail 必须包含什么 |
|---|---|---|
| `input_missing` | `--input` 目录不存在或为空 | 实际路径 + “无可读材料”；`status=failed` |
| `input_no_readable_material` | 素材全部解析失败 | `unreadable[].source_id` 与 `reason`；`uncertainty` 写 `Scientific review is pending` |
| `material_unreadable` | PDF 抽取失败 / 缺 `pdftotext` / DOCX 损坏 | 异常类型与原文，不得用摘要顶替 |
| `case_json_missing` | 材料目录无 `case.json` | 说明 `case_id` 不可知，不得猜 |
| `case_id_mismatch` | `review.case_id != evidence.case_id` | 两侧取值 |
| `source_changed` | 素材被改写或删除 | `source changed or disappeared: <source_id>` |
| `quote_too_short` | 证据 `quote` 空白归一后 < 12 字符 | 实际字符数；单词碎片不算证据 |
| `quote_not_in_source` | `quote` 不是所引段落原文 | finding id + `source_id/locator` + `quote is absent from the cited source paragraph` |
| `evidence_locator_unknown` | `(source_id, locator)` 不在 evidence.json | 实际键值 |
| `evidence_sha_mismatch` | `sha256` 与索引不一致 | 两侧哈希前缀 |
| `evidence_missing_items` | finding / checked facet 的 `evidence` 为空 | `no evidence` |
| `finding_field_missing` | 缺 `facet/judgment/severity/basis/action/evidence` | 缺哪个键 |
| `finding_id_invalid` | id 缺失或重复 | 重复的 id |
| `unknown_facet` | `facet` 不在六面内 | 实际值 + 允许集合 |
| `unknown_judgment` | `judgment` 不在 7 值内 | 实际值 + 允许集合 |
| `unknown_severity` | `severity` 不在三档内 | 实际值 |
| `one_sided_citation_evidence` | 支持类结论只有一侧来源 | 现有 source_id 列表 |
| `unresolved_facet_without_reason` | facet 为 `not_checked`/`unable_to_determine` 但没写 `reason` | facet 名 |
| `duplicate_facet_check` | 同一 facet 出现两条记录 | facet 名 |
| `invalid_row` | `check_statistics` 输入某行不是对象 | 行 id（缺失则 null） |
| `invalid_arms` | `arms` 不是数组 | 行 id；其余行继续检查，不整批失败 |
| `invalid_group_summary` | 某组 `n<2` 或 `sd` 非有限数 | 行 id |
| `invalid_ci` | `ci` 不是长度 2 的数值对 | 行 id |
| `p_out_of_range` | `p` 不在 [0,1] | 实际值 |
| `matched_p_ci_disagreement_candidate` | 可比口径下 p 与 CI 结论相反 | 行 id + 提示“需对照原文确认” |

## 措辞要求

- 引用 `detail` 原文，不写“统计方法不当”这类无定位结论。
- 明确区分“作者没报告”（`evidence_gap`）与“作者做错了”（`confirmed_error`）。
- 拒绝后要写清哪一步没做（如“配对分析未执行”），并给出可执行下一步。
- 不得在拒绝后用相邻案例的结果顶替。

## 退出码

| 退出码 | 含义 |
|---|---|
| 0 | `prepare` 完成（`partial`/`failed` 均写文件）；`render` 未整体失败；`check_statistics` 无无效行 |
| 1 | `render` 整体 `failed`，或 `check_statistics` 存在 `invalid_row`/`invalid_arms`，或输入解析失败 |
