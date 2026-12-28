# WORKLOG（challenge-95061011 多文档比较与整合）

## 本轮目标

按统一规范把已有 Skill 包补齐到可交付状态：补 README / WORKLOG / 拒绝码 / eval / selftest / pack / 清单，
把 SKILL.md 升到 2.0.0 并补失败态与自检段；入口脚本逻辑不动，只在缺口处补文件。

## 做了什么

| 动作 | 文件 | 说明 |
|-|-|-|
| 盘点 | `scripts/*.py`（9 个） | 确认入口为 `run_case.py`，输入 `/input`、输出 `/app/output`，无第三方依赖 |
| 实测行为 | 合成夹具 + 空目录 + 缺字段表 + 工作单缺文件 | 记录每条路径的 `status` 与 `limits`，作为拒绝码依据 |
| 新增 | `references/blocked-reasons.md` | 9 类失败态：`no_readable_document`、`target_fields_missing`、`workorder_document_missing`、`document_unreadable`、`field_not_reported`、`case_json_unparsable`、`case_json_missing`、`contract_field_missing`、`audit_errors` |
| 改写 | `references/output-contract.md` | 改成规范要求的四列表 + 末尾「以下字段未经官方样例确认」 |
| 新增 | `eval/rubric.json`、`eval/metrics.py` | 9 条可机检项；`metrics.py` 独立重算，不 import 被测脚本，全过退出 0 |
| 新增 | `examples/selftest.py` | 合成两篇文档，正例断言契约/文档/矩阵/锚点/逐字引文/CSV 一致，负例 2 个断言被拒 |
| 新增 | `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt` | 打包、自检清单、三分 README |
| 修改 | `SKILL.md` | 版本 1.3.0 → 2.0.0；补「异常处理与失败态」判定表、「自查与复算」、「能力边界」 |

## 为什么这样改

- **先跑再写**：所有拒绝码都来自实际运行输出（例如空目录 run_case 打印
  `no readable document in <dir> (documents=0 …)`，缺字段表时 `fields.meta.error='target fields not found'`），
  不是按设想编的。
- **不动入口**：入口 5.7k 行里已有抽取/比较/复核逻辑，本轮只在外围补契约、复算与自测，
  避免引入回归。
- **失败态用 status 而非退出码**：入口对已处理路径一律退出 0（防止 Harness 崩掉），
  因此拒绝判定落在 `status=failed/partial` 与 `limits`，并在 `blocked-reasons.md` 写清这个约定。

## 本轮实测

| 步骤 | 命令 | 结果 |
|-|-|-|
| 语法 | `python3 -m py_compile scripts/*.py eval/metrics.py examples/selftest.py` | 通过 |
| 自测 | `python3 examples/selftest.py` | 24 项断言，0 项失败（正例 partial；负例 failed / partial 各 1） |
| 复算 | `python3 eval/metrics.py --out examples/_out/positive --case <合成夹具>` | 10/10 通过 |
| 打包 | `python3 scripts/pack.py` | 见 `dist/*.manifest.json` 的 `pass` |

## 已知缺口

- `limits` 在个别分支落成对象（来自 `contract_map` 兜底），契约要求 string 时需统一，本轮未改。
- 工作单缺失时只抽主文档，跨篇对照不成立，已在 README「未验证」第 4 条写明。

## 本轮可复核迭代（2.0.5）

跨文档比较的研究身份、单位/指标上下文与多文档语义绑定不足。

已新增 3 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/study_identity_test.py --skill-dir ../../baselines/challenge-95061011 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-95061011/study_identity_test/baseline
python3 examples/study_identity_test.py
python3 examples/semantic_test.py --skill-dir ../../baselines/challenge-95061011 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-95061011/semantic_test/baseline
python3 examples/semantic_test.py
python3 examples/docset_review_test.py
python3 examples/selftest.py
```

