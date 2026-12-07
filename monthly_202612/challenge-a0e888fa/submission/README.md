# README

题目：科研数据清洗与处理（`challenge-a0e888fa`，2026-12 玻尔月赛）。
本包只交 Skill 与运行脚本，不含预制答案：`cleaned.csv` / `dq_report.md` / `result.json` 必须由平台运行时读取真实数据生成。

版本：v2.0.0。

## 怎么跑

```bash
python3 scripts/kernel.py init --case /input/case.json --out work
python3 scripts/kernel.py index --materials /input --out work
python3 scripts/data_profile.py --input /input/<data>.csv --out work
python3 scripts/clean_pipeline.py --input /input/<data>.csv --out work --key sample_id --rules work/cleaning_rules.json
python3 scripts/flag_outliers.py --input work/cleaned.csv --out work --rules work/cleaning_rules.json
python3 scripts/make_dq_report.py --input /input/<data>.csv --out work
cp work/cleaned.csv work/rules_table.csv work/change_log.csv work/dq_report.md work/snapshot.json work/cleaned_unflagged.csv /app/output/
python3 scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output
python3 scripts/kernel.py check --out /app/output --contract work/contract.json

python3 examples/selftest.py     # 1 正例全链路 + 2 负例
python3 eval/metrics.py          # 独立复算正例产物，全过退出码 0
python3 scripts/pack.py          # 打包 + sha256 + 资源上限核对
```

依赖：Python 3.9+，仅标准库（无 pandas/numpy 也能跑）。不联网、无硬编码路径。

## 复用

- `scripts/kernel.py`、`data_profile.py`、`clean_pipeline.py`、`flag_outliers.py`、`make_dq_report.py`：v2.0.0 前既有，本轮一行逻辑未改。
- `references/cleaning-rulebook.md`：原有字段级规则模板与反例保留。
- `references/output-contract.md`：原有字段表保留，本轮补产物表与未确认项。

## 新写

- `examples/fixtures/`：**合成**夹具——`case/data.csv`（10 行 5 列，含 `-999`、`NA`、重复主键 `s1`、超物理上限 210，全部虚构数值）、`case/case.json`（带 `output_contract`）、`cleaning_rules.json`（主键 `sample_id`、物理上限 100）。
- `examples/selftest.py`：32 项断言，按 SKILL 文档顺序真实跑通 8 个步骤 + `emit`/`check`；负例为“空表 → `empty_table`”与“门禁缺产物 → `artifact_missing`”。正例目录由 selftest 生成 `run.log`、`journal.jsonl`、`result_snapshot.sha`。
- `eval/rubric.json` + `eval/metrics.py`：13 条检查，自行重算行数守恒、缺失数、异常标记数、规则覆盖、报告数字与两处哈希，不 import 被测脚本。
- `references/blocked-reasons.md`：14 个拒绝码。
- `templates/checklist.json`、`scripts/pack.py`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt`。

## 未验证（不要当成已成立）

1. **未在官方案例上运行**：夹具为 10 行合成表；真实仪器导出宽表、多表转录、几十列缺失未验证。
2. **数据字典口径未知**：单位列名、缺失标记集合、物理上下限的真实字段名未与官方对齐。
3. **`output_contract` 包装层未穷尽**：已兼容裸列表/`fields`/`required`。
4. **`status` 枚举未与平台对齐**：本包用 `ok`/`partial`/`blocked`，也接受 `success`/`refused`。
5. **`metrics.checks` 是否被平台采信未确认**。
6. **多表合并/主外键对齐未实现**：题面若要求跨表，需要 Agent 另写代码。
7. **编码回退只测了 UTF-8**：GB18030 与乱码列的实测未覆盖。
8. **超预算降级路径未实测**（900s/64 请求）。
