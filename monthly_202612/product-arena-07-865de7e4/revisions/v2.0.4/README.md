# README（product-arena-07-865de7e4 LaTeX 写作与编译）

版本 v2.0.0。入口 `scripts/kernel.py`（init/index/verify/emit/check）与
`scripts/tex_lint.py`、`scripts/build_tex.py`。本包不含预制稿件，
`result.json`、`main.tex` 必须由运行时真实执行生成。

## 怎么跑

```bash
python3 scripts/kernel.py init   --case /input/case.json --out work
python3 scripts/kernel.py index  --materials /input/materials --out work
python3 scripts/tex_lint.py      --project work/src --main main.tex --out work/lint.json
python3 scripts/build_tex.py     --tex work/src/main.tex --out work/build.json --engine auto
python3 scripts/kernel.py verify --text work/src/main.tex --evidence-dir work --out work
python3 scripts/kernel.py emit   --draft work/draft.json --contract-dir work --out /app/output
python3 scripts/kernel.py check  --out /app/output --contract work/contract.json   # 必须 PASS

python3 examples/selftest.py                                                      # 1 正例 + 2 负例
python3 eval/metrics.py --out /app/output --work work                             # 独立复算
python3 scripts/pack.py                                                           # 打包 + 上限核对
```

依赖：Python 3.9+ 标准库。**编译需要本机有 TeX 引擎**（pdflatex/xelatex/lualatex/latexmk/tectonic）；
没有引擎时 `build_tex.py` 如实写 `compiled=false, verdict=blocked` 并退 1，交付源码 + `limits` 说明。

## 复用

| 模块 | 作用 |
| --- | --- |
| `scripts/kernel.py` `init` | 读 case.json（别名容错），写 `contract.json`；缺案例时 blocked 并退 1 |
| `scripts/kernel.py` `index` | 走材料目录，抽取文本 + sha1，写 `evidence.json`/`corpus.txt` |
| `scripts/kernel.py` `verify` | 数值与 `\cite` 键守恒检查，写 `claims.json` |
| `scripts/kernel.py` `emit` | 按契约填 `result.json`，落盘 `draft.artifacts` |
| `scripts/kernel.py` `check` | 全量门禁：契约字段、产物落盘、source_map/changes 结构、`ok ⇔ compiled`、partial 需 limits |
| `scripts/tex_lint.py` | 花括号/环境/`\ref`/`\cite`/bib 文件/模板必填项静态检查 |
| `scripts/build_tex.py` | 真实编译、解析 `.log`、写 `build.json`（引擎、轮次、错误、PDF） |
| `references/latex-troubleshooting.md` | 报错分类 → 根因 → 修法 |

## 新写

- `references/blocked-reasons.md`：10 类拒绝/降级原因（缺案例、零材料、lint error、无引擎、
  编译失败、假编译、契约字段缺失、事实卡/改动记录损坏等）。
- `references/output-contract.md`：改为「产物 | 是否必需 | 字段 | 生成条件」表，末尾列未确认项。
- `eval/rubric.json` + `eval/metrics.py`：10 条可机检项（契约、产物、事实卡、改动记录、
  编译诚实性、lint 一致、无绝对路径、源码结构）；`metrics.py` 不 import 被测脚本。
- `examples/selftest.py`：合成 LaTeX 项目，1 正例 + 2 负例共 23 项断言；正例输出目录写
  `run.log`、`journal.jsonl`、`result_snapshot.sha`。
- `scripts/pack.py`、`templates/checklist.json`（14 项）、README、WORKLOG、`GITHUB_URL.txt`。
- `SKILL.md`：版本 1.2.0 → 2.0.0，补「失败态」判定表与「自检」段。

## 本轮修的两个实测缺陷

1. **`emit` 把 `{"fields":[...]}` 的契约写成一个名为 `fields` 的键**：旧代码 `for name in fields`
   遍历的是契约字典的键而不是字段列表，结果 `result.json` 只有 `fields` 一个键，真正的
   `artifact_path`/`source_map` 等全丢，`check` 直接 FAIL。修法：新增 `_contract_names()`
   统一归一化三种写法，`emit` 与 `check` 共用。
2. **`check` 把空数组当成"字段缺失"**：`uncertainty: []`（无未确认项）和 `changes: []`（无改动）
   是合法结论，旧逻辑用 `_blank()` 判空数组为缺，导致诚实交付被判 FAIL。修法：这两个字段允许空数组，
   `source_map` 仍必须有内容。

## 未验证

1. **本机没有 TeX 引擎**：`compiled=true` 的成功路径未在本轮实际跑到（只有 `engine_unavailable`
   路径被真实执行），因此"编译成功 ⇒ PDF 落盘"的断言只在代码层与负例中被验证。
2. **未在平台固定案例上跑过**：只用自造的合成 `.tex` 项目（article 类 + 一张表 + 一条 bib）验证。
3. **官方契约字段名未确认**：`artifact_path` 指向 `.tex` 还是 `.pdf`、`compile_record` 的键名见
   `references/output-contract.md` 待确认项。
4. **`status` 枚举未与平台核对**：输出 `ok`/`partial`/`blocked`/`refused`，同时接受 `success`。
5. **期刊/学位论文模板未实测**：`tex_lint` 的模板必填项检查只按 article 结构实现，未跑 `.cls` 定制模板。
6. **CJK 字体与 xelatex/lualatex 路径未实测**：`cjk_without_ctex` 只做静态提示。
7. **PDF 版本/页面数未核对**：`metrics.py` 只校验 `%PDF-` 文件头与体量，不解析页数与内容。

## 本轮可复核迭代（2.0.3）

LaTeX 构建完整性、fresh PDF 与引擎失败状态核验不足。

已新增 1 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/build_integrity_test.py --skill-dir ../../baselines/product-arena-07-865de7e4 --label baseline --artifacts ../../bohrium/probe_artifacts/product-arena-07-865de7e4/build_integrity_test/baseline
python3 examples/build_integrity_test.py
python3 examples/selftest.py
```

