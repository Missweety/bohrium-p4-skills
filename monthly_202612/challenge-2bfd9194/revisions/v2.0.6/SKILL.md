---
name: research-library-archive
description: 将真实科研文件按规则落库，保留内容哈希、元数据来源、重复及声明版本关系，生成可复核清单与恢复日志。
version: 2.0.6
---

# 科研资料库与文件管理

版本 1.1.0

## 三种请求与成品

- “把项目资料按指定目录归档” → 实际落库文件、目录树、manifest与逐文件复制日志。
- “同名和改名副本怎么处理” → 内容哈希重复组、重名保留策略、来源别名与待核版本关系。
- “这批材料能交接吗” → 输入/落库哈希对照、缺字段、未读文件、权限与恢复说明。

首要成品为实际归位的 files/ 目录、manifest.json 和 archive-report.md。先确认真实材料、目标目录规则和每份归属，按规则整理 placement.json，逐文件执行落库。

```sh
python3 /skills/weekly-skill/scripts/catalog.py archive --catalog /app/work/library-index/catalog.json --placement /app/work/placement.json --out /app/output/archive
```

placement.json 为原相对路径→目标相对路径，如 `{"input/report.txt":"P7/reports/report.txt"}`。省略时保留原层级复制到 files/。可按项目/年份/类型建立层级，但仅使用已核元数据。命令默认真实复制并逐文件校验，同名不同内容保留哈希后缀，相同内容记录verified_existing；不覆盖冲突。复制中断未发布的临时文件被清理，已发布内容可按manifest重新校验。原始材料保留，日志逐项记录恢复依据。

## 内容、版本与归档核查

- 哈希相同只证明字节同一，所有原路径和元数据分别保留，副本合并须符合任务。哈希不同只能证明内容不同，不能推出哪个是最新版。replaces 只在明确伴随说明中建立，记录声明来源，缺链和循环由Agent复核。
- 比较目录树与任务模板、清点原始数量/成功/失败数量，核对每条源路径都有去向。文件、目录symlink和权限错误单列。空目录按任务需要显式建立并记录。压缩包如任务要求展开，先列条目与路径，拒绝绝对/越界/符号链接，再逐项解包、保留原包及展开来源。
- 元数据字段从附表/原文/明确说明分别标注出处，核对行政说明与实物版本。云上传仅在指定账户与权限内按哈希确认收到，上传回执和本地复制分别记录。
- 交接时生成所需归档格式、保留期限与权限范围说明，最终文件应真实存在且可哈希核对。未知保存期写待确认。

## 验收

原文件清点与实际入库文件一一对应；重复与版本关系有依据；同名不丢失；元数据有出处；部分失败可逐项定位并复跑。成品报告先给目录、数量、冲突与恢复结果，再给详细日志。

## 材料发现与运行

读取完整 /input/case.json、task.md、environment/resources.yaml（存在时），按声明定位真实资料与行政版本说明。清单相对路径从清单目录解析。不要假设输入都是PDF或只有一份文件。选出任务真实资料目录；元数据从随附表格或内容核对后，整理为 path→字段字典 JSON，保留每个字段的来源。未知作者、年份、项目、保存期用缺失值。不要按文件名猜科学元数据。

Python 3.10+ 标准库，无必装第三方包。PDF可用 pdftotext；Word/PPT按文档段/幻灯片抽取。XLSX须用现场表格工具导出带 sheet/cell 锚点的文本，再纳入索引；扫描页须渲染/OCR并核对，不把不可读文本当不存在。二进制和超大数据可哈希入库但不假称全文已读。

```sh
python3 /skills/weekly-skill/scripts/catalog.py index --input ACTUAL_MATERIAL_DIR --metadata /app/work/metadata.json --out /app/work/library-index
```

metadata.json 示例为 `{"project/report.md":{"project":"P7","year":2025,"version":"v2","replaces":"project/old.md"}}`。所有值来自当前实际材料或人工明确声明。无元数据可省略 --metadata，索引会记录缺失。命令产生 catalog.json、catalog.md，每份记录有原路径、哈希、大小、权限位、修改时间及内容读取状态，段落附独立文件和定位。修改时间只表示文件系统观测值，不证明版本先后或作者。

最终按原始 output_contract 填 /app/output/result.json 的全部字段、类型、case_id和指定路径，附可读成品、sources、uncertainty、change_log。脚本的catalog/archive-result/search-result是工作数据，Agent负责根据案例作科学语义解释、规定格式与最终报告。结果状态区分输入失败、局部未读、空命中和成功。先落盘可核部分，在900秒/64次请求内完成任务与复查。格式限制和恢复见 references/output-contract.md，合成示例见 references/example-output.md。

## 改动记录

1.0.0 新建内容清点、可验证落库或定位检索、版本与异常边界。
1.1.0 修复超长文件名落库使用进程内随机 hash 导致重跑目标漂移、重复入库；`status=ok` 现要求 checks.metrics 全为真，任一检查失败降为 partial 并写入 limits；`library_inside_output` 改为校验目标库不落在源目录内（原实现恒为真）。
2.0.6 新增 `duplicate_links_valid` 与 `version_chain_valid` 机检（duplicate_of 悬空/异内容/循环；
supersedes 悬空/同内容/循环），`run_case.py` 传递 `versions.json`；新增 `scripts/gain_tool.py`
（measure/compare/inject，同 case_id + 同 input_fingerprint 才比较，claim 一致性校验）。
2.0.0 补验证层：`examples/selftest.py`（1 正例 + 2 负例，真实调用 `run_case.py`）、`eval/metrics.py`
十六项独立复算、`references/blocked-reasons.md`、`templates/checklist.json`、`scripts/pack.py`；
`references/output-contract.md` 补产物清单与待确认字段。落库逻辑未改。

