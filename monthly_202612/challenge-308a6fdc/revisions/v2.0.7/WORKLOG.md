# WORKLOG（challenge-308a6fdc 学术论文写作）

## 2026-12-14 v2.0.6 论断与研究身份复核

以 v2.0.5 ZIP 为基线，同输入完整链路从 6/17 提升为 17/17。新增显式上下文锚点、限定语/方向/因果检查、
事实卡单位核对、冲突登记和同研究多报告身份检查。修复回归中发现的 CSV 表头单位与旧式未解析定位误报。
原 31 项断言、16 项数值案例、12 项单位案例均通过。测试为合成输入，不代表官方分数；复杂语义仍需人工复核。
逐例结果可运行 python3 examples/semantic_test.py 生成。


## 本轮目标

按统一规范把已有 Skill 包补齐到可交付状态：补 README / WORKLOG / 拒绝码 / eval / selftest / pack / 清单，
把 SKILL.md 从 1.1.0 升到 2.0.0；链路逻辑只在实测发现缺陷处做最小修复。

## 做了什么

| 动作 | 文件 | 说明 |
| --- | --- | --- |
| 盘点 | `scripts/kernel.py`、`scripts/section_audit.py` | 入口是子命令式（init/index/build/verify/emit/check），仅标准库 |
| 实测行为 | 合成材料全链 + 缺 case.json + 零材料 + 编造数值 | 记录每一步的退出码、`verdict` 与原因措辞 |
| 修复 | `scripts/kernel.py` `cmd_emit` | 契约字段 `artifact_path` 被契约循环先补成 `None`，导致 `emit` 退 1、`check` FAIL。改为在循环前就位 `artifact_path`/`artifact_format` |
| 修复 | `scripts/kernel.py` `cmd_index` | 零文件时旧逻辑仍返回 0（`roots` 回落到 case 目录所以非空）。改为 `items` 为空即写 `evidence.json{status:blocked}` 并退出 1 |
| 新增 | `references/blocked-reasons.md` | 10 类拒绝/降级原因（缺案例、不能解析、零材料、不可读、编造数字、引用未解析、事实卡损坏、契约字段缺失、审计失败、质量问题只告警） |
| 改写 | `references/output-contract.md` | 改成「产物 \| 是否必需 \| 字段 \| 生成条件」四列表 + 末尾「以下字段未经官方样例确认」 |
| 新增 | `eval/rubric.json`、`eval/metrics.py` | 9 条可机检项；数值可追溯性、正文数值绑定、审计一致性均独立重算 |
| 新增 | `examples/selftest.py` | 合成材料 + 合成 draft；正例跑完整 7 步链路，3 个负例分别覆盖缺案例、零材料、编造数值；31 项断言 |
| 新增 | `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt` | 打包核对、14 项自检清单、三分 README |
| 修改 | `SKILL.md` | 版本 1.1.0 → 2.0.0；补「失败态」判定表与「自检」段 |

## 为什么这样改

- **修的是链路而不是夹具**：`artifact_path` 为空是契约填充顺序的真缺陷（任何契约里点名
  `artifact_path` 的题都会踩到），若不修，正例永远拿不到 rc=0；零材料返回 0 会把空语料
  伪装成成功，属于诚实性问题。两处都改在入口，而不是让断言绕开。
- **拒绝码来自实跑**：缺 case.json 时 `contract.json` 写 `{"status":"blocked","missing":"case.json not found"}`、
  `init` 退 1；零材料时 `index` 打印 `blocked: no material files found` 并退 1；
  编造 `77.7 %` 时 `verify` 给 `verdict=review, unsupported_numbers=["77.7 %"]`、
  `section_audit` 判 `fail` 并写 `numbers not traceable to source_map/corpus`。
- **fail 只给证据造假**：章节偏短、缺声明、题注不全只记 warning（`verdict=review`），
  避免把排版问题误判成造假；这条边界写进了 `blocked-reasons.md`。
- **不把本机路径写进交付目录**：selftest 的 work 目录放在临时目录，因为 `audit.json` 会记录
  draft 的绝对路径；输出目录的日志另外做路径替换。

## 本轮实际跑过的命令

```bash
python3 -m py_compile scripts/*.py eval/metrics.py examples/selftest.py
python3 examples/selftest.py       # 31 项断言，0 项失败
python3 eval/metrics.py --out examples/_out/positive --work <临时 work>   # 9/9 通过
python3 scripts/pack.py
```

## 本轮可复核迭代（2.0.6）

论断证据的主体、指标、条件、否定、方向与多证据 facet 检查不足。

已新增 1 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/semantic_test.py --skill-dir ../../baselines/challenge-308a6fdc --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-308a6fdc/semantic_test/baseline
python3 examples/semantic_test.py
python3 examples/selftest.py
```

