# 异常与失败处置手册

原则：**识别 → 记录 → 显式说明**。宁可 `status: partial` + 清楚的
`uncertainty`，也不要静默跳过或编造数据。

## 数据导入

| 症状 | 处置 |
|-|-|
| 输入路径不存在 | `ingest` 报错。在 `result.json.uncertainty` 写入确切路径与"文件未找到"；不要虚构数据。 |
| 编码错误 | `ingest` 依次尝试 utf-8-sig / utf-8 / gbk / latin-1；全失败则记录失败，不猜编码。 |
| CSV 分隔符未知 | `ingest` 用 Sniffer 猜测，常见分隔符回退；在 `ingest.source.delimiter` 核对。 |
| JSON 结构不认识 | `ingest` 尝试 rows/data/records 包装键与"列向量"结构；都不匹配时返回空并注明，人工核对。 |
| SQLite 无表 / 打不开 | 只读模式打开；列出发现的表。无可用表则 `status: partial`。 |
| 指定 `--table` 不存在 | 报错；用 `ingest.source.all_tables` 查看实际表名后重试。 |

## 字段对齐

| 症状 | 处置 |
|-|-|
| 任务提到的列不存在 | 不要偷偷用相似列替代。在 `uncertainty` 记录缺失列名，分析现有列。 |
| 字段名不一致（多表） | 在 `report.md` 写字段映射表（来源列 → 统一列），逐表 ingest 后再合并。 |
| 类型混淆（数值存成文本） | 核对 `detected_types`；若为 categorical 但应为数值，说明并重 ingest/记录 cast，不静默强转。 |
| 单位/量纲差异 | 在 `report.md` 写明单位与换算系数；换算写入 `change_records`。 |

## 清洗

| 症状 | 处置 |
|-|-|
| 缺失值 | 按数据字典选 mean/median/mode/zero/keep；`missing_actions` 记录策略、填充值、行号。无字典时默认保守并在报告说明。 |
| 重复行 | 默认 `drop_exact`；`changelog` 记录删除行号。若重复可能是真实重复测量，改为保留并说明。 |
| 异常值 | IQR 规则默认 `keep_with_flag`，写入 `outlier_flags`。仅当明确授权才 `remove`。 |
| 去重/填补后行数异常 | 若 `rows_after` 远小于预期，停止并检查规则，不要带着错误清洗继续分析。 |
| 除零 / 零方差 | statlib 返回 `available:false` + reason；如实报告，不给无意义数值。 |

## 统计检验

| 症状 | 处置 |
|-|-|
| 正态性筛查 `non_normal` | 主检验改用 Mann-Whitney / Kruskal-Wallis；写明前提不满足。 |
| Levene p<0.05 | 用 Welch t 而非合并方差 t；写明方差不齐。 |
| 任一组 n<8 | 正态近似不可靠；以非参数检验为主并注明小样本。 |
| 卡方 min expected<5 | 报告警告；考虑合并稀疏类别（须记入 change_records），否则不下强结论。 |
| 多个检验 | 用 Holm-Bonferroni 调整 p；不要用未校正 p 断言显著性。 |
| 结果矛盾 | 两种口径都报告，写入 `uncertainty` 说明分歧。 |
| Pearson 与 Spearman 不一致 | 检查散点图与异常点；说明可能的非线性或离群影响。 |

## 可视化

| 症状 | 处置 |
|-|-|
| 某列无有效值 | 图函数返回"No valid values"提示；删除该图并在 `uncertainty` 说明。 |
| 图与统计 n 不符 | 核对是否用了未清洗数据；重建图，不要保留不一致的图。 |
| 图无法解释或误导 | 删除并在 `uncertainty` 记录，绝不留误导性图形。 |

## 输出构建

| 症状 | 处置 |
|-|-|
| `validation.ok == false` | 回到对应阶段修复后再 build；不要在失败自检上出最终结果。 |
| 契约字段无法解析 | `build` 将该字段置 null 并列入 `unresolved_fields` + `uncertainty`；用 `--map` 指向正确证据路径后重建。 |
| 状态把握不足 | 设 `status: partial` 并说明限制，不要虚报 `ok`。 |
| 禁止内容 | 任何输出文件都不得出现账号凭证或 API Key；提交前全局检查。 |

## 诚实表述模板

> "字段 X 在任务中被引用，但输入数据不含该列（见 ingest.columns）。未做
> 推测填补；相关分析未执行，对应 output_contract 字段置 null 并在
> uncertainty 标注 not_available。"

> "IQR 规则在 measure 列标记 3 个离群值（见 outlier_flags.measure）。按保守
> 策略保留未删除；Welch t 检验在主分析与剔除离群的敏感性分析中均显著，
> 结论稳健。"
