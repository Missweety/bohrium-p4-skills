# 复用 / 新写 / 未验证

## 复用

- 目录布局、`SKILL.md` 章节骨架、`eval/metrics.py` 的加权复算写法、`examples/selftest.py`
  的“真实子进程 + 正负例断言”结构，沿用本仓库 `challenge-c429b75d/submission` 的既有约定。

## 新写

- `scripts/main.py`：分句、D01—D06 规则表、研究记录关键词回查（支持则整句保护）、
  数字保护、D05 重复出现计数、删除后标点清理、段落状态机（edited/unchanged/removed/locked），
  以及 `revised.md` 输出，均为本题新写。
- `references/output-contract.md`：`text` / `paragraphs` / `edits` / `protected` 字段契约。
- `eval/rubric.json`：R1 40 / R2 30 / R3 20 / R4 10 到可机检检查点的映射（含两条 hard_fail）。
- 三个夹具：自编合成讨论段与虚构研究记录，非固定案例材料，不含正式答案。

## 未验证

- **“是否属冗余设防”的语义判断未验证**：脚本用“研究记录关键词是否出现在句中”做支持判定，
  这是一种可解释的近似；记录里没写、但事实上成立的限制，会被当成冗余删掉，需人工复核
  `result.edits` 后再定稿。
- **固定案例效果未验证**：未在 C01—C03 上做准确率统计，也未与基线做 A/B 对照；
  本包只证明规则可运行、依据可回查、边界不被越过。
- **D05 首次出现只保留不删**：为避免误删真实“尚待验证”，首次出现一律保留并记入
  `uncertainties`，因此对“反复削弱”的处理偏保守。
