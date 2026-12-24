# WORKLOG

## 2026-12-04 · v2.0.0

目标：把包补齐成统一规范的可复核交付，同时不改动既有入口逻辑。

改了什么、为什么：

1. **`SKILL.md` 补契约层**：frontmatter 加 `version: 2.0.0`；新增“触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检”七段。原因：规范要求评审能只看 SKILL.md 就知道怎么调、输出什么、失败怎么判。原有“核验次序”“验收”“执行与交付”全部保留。
2. **新增 `examples/selftest.py`**：真实调用 `audit.py` 的 `prepare`/`render`/`selfcheck`，1 正例 + 2 负例，共 30 项断言。正例目录由 selftest 生成 `run.log`、`journal.jsonl`、`result_snapshot.sha`（不改入口脚本）。原因：此前只有人工 SMOKE，没有可复跑断言；负例缺位会让“拒绝路径”永远没被验证过。
3. **新增 `examples/fixtures/case/`**：三份合成夹具，文件内明确标注“合成/示意/非真实论文”。原因：包内原本没有夹具，selftest 无法自包含运行。
4. **新增 `eval/rubric.json` + `eval/metrics.py`**：10 条检查独立复算（状态、契约字段、case_id 一致、枚举、证据源绑定、双侧证据、facet 覆盖、快照哈希、无残留自动候选）。原因：把“看起来对”换成“可逐条定位到文件与字段”。
5. **新增 `references/blocked-reasons.md`**：22 个拒绝码。原因：原 SKILL 只散落提到 `failed`/`partial`，没有可核对的码表。
6. **`references/output-contract.md` 补产物清单表 + 未确认项**：明确每个产物谁看、什么时候生成，并列出 6 条未对齐项。原因：规范要求不许假装已对齐平台。
7. **新增 `templates/checklist.json`**：14 项交付前自检。
8. **新增 `scripts/pack.py`**：zip + sha256 + 文件数/单文件/总量核对（上限 50 / 500KB / 2MB），输出到包外 `dist/`。
9. **新增 `README.md`**：复用 / 新写 / 未验证三部分，未验证逐条列出。

未改动：`scripts/audit.py`、`SMOKE.md`、`references/example-output.md` 内容原样保留。

本轮实跑结果（本机，非官方评测）：`selftest.py` 30/30 断言通过；`eval/metrics.py` 9/9 检查通过；`pack.py` 资源上限核对通过，具体数字见 `dist/` 下 manifest。

## 本轮可复核迭代（2.0.2）

not significant/不显著被当成显著性自述，产生伪统计矛盾候选。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-cbe96f01 python3 examples/negated_significance_test.py
python3 examples/negated_significance_test.py
python3 examples/selftest.py
```


## 本轮可复核迭代（2.0.3）

对照公开同类仓库（henrypoter/bohrium-skills 的 cbe96f01- v3.1：gain 对照与 gain_fabricated 校验）补强：

- 新增 `scripts/gain_tool.py`：compare（findings 集合差 + gold 命中率/精确率/召回率/误报率，无 gold 为 null）、
  inject（写入 gain 块与命令）、verify（重算比对，篡改报 gain_fabricated）。
- 新增 `examples/gain_test.py`（8 项检查）。

范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。证据性质：本地合成对照与原始回归，不是官方成绩。

复现命令：

```bash
python3 examples/gain_test.py
python3 examples/negated_significance_test.py
python3 examples/selftest.py
```
