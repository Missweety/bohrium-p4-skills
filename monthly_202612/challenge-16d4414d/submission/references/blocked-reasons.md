# 拒绝码与措辞

本包有两个拒绝落点：

- `evidence.py extract`：单个文件抽取失败只记进 `documents[].status`，进程仍退出 0；输入目录不存在或输出落在源目录内则抛错并退出非 0。
- `evidence.py verify`：先写 `{"status":"failed","reason":"verification incomplete"}` 覆盖旧结果，再逐条校验；任何一条不通过即退出码 1 并写 `status=mismatch`。

| code | 触发条件 | detail 必须包含什么 |
|---|---|---|
| `input_missing` | `extract --input` 路径不存在 | 实际路径；`resolve(strict=True)` 的异常原文 |
| `input_not_directory` | 传入的是文件而非目录 | 实际路径 |
| `output_inside_input_refused` | `--out` 与输入同目录或在其子目录内 | `output inside input refused` + 两侧路径 |
| `output_overwrites_control` | `verify --out` 等于 `--index` 或 `--review` | `output cannot overwrite input index or review` |
| `output_inside_source_refused` | `verify --out` 落在素材根目录内 | `output inside source refused` |
| `evidence_missing` | `--index` / `--review` 文件不存在或不是合法 JSON | 异常类型与原文 |
| `extraction_error` | 单文件抽取抛异常 | `documents[]` 里写 `file`、`status=extraction_error`、`error` 原文 |
| `pdf_error` | `pdftotext` 返回码非 0 | `file` + stderr 前 400 字符 |
| `pdftotext_unavailable` | 机器上没有 `pdftotext` | `status=pdftotext_unavailable`；要求改用现场工具渲染/OCR 并记录路线 |
| `unsupported_visual_or_binary` | 扩展名不在可抽取集合内（图片、压缩包等） | `status` 与文件名；要求视觉核验 |
| `symlink_skipped` | 输入目录含符号链接 | `status=symlink_skipped`；不得跟随链接读外部文件 |
| `source_missing_or_changed` | 素材在 `extract` 之后被改写/删除/移出根目录 | `source missing, changed or outside root: <file>`；必须重新 `extract` |
| `quote_not_found_at_locator` | 引文不是该定位单元的原文 | `quote absent at specified unit or unit unavailable` + finding id + kind（claim/evidence） |
| `locator_unit_missing` | 给了引文但定位里没有 `page`/`paragraph`/`line` | `quote supplied but locator lacks page/paragraph/line` |
| `file_not_indexed` | 给了引文但该文件不在索引中 | `quote supplied but file is not in index` + 文件名 |
| `quote_or_locator_missing` | 两侧都没给引文也没给定位，且不满足豁免 | `missing quote or locator` |
| `unverified_without_reason` | `verification_state` 标为待复核但没写 `unverified_reason`/`reason` | 缺少理由，不享受视觉核验豁免 |
| `verification_incomplete` | `verify` 尚未跑完的占位状态 | `verification incomplete`；不得把它当成本次运行结论 |

## 措辞要求

- 引用 `detail` 原文，不写“引文有问题”。
- 明确写出该 finding 是否被接受：`matched` / `accepted_unverified` / 失败原因三选一。
- 豁免（`accepted_unverified`）必须同时满足：定位单元存在、该单元无可用文本、finding 自带理由；缺一即失败。
- `status=ok_with_unverified` 必须在报告里单列，不得写成“全部核验通过”。

## 退出码

| 退出码 | 含义 |
|---|---|
| 0 | `extract` 完成（单文件失败记在 status 里）；`verify` 全部 matched 或合法豁免，或 `findings` 为空 |
| 1 | `verify` 出现 mismatch，或参数/索引/输入错误抛异常 |