## 触发场景

- "把这批项目资料按约定目录归档 / 落库" → 真实复制入库 + `library/` + `manifest.csv` + 操作日志。
- "同名、改名副本、重复下载怎么处理" → 内容哈希去重组、`duplicate_link`、`__conflictN`、版本链。
- "这批材料能交接吗 / 能不能回滚" → 输入与落库哈希对照、缺字段、未入库原因、`rollback.sh`。
- 不触发：只要一份"整理建议"而不要动磁盘；文献检索与阅读；对论文内容做科学判断。

## 输入

| 输入 | 必需 | 缺字段时的行为 |
|-|-|-|
| `case.json`（`case_id` / `task` / `materials` / `project` / `directory_template` / `output_contract`） | 是 | 文件缺失或非对象 → `status=blocked`，`limits` 写 `kernel.py exited`，不生成 `library/` |
| `materials` 指向的材料目录 | 是 | 路径不存在或目录内无常规文件 → `status=blocked`（`scan_library.py exited 2`） |
| 伴随元数据表（`metadata.csv` / `metadata.json` 等） | 否 | 只用正文与文件名推导，缺失字段留 `null` 并列入 `missing_fields` |
| `directory_template` | 否 | 缺省 `{project}/{year}/{doc_type}/{filename}`；未知占位符静默回退默认模板 |
| `output_contract` | 否 | 缺省用本包最小字段集，`contract_source=skill_default` |

## 输出

| 产物 | 给谁看 | 关键字段 |
|-|-|-|
| `result.json` | 评审 / 下游脚本 | `status`、`library[]`、`metadata[]`、`version_relations`、`operation_evidence`、`checks.metrics`、`limits`、`uncertainty` |
| `manifest.csv` | 人工核对落库 | `dest,source,sha256,bytes,verified,duplicate_of` |
| `metadata.csv` | 人工核对元数据 | `field_sources,confidence,missing_fields,conflicts` |
| `operations.jsonl` | 复核每一步动作 | `op,source,dest,sha256,at,result,reason` |
| `skipped.csv` | 复核"没做什么" | `source,reason,bytes` |
| `rollback.sh` | 回滚 | 只删 `library/` 下本次复制出的副本 |
| `library/**` | 交接 | 实际文件，逐件哈希复核 |

## 一条命令

```sh
python3 scripts/run_case.py --case <case.json> --work <work> --out <output>
```

退出码 `0` 表示 `kernel.py check` PASS；`1` 表示中途停止（`result.json` 已写出，`status` 为 `blocked` 或 `partial`）。

## 失败态

- `blocked`：`case.json` 缺失/不可解析，或材料路径全部不存在、目录内无文件。必须写明缺哪个路径、
  走了哪一步（`kernel.py init` / `scan_library.py`）以及未生成 `library/`。
- `partial`：已落库但有跳过项、复制后哈希不符、同名冲突改名、`checks.metrics` 任一为 false、
  元数据字段来源冲突。必须逐条列 `failures` / `limits` / `uncertainty`。
- 证据不足（例如版本关系只能靠 mtime 猜）：`version_relations.chains[].basis=insufficient_evidence`，
  并把该 stem 写进 `uncertainty`，不得给出"谁取代了谁"的结论。
- 完整码表见 `references/blocked-reasons.md`。

## 能力边界

- 只做**复制入库**，从不移动、改名或删除源文件；`rollback.sh` 也只删副本。
- 不做 OCR：扫描件/加密 PDF 只按哈希入库，`text_readable=false`，不写正文来源字段。
- 不按文件名猜作者、年份、DOI、期刊；取不到就留 `null`。
- 不做语义级版本判断（"哪一版改了什么"），只在有版本标记或明确伴随说明时建链。
- 不联网、不调用外部检索；不产出"整理建议清单"充当成果。

## 自检

```sh
python3 examples/selftest.py     # 1 正例 + 2 负例，真实执行，打印 "N 项断言，M 项失败"
python3 eval/metrics.py          # 独立复算 examples/_out/positive，全过退出 0
python3 scripts/pack.py          # zip + sha256 + 文件数/单文件/总量核对
```


## v2.0.6 复核说明

按材料根目录匹配元数据。重复行或多个索引同时命中时不自动绑定，同名文件不靠文件名猜测。请核查 sidecars 中的 duplicates 和 ambiguous_names。正文首个 DOI 与元数据不同时写入冲突表，首个 DOI 可能只是参考文献，须回查首页。

### 元数据表中存在同名文件时
将完整相对路径放在 path 或文件路径列，文件名另列。导入后先查看 sidecars 下的 review_rows（record 从首条数据算起，表头不计），按 reason 回查冲突列、重复路径和无效记录。若表中指定了不同子目录，不应按同名文件自动迁移元数据。JSON 可用数组或以 items、records 包裹的数组。修正时另存副本，复跑后对照冲突清单和实际文件路径。

同时整理多个根目录时，清单按输入顺序分配 root-001、root-002 等标识，防止不同目录的同名文件串用元数据。每个元数据表中的路径仍相对于该表所在根目录填写。复核时从归档目标追溯至清单中的完整源路径及文件哈希。
