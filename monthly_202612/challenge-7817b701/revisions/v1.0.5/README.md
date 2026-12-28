# 复用 / 新写 / 未验证

## 复用

- 目录布局、`SKILL.md` 章节骨架、`eval/metrics.py` 的加权复算、`examples/selftest.py`
  的“真实子进程 + 正负例断言”结构，沿用本仓库 `challenge-c429b75d/submission` 的既有约定。
- 多轮 `turns` 的输入组织方式参考题面 C03 的四轮结构（T01 复合 / T02 澄清 / T03 忠实翻译 /
  T04 版本切换），并补两轮以覆盖“清稿→原样摘录”的跨轮拦截。

## 新写

- `scripts/check_revision.py`：I01—I05 意图规则表、复合任务拆分、对象/版本解析
  （别名、family、最初 vs 刚发来）、范围识别、未知文档检测、跨轮 carry-over 拦截，均为新写。
- `references/output-contract.md`：`turns[].actions` / `guard` / `summary` 字段契约。
- `eval/rubric.json`：R1 40 / R2 30 / R3 20 / R4 10 到可机检检查点的映射（含两条 hard_fail）。
- 三个夹具：6 轮正例 + 缺 request + 未知文档，均为自编合成请求，非固定案例原文。

## 未验证

- **真实对话的多轮历史未验证**：夹具是“给定文档 + 逐轮请求”的静态输入；真实会话里的
  省略指代（“那份”“上一版”）超出规则覆盖，会落入 `clarify` 而不是被正确解析。
- **判定与官方锚点的一致性未验证**：未在 C01—C03 上做动作槽比对；本包只保证动作枚举、
  对象/版本、范围与依据可回查，不宣称与冻结锚点一致。
- **不产出译文/改稿正文**：本包只做边界判定与交付规划；正文质量由后续执行步骤决定。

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

对照公开同类仓库（quetzal-china/bohr-w04-boundary-routing）补：

- 文件名剥离：已知文档名与文件名在意图匹配前替换为空格，避免文件名里的“清稿/初稿”触发错误动作。
- `scripts/audit_output.py`：零污染交付闸（包装拦截、照录逐字、数字溯源、first_sentence 范围）。
- 新增 `examples/output_purity_test.py`（15 项本地检查，非官方评分）。

```bash
python3 examples/output_purity_test.py
python3 examples/negation_scope_test.py
python3 examples/selftest.py
```
