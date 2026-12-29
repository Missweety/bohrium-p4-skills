# 输入契约（发现规则）

题面只约定 `digitize.py <图片> <meta.json> <输出目录>`，但平台可能把 case 以目录形式挂载。
本包因此支持目录形态，并按下列顺序发现，**不猜**。

## 1 调用形态

| 形态 | 参数 | 行为 |
|---|---|---|
| 显式 | `<图片> <meta.json> <输出>` | 直接使用，不做发现 |
| 目录 | `<case目录> <输出>` | 在目录内发现，规则见 §2 |
| 命名 | `--input <case目录> --out <输出>` | 同目录形态 |

## 2 发现顺序

1. `case.json` 中的提示键（相对路径按 case.json 所在目录解析）：
   - meta：`meta` / `meta_path` / `meta_file` / `metadata` / `coord` / `coordinates`
   - 图片：`image` / `image_path` / `img` / `picture` / `figure_png` / `source_image`
2. 目录内（最多 2 层）文件名含 `meta` 的 `.json`，或 `case.json` 本身作为候选。
   若存在恰名为 `meta.json` 的文件，优先取它。
3. 图片：`png/jpg/jpeg/webp/bmp/tif/tiff`。若 meta 文件名与某图片文件名有公共词干，
   优先取该图片；否则要求目录内只有一张图片。

## 3 拒绝条件

| 情况 | code |
|---|---|
| 路径不存在 | `input_missing` |
| 只给一个文件路径，无法同时得到图片与 meta | `input_ambiguous` |
| 多个 meta 候选且无 `meta.json` | `input_ambiguous` |
| 无任何 meta | `meta_missing` |
| 多张图片且无法按文件名对应 | `input_ambiguous` |
| 无图片 | `image_missing` |

## 4 明确不做

- 不递归到 3 层以上（避免把 `tools/` 里的示例图当输入）。
- 不在多个候选中按文件大小、修改时间或“看起来像”挑选。
- 不解析 PDF 或压缩包内的图片。
