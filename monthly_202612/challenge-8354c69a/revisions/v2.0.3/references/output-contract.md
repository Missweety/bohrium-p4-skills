The task's actual case.json output_contract, names and types are authoritative. Adapt output to that contract rather than returning schema descriptors. Include original case_id, honest ok/partial/blocked status, numerical observations and uncertainty, source file+sheet/cell/page/row, methods and parameters, anomalies and competing explanations, verification and next experiment. Paths must name real artifacts. For missing original inputs, ambiguous thresholds, unavailable tools or incomplete cases, mark affected fields and status partial; never populate missing data with guesses. A helper inventory does not establish scientific validity.

## 以下字段未经官方样例确认

本包**没有**拿到平台真实样例的 `result.json` 与真实数据文件，下列内容按题面描述与自定合成夹具
推定，接真机前需逐一核对：

1. `output_contract` 的形态（本包同时写 `output_contract_fields` 映射，兼容数组/对象/Schema 三种题面写法）。
2. `analysis_type` 的合法取值（本包会写 `curves` / `tables` / `workbooks` / `classification`）。
3. `metrics[]` 的元素结构（本包为 `{id, source, rows, n, x_column, y_column, first, last, peak_y, slope, ...}`）。
4. `anomalies[].type` 的取值集合（本包用 `point_deviation` / `cohort_outlier` / `break` / `saturation`）。
5. `causes[]` 是否需要 `support` 数组（本包每条都带）。
6. `verification[]` 是字符串数组还是对象数组（本包为字符串数组）。
7. `classification` 的字段名（本包用 `status/file/runs/summary/note`）。
8. `workbooks[]` 的 `formula_cells` 与 `cached_values_missing` 命名。
9. `artifacts` 是对象还是数组（本包为 `{name: relative_path}` 对象）。
10. 平台是否要求 `report.md` 与 `anomaly_list.csv` 必须存在（本包在曲线路径下必产）。
