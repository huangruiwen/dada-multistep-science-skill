# 六阶段详细规格与产物字段

本文件给出每个阶段的输入、输出 JSON 字段与不变量，供审计与复现。

## 阶段总览

```
case.json + task.md + 原始数据
        │
  [0] 理解契约 → options.json / rules.json / fieldmap.json
        │
  [1] ingest   → ingest.json      原始快照 + 类型识别
        │
  [2] profile  → profile.json     缺失/重复/异常 + quality_flags
        │
  [3] clean    → clean.json       清洗后行 + changelog + outlier_flags
        │
  [4] analyze  → analysis.json    描述/检验/前提校验/回归 + Holm
        │
  [5] plots    → charts/*.svg + chart_manifest.json  选图理由
        │
  [6] validate → validation.json  内部一致性自检
        │
  [6] build    → result.json      契约字段 + 全部证据 + 来源溯源
```

每个阶段产物都含 `schema_version`、`stage`、`generated_at`、`tool`，便于
版本核对。阶段之间通过 `--in` 传递，形成不可跳过的证据链。

## [1] ingest.json

- `source`: `source_path`（绝对路径）、`format`、`n_rows`、`n_columns`，
  以及 `encoding`/`delimiter`/`table`/`all_tables` 等格式细节。
- `columns`: 列名列表（保序）。
- `detected_types`: {列: empty|integer|float|categorical}，阈值 0.9。
- `raw_snapshot_first5`: 原始行前 5 条，**未做任何修改**。
- `rows`: 全部原始行（dict 列表）。
- 不变量：`len(rows) == source.n_rows`；原始文件不被写入。

## [2] profile.json

- `columns[col]`: `{type, missing:{n_missing,row_indices,pct_missing}, ...}`。
  数值列另含 `describe` 与 `outliers_iqr`；类别列含 `n_unique`、`top_values`。
- `duplicates`: `{n_duplicate_groups,n_extra_rows,groups:[{key,row_indices}]}`。
- `quality_flags`: 统一的问题清单（check/column/n/pct/severity）。
- 不变量：基于 ingest 的 rows，不改动数据。

## [3] clean.json

- `rules_applied`: 实际使用的规则字典。
- `rows_before` / `rows_after`: 行数。
- `changelog`: 每步 `{step,rule,rows_before,rows_after,...}`；缺失步骤含
  `detail`（策略/填充值/行号）。
- `outlier_flags`: 每个数值列的 IQR 结果（ fences + 标记行），值本身不变。
- `rows`: 清洗后行。
- 不变量：`rows_after == len(rows)`；每个 changed 步骤都有行号或计数。

## [4] analysis.json

- `numeric_columns` / `categorical_columns`: 按 clean 的类型划分。
- `results.descriptive[col]`: 描述统计。
- `results.normality[col]`: 偏度/峰度筛查（flag: compatible_with_normal /
  non_normal）。
- `results.association["x ~ y"]`: `{pearson, spearman}`。
- `results.group_comparisons[i]`: `{group_column,value_column,levene,
  test,robust_alternative}`；`test.group_summary` 统一给出每组统计。
- `results.contingency[i]`: 列联表 + 卡方。
- `results.regression[i]`: `{x,y,model}`。
- `results.multiple_comparison`: Holm-Bonferroni 校正（多检验时）。
- 不变量：所有可用检验都带 `assumptions`；失败项带 `available:false`+reason。

## [5] chart_manifest.json

- `charts[i]`: `{file,type,columns,selection_reason,data_consistency}`。
- 不变量：每个 `.svg` 都有对应条目；`columns` 存在于 clean.columns。

## [6] validation.json

- `checks`: `{check,ok,detail?}` 列表；覆盖阶段血缘、描述统计非空、
  相关系数范围、p 值范围、质量标记传递。
- `ok`: 全部通过为 true。

## [6] result.json

见 `output-contract.md`。

## 复现方法

保存全部产物与输入即可复现：用相同 Python 版本（tools 记录于各产物 `tool`
字段）重跑命令，逐阶段 diff JSON。由于工具无随机性（不采样、不随机种子），
相同输入产生相同结果。
