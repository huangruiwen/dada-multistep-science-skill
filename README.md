# DADA — 多步骤科研数据分析 Skill

**DADA = Data Analysis with Documented Evidence.** 这是一套零第三方依赖的
多步骤科研数据分析流程，把「原始数据 → 可复核报告」的每一步都变成带规则、
带日志、带来源的独立产物。

## 为什么需要它

科研 Agent 拿到的是一张原始表 + 一句话需求，而不是干净的编程题。常见失败：
不知道读到哪列、清洗悄悄丢了行、统计量算对但口径错了、只剩结论没有证据、
出错后无法定位。DADA 用固定六阶段流水线 + 强制证据链解决这些问题：

- **输入/输出固定**：case.json 定义输入与输出契约，`result.json` 逐字段回填。
- **过程可复核**：每一阶段的 JSON 产物保留原始快照、规则、行数变化和日志。
- **数字可回算**：`field_provenance` 记录每个契约字段来自哪条证据路径。
- **异常不掩盖**：缺失/异常/失败检验写入 `uncertainty`，不以推测填充。

## 目录结构

```
SKILL.md                     # 主入口（评测器加载此文件）
README.md                    # 本文件：使用与方法说明
SUBMISSION.md                # 参赛说明：好任务/好作品/好效果
GITHUB_URL.txt               # 公开作品链接（第一行）
scripts/
  statlib.py                 # 纯标准库统计引擎（描述/检验/前提校验/回归）
  analyze.py                 # 六阶段流水线 CLI：ingest/profile/clean/analyze/validate/build
  plotlib.py                 # 零依赖 SVG 绘图原语
  make_plots.py              # 规则化选图 + 选图理由清单
references/
  stats-decision.md          # 统计方法选择决策规则
  chart-selection.md         # 图表选型规则与反模式
  anomaly-playbook.md        # 异常与失败处置手册
  output-contract.md         # result.json 结构与字段来源约定
  workflow.md                # 六阶段详细规格与产物字段说明
assets/
  report_template.md         # 组会可用报告模板（强制数字同源）
examples/
  minimal_example.md         # 最小可运行示例（标注为示例，非正式案例结果）
```

## 环境依赖

- Python 3.8+（仅标准库：`csv`、`json`、`sqlite3`、`math`、`statistics`、
  `collections`、`argparse`）。**无需** numpy / pandas / scipy / matplotlib。
- UTF-8 文本文件。SQLite 数据库用 Python 内置 `sqlite3` 以只读方式打开。
- 图表为纯 SVG，任意浏览器可打开；如需 PNG/PDF 请外部转换。

## 完整调用步骤

从提交包根目录运行（用绝对路径指向脚本更稳妥）：

```bash
S=scripts
W=/app/output                 # 或你自己的输出目录
mkdir -p "$W/charts"

# 0. 阅读 /input/case.json 与 task.md，写 options.json（见 SKILL.md）与 rules.json
# 1. 导入（快照 + 字段类型识别）
python $S/analyze.py ingest --input /input/data.csv --out $W/ingest.json
#    数据库：--input db.sqlite --table measurements
# 2. 画像（缺失/重复/异常）
python $S/analyze.py profile --in $W/ingest.json --out $W/profile.json
# 3. 清洗（按 rules.json，产出变更台账）
python $S/analyze.py clean --in $W/ingest.json --rules rules.json --out $W/clean.json
# 4. 分析（描述统计 + 假设检验 + 前提校验 + 回归）
python $S/analyze.py analyze --in $W/clean.json --options options.json --out $W/analysis.json
# 5. 作图（规则化选型 + 选图理由）
python $S/make_plots.py --clean $W/clean.json --analysis $W/analysis.json --outdir $W/charts
# 6. 自检 + 生成最终 result.json
python $S/analyze.py validate --in $W/analysis.json --profile $W/profile.json --out $W/validation.json
python $S/analyze.py build --case /input/case.json --dir $W --map fieldmap.json --out $W/result.json
```

完成后 `result.json` 应满足：`status` 正确、`output_contract.unresolved_fields`
为空、每个契约字段在 `field_provenance` 有来源、`uncertainty` 如实列出所有
无法解释或失败项。详见 `references/output-contract.md`。

## 输入输出解释

- **options.json 的四个键**：`group_comparisons`（分组比较）、`correlations`
  （相关）、`regression`（回归）、`contingency`（列联表，需脚本外构造计数表时
  在报告中说明）。只写任务真正需要的分析。
- **rules.json**：`missing` 按字段类型指定填补策略，`duplicates` 是否去重，
  `outliers` 默认 `keep_with_flag`。所有策略都会被记录进 `change_records`。
- **result.json**：`case_id` + 契约字段 + `status`/`sources`/`uncertainty`/
  `change_records`/`field_provenance`/`artifacts`。`artifacts` 内含六阶段全部
  证据，评审可据此逐项复算。

## 关键方法

1. **先检验前提再选检验**：Levene 方差齐性 → 决定 Student / Welch t 检验；
   正态性/样本量 → 决定是否改用 Mann-Whitney / Kruskal-Wallis。
2. **多重比较校正**：一次分析跑多个检验时用 Holm-Bonferroni 调整 p 值。
3. **异常值保守处理**：IQR 规则只标记不删除，除非任务或数据字典明确授权。
4. **图表与统计同源**：箱线图的中位数/四分位、散点图的点都来自清洗后同一批值。
5. **数字回填可溯源**：契约字段通过 `fieldmap.json` 指向证据路径，自动记录来源。

## 适用场景与限制

- 适用：中小规模表格数据（约 ≤10^5 行）、实验记录、UCI 风格数据集
  （Iris/Wine/Concrete）、SQLite 单表查询、组会级统计报告。
- 不适用：因果推断、多重插补、抽样权重校正、超大规模分布式数据、
  出版级矢量排版。
- 正态性检验为基于偏度/峰度的筛查（近似 K²），不是严格的 Shapiro-Wilk；
  n<8 时工具会返回警告，请结合 QQ 图与领域判断。

## 失败自查清单

- [ ] `case.json` 的 `output_contract` 每个字段都在 `result.json` 中？
- [ ] `output_contract.unresolved_fields` 为空？
- [ ] `status == "ok"` 且 `validation.ok == true`？
- [ ] 清洗前后行数与 `change_records` 一致，无静默丢行？
- [ ] 每个报告的统计量都能在 `analysis.json` 找到并带前提校验？
- [ ] 图表 `chart_manifest.json` 的选图理由与数据一致？
- [ ] `uncertainty` 覆盖所有缺失/失败/无法解释项？
- [ ] 任何文件都不含账号凭证或 API Key？
