# 工作记录

## 本轮可复核迭代（1.0.3）

否定修订意图被当成执行意图，普通名词“结果”可能误触发章节范围。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-7817b701 python3 examples/negation_scope_test.py
python3 examples/negation_scope_test.py
python3 examples/selftest.py
```


## 本轮可复核迭代（1.0.4）

对照公开同类仓库（quetzal-china/bohr-w04-boundary-routing 的零污染交付闸 + 文件名剥离 / 槽位隔离思路）补强：

- `scripts/check_revision.py`：新增 `find_file_spans` / `mask_filenames`，在意图与范围匹配前把已知文档名与
  ASCII 文件名替换为等长空格（避免 `清稿_v2.txt`、`初稿.txt` 误触发 I04/I05）；`evidence_quote` 仍取原请求；
  统一中英文文件名 token 识别（修复中文文件名只匹配到 `_v2.txt` 的缺陷）。
- 新增 `scripts/audit_output.py`：零污染交付闸（包装/代码围栏/JSON 外壳、照录逐字、数字溯源、first_sentence 范围）。
- 新增 `examples/output_purity_test.py`（15 项检查）。

范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。证据性质：本地合成对照与原始回归，不是官方成绩。

复现命令：

```bash
python3 examples/output_purity_test.py
python3 examples/negation_scope_test.py
python3 examples/selftest.py
```
