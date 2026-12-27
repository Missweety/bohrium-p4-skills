# Worklog

## Round 3 — 补验证层与契约入口（v2.0.0）

目标：保留既有落库管线不动，把"能被别人复跑、能被机检、失败能定位"这条链补齐。

### 改了什么

1. `SKILL.md`：版本升到 2.0.0；补「触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检」七段。
2. 新增 `examples/selftest.py`：现场合成材料库（字节重复 + 同名变体 + 伴随元数据表），
   真实调用 `scripts/run_case.py`；1 正例 18 项断言 + 2 负例各 3 项断言。
3. 新增 `eval/metrics.py` + `eval/rubric.json`：16 项独立复算（重算哈希、集合比对、逐行解析日志）。
4. 新增 `references/blocked-reasons.md`：9 个拒绝码、触发条件、`limits` 必须写什么、可观测证据。
5. 新增 `templates/checklist.json`（14 项）、`scripts/pack.py`、`README.md`、`GITHUB_URL.txt`。
6. `references/output-contract.md`：补「产物清单（谁看哪个字段）」与「以下字段未经官方样例确认」六条。

### 为什么

- 题面为人工评审、无自动分：可复核性比多写文档更能影响判断；
- 入口原本只写 `result.json`，缺少"跑一遍就知道对不对"的最小证据，因此把自测与复算做成一等产物；
- 管线里的两处真实缺陷（`metadata[].dest` 与 `library[].dest` 不同名、`exact_duplicate` 组永不生成）
  不擅自改脚本，改为在契约文档与 README 里如实登记。

### 实测结果

- `python3 examples/selftest.py` → 24 项断言，0 失败（正例 `status=ok`，library 5 行 / 磁盘 4 文件 + 1 副本链接）。
- `python3 eval/metrics.py` → 16/16 通过。
- 负例：`case.json` 缺失 → `case_missing_or_unparsable`；`materials` 缺失 → `materials_missing_or_empty`，
  两者都 `status=blocked` 且未生成 `library/`。

### 未解决

见 README「未验证」八条；核心仍是缺一份平台真实输入与一份官方 `result.json` 样例。

## Round 2 — v1.1.0（既有）

修复超长文件名落库时进程内随机 hash 导致重跑漂移；`status=ok` 要求 `checks.metrics` 全 true；
`library_inside_output` 改为校验目标库不落在源目录内。

## Round 1 — v1.0.0（既有）

内容清点、可验证落库、版本与异常边界三件套。

## 本轮可复核迭代（2.0.3）

元数据侧车按同名文件名抢先匹配，跨目录 DOI/题名可能错绑。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-2bfd9194 python3 examples/sidecar_identity_test.py
python3 examples/sidecar_identity_test.py
python3 examples/selftest.py
```


## 本轮可复核迭代（2.0.4）

对照公开同类仓库（henrypoter/bohrium-skills 的 2bfd9194-：duplicate_of 双向核验、版本链一致性、gain 命令）补强：

- `scripts/verify_library.py`：新增 `duplicate_links_valid`（duplicate_of 悬空、同 dest 别名合法性、指向异内容、显式循环）
  与 `version_chain_valid`（supersedes 悬空、同内容、循环、成员不在 manifest）；新增 `--versions` 参数。
- `scripts/run_case.py`：向 verify_library 传递 `versions.json`。
- 新增 `scripts/gain_tool.py`（measure/compare/inject）：manifest/校验/元数据填充率等机械指标，
  仅同 case_id + 同 input_fingerprint 才比较，支持 claim 一致性校验。
- 新增 `examples/consistency_gain_test.py`（12 项检查）。

范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。证据性质：本地合成对照与原始回归，不是官方成绩。

复现命令：

```bash
python3 examples/consistency_gain_test.py
python3 examples/sidecar_identity_test.py
python3 examples/selftest.py
```
