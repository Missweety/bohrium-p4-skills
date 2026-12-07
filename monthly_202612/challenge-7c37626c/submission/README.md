# README（challenge-7c37626c 公式解析与数学推理）

版本 v2.0.0。入口 `scripts/run_case.py`。本包只交 Skill 与脚本，不含预制答案；
`result.json`、`formula_sheet.md`、`symbols.csv` 必须由运行时执行生成。

## 怎么跑

```bash
python3 scripts/run_case.py --case /input/case.json --input-dir /input --work /app/work --out /app/output
python3 scripts/run_case.py --dry-run --case ./case1/case.json --input-dir ./case1 --work ./work --out ./out
python3 examples/selftest.py                       # 1 正例 + 2 负例（真实执行）
python3 eval/metrics.py --out ./out --case ./case1 # 独立复算
python3 scripts/pack.py                            # 打包 + sha256 + 上限核对
```

依赖：Python 3.9+ 标准库。不联网、不依赖外部 LaTeX 引擎。

## 复用

本轮保留既有脚本逻辑（未重写），只补外围契约、复算与自测：

| 模块 | 作用 |
|-|-|
| `scripts/run_case.py` | 主入口：索引 → MathML 抽取 → 骨架 → formula_check/quote_check → result.json |
| `scripts/mathml_extract.py` | `<math>` 节点转 LaTeX 骨架，保留 `xml_id` 与来源位置 |
| `scripts/formula_check.py` | 括号配平、符号双向覆盖、定义状态与引文、推导依据、数值单位与有效数字 |
| `scripts/quote_check.py` | 引文逐字核验 |
| `scripts/kernel.py` | `init`/`index`/`verify`/`emit`/`check` 公共骨架 |
| `scripts/selftest.py` | 早期版本的分步自测（保留，供调试用） |

## 新写

- `references/blocked-reasons.md`：运行态 10 个码 + 机检 8 个码，逐条写触发条件与必须说明什么。
- `references/output-contract.md`：改为「产物 | 是否必需 | 字段 | 生成条件」表，附 formulas/symbols 字段表与未确认项。
- `eval/rubric.json` + `eval/metrics.py`：12 条可机检项（契约七键、状态枚举、case_id 回填、公式与符号、
  引文锚点、两个 checker 的 verdict、status 诚实），`metrics.py` 不 import 入口。
- `examples/selftest.py`：合成 MathML + 纯文本材料，正例 11 项断言；负例 2 个（`case.json` 截断、LaTeX 括号不配平），
  正例输出目录写 `run.log`、`journal.jsonl`、`result_snapshot.sha`。
- `scripts/pack.py`、`templates/checklist.json`（14 项）、README、WORKLOG、`GITHUB_URL.txt`。
- `SKILL.md`：版本 1.2.0 → 2.0.0，补「失败态」表与「自检与复算」段。

## 未验证

1. **官方 `case.json` 字段名未确认**：只按别名表识别，官方若用别的键名会走 `case_json_unparsable` 之外的降级路径。
2. **未在平台 3 个固定案例上跑过**：本轮只用合成 MathML（分式 + 上下标）验证。
3. **真实 XML 变体未覆盖**：`<mml:math>` 前缀变体、`<alternatives>`、行内公式与图片公式未实测。
4. **数值复核只测了 `not_checkable` 路径**：没有在"能算出的数值"上验证 `consistent`/`inconsistent` 判定。
5. **推导分步**：合成夹具只测到"原式重述 + 缺依据"的降级，真实分步推导未验证。
6. **`refused` 分支未实测**：题面若要求拒答，本包只定义了语义，未跑过真实触发路径。
7. **`formula_sheet.md` / `symbols.csv` 的产物名未与平台对齐**。
