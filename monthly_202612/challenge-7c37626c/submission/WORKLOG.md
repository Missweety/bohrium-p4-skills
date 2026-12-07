# WORKLOG（challenge-7c37626c 公式解析与数学推理）

## 本轮目标

把已有包补齐到统一交付结构（README / WORKLOG / 拒绝码 / eval / selftest / pack / 清单），
SKILL.md 升到 2.0.0 并补失败态与自检段。入口脚本逻辑不动。

## 做了什么

| 动作 | 文件 | 说明 |
|-|-|-|
| 盘点 | `scripts/*.py`（6 个） | 入口 `run_case.py`，`--dry-run` 可在本地无 `/input` 跑 |
| 实测 | 合成 MathML + 无公式材料 + 截断 case.json + 不配平 LaTeX | 记录每条路径的 status 与 errors 文本 |
| 新增 | `references/blocked-reasons.md` | 运行态 10 码 + 机检 8 码，全部对应脚本里真实存在的判定 |
| 改写 | `references/output-contract.md` | 四列产物表 + formulas/symbols 字段表 + 末尾未确认项 |
| 新增 | `eval/rubric.json`、`eval/metrics.py` | 12 条检查；独立重算，不 import 入口，全过退出 0 |
| 新增 | `examples/selftest.py` | 正例：两式（1 分式 6 下标 + 1 上标），断言结构计数与 checker 结论；负例：`case.json` 截断、`\frac{q}{1` 不配平 |
| 新增 | `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt` | 打包/清单/README 三分 |
| 修改 | `SKILL.md` | 版本 1.2.0 → 2.0.0；新增「失败态（blocked / partial）」与「自检与复算」两段 |

## 为什么这样改

- **先跑再写**：拒绝码里的错误文本（`unbalanced delimiters in latex`、`substitutes unknown symbol`、
  `insufficient_evidence must not carry latex`）都取自 `formula_check.py` 的实际输出，不是按印象编的。
- **区分两层拒绝**：入口的 `status` 与 checker 的 `verdict` 是两套判定，混在一起会让人误以为
  "verdict=review 就一定有 result.json 错误"。文档里分层写清。
- **负例选真实可复现的破坏**：`case.json` 截断（输入缺失）与 LaTeX 括号不配平（结构非法），
  都能稳定复现，不依赖随机数或外部服务。

## 本轮实测

| 步骤 | 命令 | 结果 |
|-|-|-|
| 语法 | `python3 -m py_compile scripts/*.py eval/metrics.py examples/selftest.py` | 通过 |
| 自测 | `python3 examples/selftest.py` | 18 项断言，0 项失败 |
| 复算 | `python3 eval/metrics.py --out examples/_out/positive --case <合成夹具>` | 11/11 通过 |
| 打包 | `python3 scripts/pack.py` | 见 `dist/*.manifest.json` 的 `pass` |

## 已知缺口

- `scripts/selftest.py` 与 `examples/selftest.py` 并存：前者是早期分步自测（含 4 个负例），
  `scripts/` 下没有被入口调用，本轮保留不改，避免影响既有调试链路。
- `refused` 分支只有文档定义，未在真实触发路径上跑过（见 README「未验证」第 6 条）。
