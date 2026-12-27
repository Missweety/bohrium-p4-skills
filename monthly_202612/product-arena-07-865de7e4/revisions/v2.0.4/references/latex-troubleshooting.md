# LaTeX 报错处置对照表（编译错误定位与修复）

用法：按 `build_tex.py` 输出的 `errors[].type` 查表 → 找到根因 → 做**最小一处**修改 → 重跑。
一轮只改一处，因为 TeX 的报错会级联：第一条 error 之后的大量 error 通常是同一个根因的副产物。

## 1. 错误分类 → 根因 → 修法

| type | 典型日志 | 根因 | 修法 | 反例（不要这样做） |
|-|-|-|-|-|
| `missing_package` | `LaTeX Error: File 'booktabs.sty' not found` | 宏包未安装或拼错 | 确认拼写；安装对应 TeX 包（`tlmgr install booktabs` / `texlive-latex-extra`）；仍无则改用已装宏包的等价写法 | 换一个不确定是否安装的宏包来"绕过" |
| `missing_file` | `File 'figs/a.pdf' not found` | 图片/子文件路径或扩展名不符 | 核对相对路径与编译目录（`.` 相对 `main.tex` 所在目录）；确认文件名大小写 | 把 `\includegraphics` 注释掉假装通过 |
| `missing_font` | `fontspec Error: The font "Times New Roman" cannot be found` | 系统无该字体 | 换用发行版自带字体（如 TeX Gyre Termes）并在 `changes` 标注版式差异 | 声称模板版式仍完全合规 |
| `undefined_command` | `Undefined control sequence` + `l.42` | 宏包未加载 / 命令拼错 / 用了需额外宏包的命令 | 看 `l.42` 该行实际用了什么命令，找对应宏包并在导言区加载 | 删掉整句/整段来消除报错 |
| `undefined_environment` | `Environment align* undefined` | 缺 `amsmath` | 导言区加 `\usepackage{amsmath}` | 把公式改成纯文本 |
| `missing_package`+`no_documentclass` | 无 `\documentclass` | 主文件选错或工程缺主文件 | 找到真正含 `\documentclass` 的文件；或按模板补主文件 | 把子文件当主文件编译 |
| `math_mode` | `Missing $ inserted` | 正文里出现 `_`、`^`、`\alpha` 等数学符号 | 用 `$...$` 包裹，或对特殊字符转义（`\_`、`\&`、`\%`、`\#`） | 全局删掉下划线导致变量名失真 |
| `encoding` | `Unicode character "中" not set up` | pdfLaTeX + 中文/特殊字符 | 改 xelatex + `ctex`（或 `xeCJK`）；源文件存 UTF-8 | 声称用 pdfLaTeX 编中文成功 |
| `runaway_argument` | `Runaway argument?` | 花括号不配对、`\newcommand` 参数写错 | 定位到报错前的最后一个 `{`，用 `tex_lint.py` 的 `unbalanced_braces` 交叉验证 | 反复注释大段内容试探 |
| `table_alignment` | `Extra alignment tab has been changed to \cr` | 某行 `&` 多于列定义 | 数清列数，补 `&` 或改用 `tabularx`；列定义 `l l l` 与行内 `&` 数量对齐 | 把 `&` 全删掉破坏表格结构 |
| `environment_mismatch` | `\end{table} ended by \end{document}` | `\begin`/`\end` 嵌套错 | 按 `tex_lint.py` 给出的开闭行号配对修复 | 在文件末尾补一堆 `\end` |
| `fatal` | `Emergency stop` / `Fatal error occurred` | 上面某个错误的终止态 | 忽略它，回看第一条 `!` 报错 | 只修最后一条 |
| `engine_unavailable` | `build.json` 中 `available:false` | 环境里没有 TeX | 交付 `.tex` + `lint.json` + 编译命令，`status: partial` | 写"已编译通过" |

## 2. 警告（不影响本次通过，但决定"改得对"）

| warning | 含义 | 处置 |
|-|-|-|
| `undefined_reference` | 第 1 遍编译未解析的 `\ref` | 属正常，2 遍后应消失；仍存在说明 `\label` 缺失 |
| `undefined_citation` | `\cite` 键不在 `.bib` | 补条目或改用材料中真实存在的文献；找不到就标 `missing_citation` |
| `duplicate_label` | 同一 `\label` 出现两次 | 重命名，编号会错位 |
| `overfull_hbox` | 内容超出版心 | 改列宽/换行/`tabularx`；**不要用 `\resizebox` 掩盖**，若确需缩放须在 `changes` 说明 |
| `package_warning` | 宏包提示（版本、选项冲突） | 读原文，多数可忽略；与版式相关者记录到 `uncertainty` |

## 3. 定位技巧

1. `-file-line-error` 输出形如 `main.tex:42: Undefined control sequence.`，先看这个。
2. 没有该格式时，日志末尾 `l.42` 之前会打印出错行的上下文，`l.42` 即行号。
3. `\input` 子文件的报错，行号是**子文件内**的行号，文件名以日志中最近的 `(./sections/intro.tex` 为准。
4. 报错行号常指向"出错的下一个 token"，真正的问题可能在前一行（缺 `}`）。

## 4. 复现记录模板（写进 `compile_record` 与 `BUILD_REPORT.md`）

```text
engine: xelatex (TeX Live 2024, xelatex --version 首行)
command: latexmk -xelatex -interaction=nonstopmode -file-line-error -halt-on-error main.tex
passes: 2
compiled: true
pdf: build/main.pdf
errors_unresolved: 0
warnings: 2 (overfull hbox ×2, 已记录到 uncertainty)
```

引擎版本拿不到时写 `unknown`，**不要填一个看起来合理的版本号**。
