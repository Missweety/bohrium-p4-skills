# 验收清单（逐项可勾选）

运行目录：`SKILL_DIR=/skills/weekly-skill`，产物 `/app/output`，工作区 `/app/work`。

## A. 运行前

- [ ] `/input/case.json` 可解析（不是空文件、不是 HTML）。
- [ ] `/input` 下至少有一个论文材料：`.pdf` / `.txt` / `.md` / `.docx` / `.html` / `.tex`。
- [ ] 记下 case_id：`python3 -c "import json;print(json.load(open('/input/case.json')).get('case_id'))"`。

## B. 一条命令跑完

```bash
python3 $SKILL_DIR/scripts/run_case.py --input /input --out /app/output --work /app/work
```

通过判据（缺一即不通过）：

- [ ] 退出码为 0（含失败场景，脚本自身不抛异常）。
- [ ] stdout 只有一行 JSON，含 `status` / `nanopublications` / `four_elements_rate` / `validation`。
- [ ] `/app/output/result.json` 存在且可 `json.load`。
- [ ] `result.json` 含 `output_contract` 中所有字段；`output_contract.missing` 为空。
- [ ] `result.json.sources` 非空且带 sha256（`not_available` 只允许出现在缺失的可选文件上）。

## C. 内容质量

- [ ] `reading_result.four_elements.rate` = 1.0（每条都含 assertion/provenance/publication/pubinfo）。
- [ ] 每条 `provenance.quote` 能在 `paper.txt` 对应页逐字命中（见 base_vs_skill.md M2 脚本）。
- [ ] 每条 `provenance.location` 的 page/col/block/sentence 均为整数，且 block 能在该页定位。
- [ ] `assertion.predicate.uri` 全部来自 `resources/predicate_vocab.json`；越界项只出现在
      `external_evidence.unmapped_candidates` 或 `assertion.predicate.id=unmapped`，且带原因。
- [ ] `validation.json.summary.failed` = 0 且 `errors` = 0；非零时 status 必须是 `partial`。
- [ ] 每条 `confidence.grade` ∈ {high, medium, low} 且有 `basis` 列表；high 不得用于
      `has_property` / `reports` / 模糊措辞。
- [ ] 没有把摘要/标题/参考文献当成断言（抽查 `section` 字段与 `quote` 内容）。

## D. 独立自检（不要只看脚本自己的 summary）

```bash
python3 $SKILL_DIR/scripts/selfcheck.py --result /app/output/result.json --text /app/output/paper.txt
```

- [ ] 退出码 0，输出 `"verdict": "clean"`。
- [ ] 反向验证（必须失败）：删掉某条的 `provenance.quote` 后重跑，退出码应为 1。

## E. 失败场景

- [ ] 空输入目录：`status=failed`，`limits` 说明原因，退出码 0。
- [ ] 扫描版 PDF（无文本层）：`status=failed` 或 `partial`，`limits` 明说 OCR 不可用，退出码 0。
- [ ] 论文无法定位到任何断言：`status=partial`，`nanopublications` 为空数组而不是编造条目。

## F. 交付卫生

- [ ] `outputs/` 根目录只有 `demo/` 与 `README.md`；`demo/` 文件首行标注“示例，非官方固定案例结果”。
- [ ] 无 `__pycache__`、无软链、无 `.DS_Store`。
- [ ] 单文件 ≤ 500KB，总文件数 ≤ 50。
- [ ] `NOTES.md` 记录的断言数、四要素齐全率、校验结果与实际产物一致（可直接复制 stdout）。
