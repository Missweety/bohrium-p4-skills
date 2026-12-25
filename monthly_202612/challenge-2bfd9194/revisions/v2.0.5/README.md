# README

题目：科研资料库与文件管理（`challenge-2bfd9194`）。
包内不含任何预制结果：`library/`、`manifest.csv`、`result.json` 都必须在运行时由脚本对真实材料生成。

## 怎么跑

```bash
python3 scripts/run_case.py --case <case.json> --work <work> --out <output>
python3 examples/selftest.py          # 1 正例 + 2 负例，真实执行
python3 eval/metrics.py               # 独立复算 examples/_out/positive
python3 scripts/pack.py               # zip + sha256 + 资源上限核对
```

依赖：Python 3.10+，仅标准库（`pdftotext`/`pypdf` 存在时增强 PDF 文本抽取）。

## 复用

沿用本包既有的五段管线，逻辑未改写：

| 环节 | 脚本 | 作用 |
|---|---|---|
| 契约解析 | `scripts/kernel.py init` | 兼容别名的 `case.json` → `contract.json` / `case.raw.json` |
| 清单与哈希 | `scripts/scan_library.py` | 只读盘点、sha256、符号链接跳过、zip 展开（带越界保护） |
| 元数据 | `scripts/extract_metadata.py` | 伴随表 > 正文 > 文件名，逐字段记 `field_sources` |
| 归位计划 | `scripts/plan_layout.py` | `{project}/{year}/{doc_type}/{filename}`，同名冲突加 `__conflictN` |
| 落库与取证 | `scripts/ingest.py` | 复制 + 复制后哈希复核、`duplicate_link`、operations/rollback |
| 机检与出件 | `scripts/verify_library.py` + `kernel.py emit` | 13 项 metric，任一失败把 `status` 降为 `partial` |

`scripts/catalog.py` 保留为独立三入口（index/archive/search），行为未改。

## 新写

本轮新增的都是**验证层**，不触碰落库逻辑：

- `examples/selftest.py`：现场合成最小材料库（含字节重复与同名变体），真实调用 `run_case.py`；
  正例断言 18 项，另写 `run.log` / `journal.jsonl` / `result_snapshot.sha` 三件套。
- `eval/metrics.py`：独立重算 16 项（重算哈希、比对磁盘集合、解析 operations.jsonl、核对回滚覆盖），
  不 import 被测脚本。
- `eval/rubric.json`、`templates/checklist.json`、`references/blocked-reasons.md`、
  `scripts/pack.py`、`README.md`、`WORKLOG.md`。

## 未验证

1. **平台真实 `case.json` 未见过**：只按别名表兼容；字段名不同会走 `case_missing_or_unparsable` 或全部落 `year_unknown`。
2. **`result.json` 字段未与官方样例对齐**：本包为最小集，官方契约可能要求额外字段或不同枚举。
3. **只在合成材料上跑过**：真实 PDF/DOCX/XLSX、无权限目录、深层目录树、中文与特殊字符文件名均未验证。
4. **扫描件不读正文**：`text_readable=false` 只做哈希入库，未接 OCR。
5. **`metadata[].dest` 与 `library[].dest` 命名不一致**（源相对路径 vs 入库路径），已在 `references/output-contract.md` 标注；是否与官方契约冲突未知。
6. **`version_relations.groups` 不含 `exact_duplicate`**：字节重复只体现在 `manifest.csv.duplicate_of`；版本链只认版本标记与 mtime，语义级"谁改了什么"未判断。
7. **拒绝码非入口字段**：入口不输出 `reason.code`，码由 selftest 依证据归类，尚未与平台错误码对照。
8. **未在多材料根目录场景验证**：`materials` 传数组时相对路径去重与跨根同名文件未测。

## 本轮可复核迭代（2.0.3）

元数据侧车按同名文件名抢先匹配，跨目录 DOI/题名可能错绑。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-2bfd9194 python3 examples/sidecar_identity_test.py
python3 examples/sidecar_identity_test.py
python3 examples/selftest.py
```


## 本轮可复核迭代（2.0.5）

- `verify_library.py`：duplicate_of 与 supersedes 版本链一致性机检（悬空/异内容/同内容/循环）。
- `scripts/gain_tool.py`：measure/compare/inject（同 case_id + 同 input_fingerprint 才比较）。
- 新增 `examples/consistency_gain_test.py`（12 项本地检查，非官方评分）。

```bash
python3 examples/consistency_gain_test.py
python3 examples/sidecar_identity_test.py
python3 examples/selftest.py
```


## v2.0.5 复核说明

按材料根目录匹配元数据。重复行或多个索引同时命中时不自动绑定，同名文件不靠文件名猜测。请核查 sidecars 中的 duplicates 和 ambiguous_names。正文首个 DOI 与元数据不同时写入冲突表，首个 DOI 可能只是参考文献，须回查首页。
