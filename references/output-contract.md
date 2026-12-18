# result.json 结构与字段来源约定

`result.json` 是唯一 graded 主产物。由 `analyze.py build` 生成骨架，Agent
按本文件核对与补充。

## 顶层字段（必须存在）

| 字段 | 含义 | 来源 |
|-|-|-|
| `case_id` | 案例标识 | `case.json` 的 `case_id`/`id`/`caseId` |
| `<契约字段...>` | `output_contract` 声明的每个字段 | 由 `--map` 指向证据路径自动回填，或 Agent 显式计算 |
| `status` | `ok` / `partial` | validation.ok 且无未解析字段 → ok；否则 partial |
| `sources` | 每阶段输入来源 | 各阶段 artifact 的 `source` |
| `uncertainty` | 缺失/失败/无法解释项列表 | Agent + build 自动填充 |
| `change_records` | 清洗规则变更台账 | clean.changelog 汇总 |
| `field_provenance` | 每个契约字段的证据路径 | build 自动记录 `{path, resolved}` |
| `artifacts` | 六阶段全部证据 | ingest/profile/clean/analysis/validation/chart_manifest |
| `output_contract` | 契约原文 + 声明字段 + 未解析字段 | case.json |

## 契约字段识别

`build` 按以下顺序在 case.json 中找契约：`output_contract` →
`outputContract` → `contract` → `output_schema` → `result_schema`，并在
`task` 对象内再找一次。字段名单支持：字符串列表、`{fields:[...]}`、
`{required:[...]}`、`{properties:{...}}`、`{columns:[...]}`。

## 填充优先级

1. `--map fieldmap.json` 中 `field_map[字段]` 指定的点分路径（相对 artifacts）。
   例：`analysis.results.group_comparisons.0.test.p_value`，数组用 0-based 索引。
2. 若字段命中 artifacts 顶层键（如某分析结果的同名键），直接取用。
3. 否则置 `null`，写入 `unresolved_fields` 与 `uncertainty.not_available`，
   并把 `status` 降为 `partial`。

因此，**契约字段解析为空不是失败，而是"诚实的未解析"**；正确做法是补
`--map` 或显式计算后重建，或在 uncertainty 说明为何不可得。

## 常见字段的证据路径速查

| 契约字段语义 | 建议映射路径 |
|-|-|
| 组均值 | `analysis.results.group_comparisons.0.test.group_summary` |
| 均值差 | `analysis.results.group_comparisons.0.test.mean_difference` |
| p 值 | `analysis.results.group_comparisons.0.test.p_value` |
| 校正后 p | `analysis.results.multiple_comparison.results.0.p_adjusted` |
| 方法名 | `analysis.results.group_comparisons.0.test.method` |
| 相关系数 r | `analysis.results.association.<x ~ y>.pearson.r` |
| 回归斜率 | `analysis.results.regression.0.model.slope` |
| 清洗后行数 | `clean.rows_after` |
| 缺失统计 | `profile.columns.<col>.missing` |
| 异常值标记 | `clean.outlier_flags.<col>` |
| 质量标记 | `profile.quality_flags` |
| 图表清单 | `chart_manifest`（放入 artifacts 目录即可） |

> 注意 `<x ~ y>` 这类含空格的键在点分路径中作为单段处理（工具按 `.` 分段），
> 若键本身含点号请避免在路径中使用，改为 Agent 显式赋值并在
> `field_provenance` 记录来源。

## 完整性自查（提交前逐条通过）

1. `case_id` 与输入一致。
2. 契约字段数量 == `output_contract.declared_fields` 数量，且都非"键缺失"。
3. `output_contract.unresolved_fields` 为空，或每项都在 `uncertainty` 有条目。
4. `status` 与 validation、解析情况一致。
5. `field_provenance` 覆盖所有非 null 契约字段。
6. `change_records` 行数变化与 clean 的 `rows_before/rows_after` 一致。
7. `artifacts` 含 ingest/profile/clean/analysis/validation 与图表清单。
8. 正文/报告数字与 artifacts 完全一致；无凭证信息。
