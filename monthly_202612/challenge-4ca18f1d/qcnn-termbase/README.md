# 量子卷积分类术语库

## 评测入口

`python3 src/reproduce.py --input-root /app/input --out /app/output` 发现公开案例并按 C01–C03 输出。也可传单个 `--input`。任务说明和输出要求从案例的相对路径读取。原始引用路径和语料可用性以本次输入为准，补用冻结材料时在 run-log.json 标明材料角色。自动模式从现有领域词表定位术语，并从本次材料找双语证据。它的范围限于量子卷积分类，不作跨领域术语判断。

无输入时，运行 `python3 src/reproduce.py --out <临时输出目录>` 会使用随包冻结的 QCNN 三案。历史 C02 独立 Agent 复跑另存在 `records/C02-independent/`。

面向 QCNN 分类论文中的量子线路、编码与池化，将每个中英术语绑定到独立可回查的文献位置。运行器使用 Python 3.10+ 标准库，三案离线可复跑。

- `resources/sources.json` 和 `resources/cards.json` 保存来源标识及短摘。定义与适用边界为本项目整理，引用范围只覆盖来源条目里声明的部分。
- `cases/*/input.json` 中 C01/C03 的旧表是注明用途的测试旧表，C02 输入只有概念主题及材料。已实际积累的术语表为 `records/C03/terms.json`。
- `manifest.sha256` 固定三份公开任务候选输入和来源卡。当前是本地冻结候选，正式公开时间和线上版本还未登记。
- `records/curator-proposals.json` 记录整理阶段提议。它与案例输入分开，出题材料只提供概念主题和来源。复跑记录注明提议来自文献核查，没做无 Skill 的同条件 Agent 对照。

## 复跑留档

从本目录运行。下方命令使用随包留档的文献审查提议，用于核对已有成果的可复现性。

```bash
python3 scripts/run_cases.py --input cases/C03/input.json --proposals records/curator-proposals.json --out /tmp/qcnn-terms-C03
python3 eval/verify.py --case C03 --out /tmp/qcnn-terms-C03
```

将两处 C03 同时改为 C01 或 C02，可复跑对应模式。独立核验检查哈希、文献入口、双语证据、ID、合并去向和七类交付记录。概念等价性由文献语境和人工说明支撑。

## 从新材料建表

按 `SKILL.md` 读取本次案例的来源卡和概念要求，先从这些材料生成新的提议文件，再将其路径传给 `--proposals`。验证 C02 建表能力时，建表阶段只提供公开案例输入和来源材料。已有提议与结果留给复核阶段，复核时分别保存本次提议、原始输出和修订记录。
