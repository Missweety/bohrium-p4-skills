# 目录与字段规则

## 目录模板

默认：`{project}/{year}/{doc_type}/{filename}`，可用题面 `directory_template` 覆盖，占位符仅允许
`project`、`year`、`doc_type`、`ext`、`basename`。题面给了固定目录树时**以题面为准**，本规则只做兜底。

- `project`：`case.project|project_name|project_id` → 伴随表 `project` 字段 → `project_unspecified`。
- `year`：伴随表 `year` → 文件名四位数年份 → 正文首页年份 → `year_unknown`。不按 mtime 猜发表年。
- `doc_type`：
  | 类型 | 判据（任一） |
  |-|-|
  | `paper` | 扩展名 `.pdf/.docx` 且文件名含 paper/article/manuscript/论文/正文 |
  | `data` | `.csv/.tsv/.xlsx/.json/.parquet/.h5` 或含 data/raw/measurement |
  | `protocol` | 含 protocol/sop/方案/流程 |
  | `notes` | 含 note/notes/记录/笔记/meeting |
  | `figure` | 含 figure/fig./图/plot 或图片扩展名 |
  | `supplement` | 含 supplement/supporting/补充材料 |
  | `administrative` | 含 审批/报销/合同/agreement/ethical/知情同意 |
  | `other` | 其余 |
- 文件名：保留原 basename（含中文），仅替换 `/ \ : * ? " < > |` 与控制字符为 `_`，
  去掉首尾空格与点；长度 > 180 字符时截断并追加 8 位哈希前缀。

## 版本判定

1. 先按 sha256 分**精确重复组**：同哈希一律视为同一内容，只入库一份，其余记 `duplicate_of`。
2. 再把"去掉版本标记后的同名文件"聚为**同名变体组**：标记包括
   `v1/v2/v3`、`_final`、`_draft`、`_revised`、`修订`、`终稿`、`(1)`、`copy`、`副本`。
3. 组内排序：版本号 > 文件名日期 > mtime；`latest` 取排序后最后一项。
4. 只有两项都有可读版本标记或明确日期时才写 `supersedes`；否则 `basis=insufficient_evidence`，
   两组并列保留，不删除任何文件。
5. 不根据"体积更大""路径更深"判断新旧。

## 元数据抽取优先级

1. 伴随 `metadata.csv|json|xlsx`（按 `path`/`rel_path`/`filename` 匹配）：`confidence=high`。
2. 正文首页（仅限可读文本/PDF 文字层）：标题取首个非空短行，DOI 用 `10.\d{4,}/...`，年份取首页
   出现的四位年份且需与文件名一致或有"published"上下文；`confidence=high` 仅限 DOI。
3. 文件名模式：`作者_年份_标题`、`[年份]`、`(年份)`、`DOI`、`项目号 [A-Z]{2,6}-?\d{2,6}`；
   `confidence=medium`，并在 `field_sources` 标记 `filename`。
4. 都不满足：`null` + `missing_fields`，**不推断**。

## 冲突处理

- 同一字段出现两个不同来源值：`conflicts` 记下全部值与来源，主值取优先级更高者，`basis` 写原因。
- 同名不同哈希：前者入库，后者目标名加 `__conflictN`；两者都出现在 `library` 与 `operations`。
- 伴随表里出现但目录里不存在的文件：进 `failures`，`reason=listed_but_missing`，不创建空文件。

## 权限与安全

- 符号链接不跟随（避免重复与越界），记 `skipped reason=symlink`。
- 无读权限文件记 `skipped reason=permission_denied`，不尝试 `sudo`。
- 压缩包展开前检查每个成员规范化路径必须位于展开目录内，拒绝 `../` 与绝对路径。
- 目标已存在：同哈希 → `already_present`；不同哈希 → 新名 + 冲突记录；**任何情况下不覆盖**。
- `rollback.sh` 只包含删除本次入库副本的命令，并先校验目标位于 `output/library` 下；
  不改动、不删除源文件。
