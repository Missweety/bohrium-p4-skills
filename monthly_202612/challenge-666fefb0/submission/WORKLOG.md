# Worklog

## Round 4 — 补验证层与契约入口（v2.0.0）

目标：不动既有 `library.py`，把"能跑、能机检、失败能定位"这条链补成可复核的证据。

### 改了什么

1. `SKILL.md`：版本统一为 2.0.0；补「触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检」七段。
2. 新增 `examples/selftest.py`：合成 3 文件文献库（含一对字节重复），按 inventory → validate-plan
   → apply → dupes → search → report → check 真实执行；2 个负例（坏计划、严格模式拒绝）。
3. 新增 `eval/metrics.py` + `eval/rubric.json`：13 项独立复算。
4. 新增 `references/blocked-reasons.md`：15 个码，区分脚本自带字段与依证据归类的码。
5. 新增 `templates/checklist.json`、`scripts/pack.py`、`README.md`；`GITHUB_URL.txt` 按规范只留仓库地址。
6. `references/output-contract.md`：补「产物清单」与「以下字段未经官方样例确认」两节。
7. `eval/metrics.py` 明确忽略 `.library-cache/`（内部文本缓存，不属于落库内容）。

### 为什么

- 题面为人工评审、无自动分：把"哪些数是多少、从哪个文件来的"写进可复算脚本，比扩写文档更有用。
- `report` 对未识别契约字段（如 `coverage`）会写 `null` 并把 `status` 降为 `partial`：这是真实行为，
  因此自测正例特意用可映射字段集，避免把"契约写错导致的 partial"误当成流程失败。
- 7 个子命令缺一条就断链，所以自测覆盖全部七步，且每步都断言具体字段。

### 实测结果

- `python3 examples/selftest.py` → 23 项断言，0 失败。
- `python3 eval/metrics.py` → 13/13 通过。
- 负例：坏计划 `validate-plan` 退出 1 且 `errors[0].code=source_missing`；`apply` 严格模式输出
  `plan validation failed`，退出 1，`library/` 为空。

### 未解决

见 README「未验证」七条；核心仍是缺真实 PDF/表格材料与官方 `result.json` 样例。

## Round 3 — v2.1.0（既有）

契约字段扩展（`bibliography` 模型）、DOI 整体检索、检索判定阈值、`check --case` 默认校验契约、
string 字段类型兜底。

## Round 2 / Round 1（既有）

多子命令拆分、部分失败处理、幂等与回滚、PDF/编码探测。
