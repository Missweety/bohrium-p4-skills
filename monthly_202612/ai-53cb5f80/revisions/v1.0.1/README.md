# 复用 / 新写 / 未验证

## 复用（沿用既有做法，未改语义）

- 提交目录布局（`SKILL.md` / `scripts/` / `references/` / `eval/` / `examples/`）沿用本仓库
  `monthly_202612/challenge-c429b75d/submission` 的既有约定。
- `eval/metrics.py` 的“逐项 PASS/FAIL + 加权复算 + 非零退出”结构沿用同一套写法。
- `examples/selftest.py` 的“真实子进程执行 + 正例断言 + 负例断言拒绝”结构同上，未使用 mock。

## 新写

- `scripts/main.py`：形式特征表（F01—F10）+ 语境保护表（G01—G06）的全部规则、判定顺序、
  blocked 分支、`result.json` 组装，均为本题新写。
- `references/output-contract.md`：`judgments` / `evidence` / `boundary` 字段契约（本题新增）。
- `eval/rubric.json`：题面 R1 50 / R2 25 / R3 15 / R4 10 到可机检检查点的映射。
- `examples/positive`、`examples/negative_missing_field`、`examples/negative_anchor_mismatch`
  三个夹具：自编合成句子，非固定案例材料，不含任何正式答案。

## 未验证

- **语义正确性未验证**：某候选“究竟该改不该改”需要冻结锚点或人工复核；本包只保证
  逐项给出判断、依据可回查、保护规则不被越过，不宣称判断与官方锚点一致。
- **真实 Word 解析未验证**：入口接收结构化 JSON；DOCX 高亮锚点抽取需上游脚本提供，本包未实现
  `python-docx` 依赖（受“仅标准库”约束）。
- **规则覆盖面未验证**：F/G 表基于题面描述与常见学术句式归纳，未在 C01—C03 固定案例上做过
  准确率统计；未命中特征的候选会被保守保留并记入 `uncertainties`。
