# WORKLOG（product-arena-07-865de7e4 LaTeX 写作与编译）

## 本轮目标

按统一规范把已有 Skill 包补齐到可交付状态：补 README / WORKLOG / 拒绝码 / eval / selftest / pack / 清单，
把 SKILL.md 从 1.2.0 升到 2.0.0；链路逻辑只在实测暴露的缺陷处做最小修复。

## 做了什么

| 动作 | 文件 | 说明 |
| --- | --- | --- |
| 盘点 | `kernel.py` / `tex_lint.py` / `build_tex.py` | 入口是子命令式，仅标准库；编译依赖本机 TeX 引擎 |
| 环境确认 | `which pdflatex xelatex lualatex latexmk tectonic` | 全部缺失，因此正例只能走"如实降级"路径 |
| 实测行为 | 合成 .tex 项目 + 坏源码 + 手写假 ok | 记录 lint/build/check 三条路径的退出码与措辞 |
| 修复 | `kernel.py` `emit`/`check` | 新增 `_contract_names()`，`{"fields":[...]}` 契约不再被写成一个名为 `fields` 的键；`emit` 缺字段时退 1 |
| 修复 | `kernel.py` `check` | `uncertainty`/`changes` 允许空数组（合法结论），`source_map` 仍要求非空 |
| 新增 | `references/blocked-reasons.md` | 10 类拒绝/降级原因，含 `engine_unavailable`、`fake_compiled` |
| 改写 | `references/output-contract.md` | 改成「产物 \| 是否必需 \| 字段 \| 生成条件」四列表 + 末尾「以下字段未经官方样例确认」 |
| 新增 | `eval/rubric.json`、`eval/metrics.py` | 10 条可机检项；编译诚实性（PDF 文件头 + 体量 + passes）、源码括号配平均独立重算 |
| 新增 | `examples/selftest.py` | 合成项目；正例跑 init→index→verify→lint→build→emit→check，负例覆盖坏源码与假 ok；23 项断言 |
| 新增 | `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt` | 打包核对、14 项自检清单、三分 README |
| 修改 | `SKILL.md` | 版本 1.2.0 → 2.0.0；补「失败态」判定表与「自检」段 |

## 为什么这样改

- **契约归一化是硬需求**：题面用 `{"fields":[...]}` 是最常见的写法，旧 `emit` 会把整个契约写成
  一个 `fields` 键，任何用这种契约的案例都会 `check` FAIL。改在入口而不是让 selftest 绕开。
- **空数组不等于缺失**：`uncertainty: []` 表示"没有未确认项"，把它判成缺字段会逼用户写废话；
  但 `source_map` 为空意味着没有任何来源绑定，必须继续判失败。
- **拒绝码来自实跑**：缺 case.json 时 `contract.json` 为 `{"status":"blocked","missing":"case.json not found"}`、
  `init` 退 1；坏源码时 `tex_lint` 给 `verdict=fail` + `unbalanced_braces` 并退 1；
  无引擎时 `build_tex` 给 `{"compiled":false,"verdict":"blocked","errors":[{"type":"engine_unavailable"}]}` 并退 1；
  手写 `status=ok` 但无 PDF 时 `check` 输出 `status=ok requires a real compiled PDF` 并退 1。
- **不强求 PDF**：本机没有引擎是环境限制，正例因此如实停在 `status=partial`，
  在 `limits` 写清"没有 PDF"，而不是伪造一个 `compiled=true`。

## 本轮实际跑过的命令

```bash
python3 -m py_compile scripts/*.py eval/metrics.py examples/selftest.py
python3 examples/selftest.py       # 23 项断言，0 项失败
python3 eval/metrics.py --out examples/_out/positive --work <临时 work>   # 10/10 通过
python3 scripts/pack.py
```

## 本轮可复核迭代（2.0.3）

LaTeX 构建完整性、fresh PDF 与引擎失败状态核验不足。

已新增 1 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/build_integrity_test.py --skill-dir ../../baselines/product-arena-07-865de7e4 --label baseline --artifacts ../../bohrium/probe_artifacts/product-arena-07-865de7e4/build_integrity_test/baseline
python3 examples/build_integrity_test.py
python3 examples/selftest.py
```

