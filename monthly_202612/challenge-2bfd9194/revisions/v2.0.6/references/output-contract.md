# 输出契约（材料库入库）

`result.json` 的字段优先级：**题面 `output_contract` 中的字段名原样保留**；本文件的字段作为
缺省补充。任何契约字段拿不到值时写 `null` 并在 `limits` 说明，不得编造。

## 顶层字段

| 字段 | 类型 | 说明 |
|-|-|-|
| `case_id` | string | 原样回填；缺失时用 case 文件名 |
| `status` | string | `ok` / `partial` / `blocked`；`ok` 要求 `checks.metrics` 全 true |
| `library` | array | 入库文件清单（见下） |
| `directory_tree` | object | `{path: [children]}`，仅含入库后的相对路径 |
| `metadata` | array | 每件一行，字段与出处 |
| `version_relations` | object | `groups` 与 `chains` |
| `operation_evidence` | object | `operations`、`rollback`、`counts` |
| `failures` | array | `{source, reason, bytes}`，与 `skipped.csv` 一致 |
| `checks` | object | `{items:[{name, ok, detail}], metrics:{...}}` |
| `sources` | array | 本次读取的 case、材料根、伴随元数据表 |
| `changes` | array | 本次实际执行的动作摘要（复制/跳过/冲突），不含建议 |
| `uncertainty` | array | 字段冲突、版本存疑、不可读文件等不确定项 |
| `limits` | string | 未完成部分与原因；不得为空字符串掩盖问题 |

## `library[]`

| 字段 | 说明 |
|-|-|
| `dest` | 入库相对路径（相对 `output/library`） |
| `source` | 源文件路径或 `archive::member` |
| `sha256` | 内容哈希，复制后复核值 |
| `bytes` | 字节数 |
| `doc_type` | `paper` / `data` / `protocol` / `notes` / `figure` / `supplement` / `administrative` / `other` |
| `project` | 项目名（来自 case 或元数据），无法判断时 `project_unspecified` |
| `year` | 四位年份或 `year_unknown` |
| `version` | 版本标记（如 `v2`），无则 `null` |
| `verified` | 复制后哈希是否等于源哈希 |

## `metadata[]`

| 字段 | 说明 |
|-|-|
| `dest` | **源目录相对路径**（`extract_metadata` 的 `rel`），与 `library[].dest`（入库路径）不同名；两者的对应关系写在 `manifest.csv` 的 `source`/`dest` 两列 |
| `title` / `authors` / `year` / `doi` / `journal` / `project` / `doc_type` / `version` / `tags` | 缺失为 `null` |
| `field_sources` | `{字段: "filename"|"sidecar:<file>"|"content"|"case"}` |
| `confidence` | `high`（伴随表/正文明确）/ `medium`（文件名模式）/ `low`（推断） |
| `missing_fields` | 未取到的字段名数组 |
| `conflicts` | `[{field, values:[{value, source}], chosen, basis}]` |

## `version_relations`

```json
{
  "groups": [{"group_id": "G1", "kind": "exact_duplicate|name_variant",
              "members": ["dest/a.pdf", "dest/b.pdf"], "basis": ["sha256", "normalized_name"]}],
  "chains":  [{"stem": "paper_x", "order": ["dest/v1.pdf", "dest/v2.pdf"],
               "supersedes": {"dest/v2.pdf": "dest/v1.pdf"}, "basis": "version_token_then_mtime"}]
}
```

只记录能从哈希、版本号或 mtime 证明的关系；无法判断时 `basis` 写 `insufficient_evidence`，
`chains` 为空并在 `uncertainty` 说明。

## 降级口径

- 空目录、无权限目录、符号链接：不跟随、不入库，写 `skipped.csv`。
- 压缩包：展开后每个成员单独入库，`source` 写 `archive::member`；越界成员拒绝并记录。
- 扫描件/加密 PDF：可入库，但 `text_readable=false`，不写正文来源字段。
- 同名不同哈希：两份都保留，后者目标名加 `__conflictN`，进 `metadata[].conflicts`。

## 产物清单（谁看哪个字段）

| 产物 | 是否必需 | 关键字段 | 生成条件 |
|-|-|-|-|
| `result.json` | 必需 | `case_id` / `status` / `library[]` / `metadata[]` / `version_relations` / `operation_evidence` / `checks.metrics` / `limits` | `scripts/kernel.py emit` 在管线末端生成；运行中止时 `run_case.py` 也写一份带 `status=blocked` 的骨架 |
| `manifest.csv` | 必需 | `dest,source,sha256,bytes,doc_type,project,year,version,verified,duplicate_of` | `ingest.py` 每写入/复用一条记录即追加 |
| `metadata.csv` | 必需 | `dest,title,authors,year,doi,journal,project,doc_type,version,field_sources,confidence,missing_fields,conflicts` | 同一次 `ingest`，与 `metadata[]` 同源 |
| `operations.jsonl` | 必需 | 每行 `{op,source,dest,sha256,at,result,reason}` | 逐操作追加，含失败与冲突改名 |
| `skipped.csv` | 必需 | `source,reason,bytes` | 任何未入库文件（无权限、符号链接、超大、复制失败） |
| `rollback.sh` | 必需 | `rm -f "$BASE/library/<dest>"` 逐条 | 只删本次复制出的副本，不动源目录 |
| `library/**` | 必需 | 实际文件 | 逐文件复制 + 复制后哈希复核 |
| `result.json:checks.metrics` | 必需 | 13 项布尔 | `verify_library.py` 机检；任一 false 则 `status` 降为 `partial` |
| `result.json:uncertainty` | 建议 | 版本存疑、字段冲突、不可读文件 | 有不确定项时非空 |
| `catalog.json` / `archive-result.json` / `search-result.json` | 可选 | 见 `catalog.py` | 只在单独调用 `catalog.py index/archive/search` 时生成 |

## 以下字段未经官方样例确认

题面只说明"按输出契约回填"，没有给出真实 `result.json` 样例；下列内容属于本包自定或按别名猜测，
**不能当作已与平台对齐**：

1. `output_contract` 的真实形态：本包兼容 dict / list / JSON Schema 三种写法，任何一种都没在官方样例上验证过。
2. `status` 的枚举取值：本包用 `ok/partial/blocked`，平台是否另有 `success`/`refused` 未知。
3. `metadata[].dest` 与 `library[].dest` 不同名（前者源相对路径、后者入库路径）：这是实现现状，
   `output-contract.md` 早期版本曾写成"对齐"，真实契约以官方样例为准。
4. `version_relations.groups` 中没有 `exact_duplicate`：`ingest.py` 只在 `action=ingest` 的记录上建组，
   字节重复只体现在 `manifest.csv.duplicate_of` 与 `plan.counts.duplicate_link`。
5. 拒绝原因字段：入口不输出 `reason.code`，拒绝只能从退出码与 `result.json.limits` 文本判读
   （见 `blocked-reasons.md`）。
6. `directory_template` 支持的占位符集合（`project/year/doc_type/ext/basename/filename`）为自定，
   平台若使用其他占位符会静默回退到默认模板。
