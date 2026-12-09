# systematic-review-evidence v1.2.2 独立复跑包

本包是 #98203 评审后改进演示附件，不替代参评主件 v1.0.0。`submission/GITHUB_URL.txt` 仅指向 v1.0.0 原版仓库，不表示 v1.2.2 已发布；当前改进版以本地 ZIP 和复跑记录为准。详见 `VERSION_SCOPE.md`。

v1.2.2 在 v1.2.1 基础上增加效应方向与否定限定审查：复核者从完整引句独立记录方向，程序对比引句与正文，并以常见反向词和「未显著降低」等限定作保守兜底。

全部输入均为合成资料，不代表任何真实临床结论、官方固定案例结果或性能增益。

## 目录

- `submission/`：Skill 本体，Python 3.10+，运行脚本只用标准库；PDF 可选用现场 pdftotext/pypdf。
- `demo/`：合成语料、冻结协议、五套记录表与 18 个判定输入变体。
- `repro/gen_fixtures.py`：重新生成全部判定输入及准确哈希/定位。
- `repro/run_suite.py`：运行 21 个候选案例及旧接口，并逐项断言。

## 一键复跑

```sh
python3 repro/gen_fixtures.py
python3 repro/run_suite.py
```

成功时末尾输出 `"passed": true`，详细结果写入 `repro-results/suite-summary.json`。失败时退出码为 1，并列出具体案例和未满足断言。

如需同时记录 v1.0.0 基线：

```sh
python3 repro/run_suite.py --baseline /path/to/v1.0.0/scripts/synthesis.py
```

## 重点核对

| 案例 | v1.2.2 预期 |
|---|---|
| `direction_mismatch` | 引句降低、正文升高；独立方向复核不一致，转待复核 |
| `direction_reviewer_mislabeled` | 方向字段误填一致；降低/升高反向词兜底仍转待复核 |
| `negated_qualified` | 「未显著降低」含统计学不显著限定，转待复核 |
| `negation_reviewer_mislabeled` | 「未降低」且方向字段误填一致；否定限定兜底转待复核 |
| `quote_negation_reviewer_mislabeled` | 原句为「未降低」、正文为「降低」；引句侧否定兜底转待复核 |
| `support_text_mismatch` | 引句与 check 均为成人、正文写儿童；转待复核 |
| `numeric_statement_mismatch` | 引文为 30%、正文写成 90%；转待复核 |
| `unbound_claim_evidence` | 展示 evidence 与支持核对 evidence 不绑定；转待复核 |
| `gap_valid` | 有效研究空白进入成稿与证据矩阵 |
| `wrong_round_mislabeled` | 全文误标 abstract，仍报第一轮全文证据错误 |
| `study_basis_missing` | 不输出 included_studies；included_reports=2 |
| `exclusion_unclear` | title_excluded=0、title_exclusion_pending=1、closed=true |
| `legacy_normal` | 不加 `--support-check` 的旧调用仍通过 |

## 正常调用

```sh
python3 submission/scripts/synthesis.py prepare \
  --input demo/corpus --protocol demo/protocol.json --records demo/records.json \
  --out work/sources
python3 submission/scripts/synthesis.py assemble \
  --sources work/sources/sources.json --work demo/synthesis-normal.json \
  --systematic --support-check --out work/normal
```

`records.json` 的 `material_type` 在 prepare 时冻结。实质结论和研究空白须填写 support.check、绑定引文和 direction_review。方向由复核者读完整原句后独立记录；无效应方向的条目两边均填 not_applicable。

## 能力边界

程序检查记录存在性、来源与版本绑定、字段完整性、引句/check/正文/数值的字面一致性、已记录方向的一致性，以及已覆盖的反向词和否定限定。它不能证明语义充分或科研结论正确；未枚举的反义表达、复杂跨句推断、研究设计和统计方法仍需 Agent 或人工复核。direction_review 是可审计的复核记录，不是自动语义理解。
