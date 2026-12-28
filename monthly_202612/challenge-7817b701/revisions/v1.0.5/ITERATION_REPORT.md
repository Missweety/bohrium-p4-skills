# 迭代复核报告：challenge-7817b701

- 原版本：`1.0.3`；候选版本：`1.0.4`。
- 缺陷：请求里的文件名会参与意图匹配（`清稿_v2.txt` 命中“清稿”、`初稿.txt` 命中“初稿”）；中文文件名 token 只匹配到 `_v2.txt` 导致 unknown_document；缺交付后的零污染/数字/范围审计。
- 范围：本次验证在隔离副本中完成，保留历史版本。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 修改

- `scripts/check_revision.py`：`find_file_spans` / `mask_filenames`（已知文档名 + ASCII 文件名），意图/范围匹配用剥离后的文本；`evidence_quote` 取原请求。
- 新增 `scripts/audit_output.py`（包装/围栏/JSON 外壳、verbatim、数字、first_sentence 范围）。
- 新增 `examples/output_purity_test.py`：15 项本地检查。

## 新增探针

- `examples/output_purity_test.py`：candidate 15/15；baseline（1.0.3）文件名参与意图匹配且无 audit_output。

## 原始回归

- `python3 examples/selftest.py`：3/3 通过。
- `python3 examples/negation_scope_test.py`：6/6。

## 公开方法参考

- quetzal-china/bohr-w04-boundary-routing：文件名剥离、零污染交付闸、澄清提问豁免数字白名单。

## 残余边界

规则式为标准库实现；不能据此宣称正式评测成绩。
