# 三层漏斗抽样模型

> 采购审计风险导向自动筛选工具 | Python + openpyxl

## 概述

三层漏斗抽样模型是采购审计中的风险导向抽样方法，通过三层递进筛选，从海量采购台账中自动识别高风险项目，生成审计抽样建议。

### 输入准备

不同用户的采购台账字段不同，在 `config.py` 中定义字段对应关系：

```python
COLUMN_MAPPING = {
    "seq":      0,   # 序号       — 必须
    "category": 1,   # 采购标的   — 输出展示用
    "time_num": 2,   # 日期       — 可选
    "year":     3,   # 年度       — 必须，用于频次统计
    "method":   4,   # 采购方式   — 必须，用于评分和规则
    "amount":   5,   # 金额(万元)  — 必须，用于评分和规则
    "supplier": 6,   # 供应商名称  — 必须，用于集中度分析
    "remark":   7,   # 备注       — 可选，用于时效异常和R8/R12规则
}
```

**提示：你只需将上述索引值改为你台账的实际列顺序即可运行。**

```
原始台账 ─▶ 第一层：硬性筛选 ─▶ 第二层：风险评分 ─▶ 第三层：规则引擎 ─▶ 分层抽样清单
                                     (100分制)          (12条规则)
```

## 快速开始

```bash
# 安装依赖
pip install -r requirements.txt

# 1. 将采购台账Excel放入工作目录
# 2. 编辑 procurement_audit/config.py 中的 COLUMN_MAPPING，
#    按你的实际台账列顺序配置字段映射
# 3. 如果台账表头行数不是3行，在 load_ledger() 中调整 header_rows

# 运行分析
python -m procurement_audit.tiered_sampling --input 台账.xlsx --output 结果.xlsx

# 或通过环境变量
export PROCUREMENT_SRC=台账.xlsx
export PROCUREMENT_DEST=结果.xlsx
python -m procurement_audit.tiered_sampling
```

## 输出

| Sheet | 内容 |
|:------|:-----|
| 全量风险评分 | 每条记录5维度评分 + 12条规则命中 + 风险等级 |
| 高危项目清单 | 红色标注，高风险项目明细 |
| 异常规则命中明细 | 每规则的命中次数 + 合计金额，含一票直达标注 |
| 抽样建议清单 | 最终抽样结果（高风险100% + 中风险30% + 低风险10%） |

## 风险评分（100分制）

- **金额系数** 35分 — ≥500万 = 35分，≥200万 = 25分
- **采购方式** 25分 — 单一来源/直接采购最高风险
- **供应商集中度** 15分 — 同供应商同年度≥5次
- **频次异常** 15分 — 高频次关联交易排查
- **时效异常** 10分 — 备注含"滞后/补签/先实施"

## 规则引擎

4条**一票直达**（触发即强制检查）：
- R1 应招未招 / R4 围标嫌疑 / R6 新供应商大额 / R12 先实施后招标

8条**加分规则**（提升抽样优先级）：
- R2 拆分嫌疑 / R3 化整为零 / R5 关联交易 / R7 单一来源高频
- R8 价格异常 / R9 无竞争采购 / R10 反复采购

## 项目结构

```
procurement-audit-workflow/
├── README.md
├── LICENSE
├── requirements.txt
├── .gitignore
├── docs/
│   └── 01_sampling_methodology.md   # 完整方法论文档
└── procurement_audit/                # Python 包
    ├── __init__.py
    ├── config.py                     # 可配置参数（权重/阈值/规则）
    ├── risk_scoring.py               # 第二层：风险评分模型
    ├── rule_engine.py                # 第三层：异常规则引擎
    └── tiered_sampling.py            # 主程序 + CLI 入口
```

## 自定义配置

编辑 `procurement_audit/config.py`：

```python
# 修改金额阈值和分数
AMOUNT_THRESHOLDS = [(500, 35), (200, 25), (100, 15)]

# 修改抽样比率
MID_RISK_SAMPLE_RATE = 0.3   # 中风险 30%
LOW_RISK_SAMPLE_RATE = 0.1   # 低风险 10%

# 修改规则阈值
RULE_AMOUNT_BIG = 200        # "大额"定义（万元）
```

## 许可证

MIT
