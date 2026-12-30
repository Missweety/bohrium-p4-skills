# WORKLOG（challenge-da62e8d4 论文复现与方法验证）

## 本轮目标

按统一规范把已有 Skill 包补齐到可交付状态：补 README / WORKLOG / 拒绝码 / eval / selftest / pack / 清单，
把 SKILL.md 升到 2.0.0 并补失败态与自检段；入口脚本逻辑基本不动，只在实测发现误判处做最小修正。

## 做了什么

| 动作 | 文件 | 说明 |
| --- | --- | --- |
| 盘点 | `scripts/*.py`（5 个） | 入口 `run_case.py`，默认 `/input`、`/app/output`、`/app/work`，仅标准库 |
| 实测行为 | 合成论文 + 空目录 + 纯叙述材料 | 记录每条路径的 `status`、`limits` 原文，作为拒绝码依据 |
| 修正 | `scripts/repro_plan.py` | `from 12.5 % to 9.8 %` 里的 12.5% 被误当成"报告的变化幅度"，判成 `inconsistent` 并污染 conflicts。改为：落在 from-to 区间内的百分数不算变化幅度；只给前后值不给幅度时输出 `verdict=not_checkable` + `reason`，不做对照 |
| 新增 | `references/blocked-reasons.md` | 8 类失败态：`no_readable_material`、`no_checkable_claim`、`dependency_missing`、`recomputation_conflict`、`not_checkable_claim`、`case_json_unparsable`、`audit_errors`、`runner_exception` |
| 改写 | `references/output-contract.md` | 改成「产物 \| 是否必需 \| 字段 \| 生成条件」四列表 + 末尾「以下字段未经官方样例确认」 |
| 新增 | `eval/rubric.json`、`eval/metrics.py` | 9 条可机检项；`metrics.py` 用数值积分重算 t 尾概率、erfc 重算 z、按定义算百分比，不 import 被测脚本；全过退出 0 |
| 新增 | `examples/selftest.py` | 合成论文夹具：正例断言契约/claims/复算/计划/证据/审计/报告，负例 2 个断言被拒；共 32 项断言 |
| 新增 | `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt` | 打包核对、14 项自检清单、三分 README |
| 修改 | `SKILL.md` | 版本补 `2.0.0`；补「失败态」判定表与「自检」段（selftest + metrics） |

## 为什么这样改

- **先跑再写**：拒绝码来自实际输出，例如空目录时 `answer` 为「未能读取任何论文材料（可读文件 0 个）」、
  `limits` 为「输入目录没有可读的论文材料（materials=0, paragraphs=0）」；纯叙述材料时
  `summary.not_reproducible=1`。断言直接锚这些措辞。
- **修误判而不是绕开**：最初夹具里 `from 12.5 % to 9.8 %` 被判 `recomputed_inconsistent` 并进 conflicts，
  属于把"前后值"当"变化幅度"的真误判；若只改夹具不改代码，等于把缺陷藏起来，因此改的是复算逻辑本身。
- **失败态用 status 而非退出码**：入口对已处理路径一律退出 0（避免评测 Harness 因崩溃拿零分），
  因此"被拒绝"落在 `status=blocked/partial/failed` 与原因文本上，`blocked-reasons.md` 写清了这一约定。
- **独立复算**：`metrics.py` 不复用 `stats_check.py` 的不完全 Beta，而用换元 + Simpson 积分重算 t 尾概率，
  两条独立实现互证，避免"自己对自己的答案"。

## 本轮实际跑过的命令

```bash
python3 -m py_compile scripts/*.py
python3 examples/selftest.py       # 32 项断言，0 项失败
python3 eval/metrics.py --out examples/_out/positive --case <合成输入>   # 9/9 通过
python3 scripts/pack.py
```

## 本轮可复核迭代（2.0.2）

复现计算中的 CI 上下文与区间方法绑定检查不足。

已新增 1 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/ci_context_test.py --skill-dir ../../baselines/challenge-da62e8d4 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-da62e8d4/ci_context_test/baseline
python3 examples/ci_context_test.py
python3 examples/selftest.py
```

