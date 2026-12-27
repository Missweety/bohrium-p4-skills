# 拒绝码与降级原因（blocked / partial / failed）

LaTeX 交付的"拒绝"分三类：**入口拒绝**（缺案例、零材料）、**静态检查拒绝**（lint error）、
**诚实性拒绝**（没有真实编译却写 `ok`）。每类都对应可检索的固定措辞。

| code | 触发条件 | detail 必须包含什么 |
| --- | --- | --- |
| `case_json_missing` | `--case` 指向的 case.json 不存在（含默认路径全落空） | `contract.json` 写 `status=blocked` + `missing="case.json not found"`；`init` 退出 1；不猜任务 |
| `no_material_indexed` | `--materials` 指向的路径全不存在，或遍历后零文件 | `evidence.json` 的 `files` 为空数组；`index` 不产出语料；不生成无来源正文 |
| `material_unreadable` | 文件存在但抽不出文字（加密 PDF、二进制） | `evidence.json` 的 `unreadable` 列表写出路径并在 `readable` 标 false；正文不得据其补内容 |
| `tex_lint_error` | 花括号不配对、缺 `\begin{document}`/`\end{document}`、`\ref` 无对应 `\label`、`\cite` 无 bib、`\bibliography` 文件缺失 | `lint.json` 的 `verdict=fail`，`errors[]` 每条含 `type`/`file`/`line`/`message`；`tex_lint.py` 退出 1 |
| `engine_unavailable` | 机器上没有 pdflatex/xelatex/lualatex/latexmk/tectonic | `build.json` 写 `available=false`、`compiled=false`、`errors` 含 `engine_unavailable`、`verdict=blocked`；`build_tex.py` 退出 1；`result.limits` 必须说明"没有 PDF" |
| `compile_failed` | 引擎存在但编译报错未解决、超时、缺类文件 | `build.json` 写 `compiled=false`、`errors[]` 带 `file:line` 与根因、`verdict=fail`；`status` 不得为 `ok` |
| `fake_compiled` | `result.json` 声称 `compiled=true`，但 PDF 不在、不是 `%PDF-`、`passes<1` 或 `errors_unresolved>0`；或 `status=ok` 而 `compiled!=true` | `check` 输出 FAIL，逐条写 `compile_record.compiled=true but pdf missing on disk` / `status=ok requires a real compiled PDF`，退出 1 |
| `contract_field_missing` | 契约字段为空或是占位符（`TODO`/`<...>`/`??`） | `line` 逐项写 `contract field empty/missing: <name>`；`emit` 的 `missing_contract_fields` 列出缺项并退 1 |
| `source_map_broken` | 事实卡缺 `claim`/`value`/`source_path`/`locator` | `check` 写 `source_map[i] missing key ...` 并判 FAIL |
| `changes_broken` | 改动记录缺 `target`/`type`/`before`/`after`/`reason` | `check` 写 `changes[i] missing key ...` 并判 FAIL |

补充约定：

- `uncertainty`/`changes` 允许空数组（"无未确认项/无改动"是有效结论），`source_map` 不允许空。
- 无引擎属于**环境限制**，不是代码缺陷：必须如实交付 `.tex` + `build.json`，`status=partial` 并在
  `limits` 写明缺哪个引擎；不得写 `ok`。
- 拒绝码不写进 `status`；`status` 只有 `ok`/`success`/`partial`/`blocked`/`refused`。
