"""
三层漏斗抽样模型 - 可配置参数
=============================
所有权重、阈值、规则在此统一配置。
"""
import os

# ========== 路径配置 ==========
# 可通过环境变量覆盖，如：
#   export PROCUREMENT_SRC=台账.xlsx
#   export PROCUREMENT_DEST=结果.xlsx
SRC_PATH = os.environ.get("PROCUREMENT_SRC", "台账.xlsx")
DEST_PATH = os.environ.get("PROCUREMENT_DEST", "审计抽样结果.xlsx")

# ========== 列映射配置 ==========
# 不同用户的采购台账列顺序不同，在此定义各字段对应的列索引（从0开始）。
# 非必填字段设为 None，不影响运行。
# 修改此映射即可适配任意格式的采购台账。
COLUMN_MAPPING = {
    "seq":      0,   # 序号       — 必须，非空行被跳过
    "category": 1,   # 采购标的   — 用于输出展示
    "time_num": 2,   # 日期       — 可选，暂未用于评分
    "year":     3,   # 年度       — 必须，用于供应商频次统计
    "method":   4,   # 采购方式   — 必须，用于评分和规则
    "amount":   5,   # 金额(万元)  — 必须，用于评分和规则
    "supplier": 6,   # 供应商名称  — 必须，用于集中度和频次分析
    "remark":   7,   # 备注       — 可选，用于时效异常评分和R8/R12规则
}

# ========== 评分权重（总分100）==========

# ① 金额系数（35分）
AMOUNT_THRESHOLDS = [
    (500, 35),   # >= 500万
    (200, 25),   # >= 200万
    (100, 15),   # >= 100万
]
AMOUNT_LOW_SCORE = 5  # < 100万

# ② 采购方式系数（25分）
METHOD_SCORES = {
    "单一来源": 25,
    "直接采购": 25,
    "邀请招标": 20,
    "竞争性谈判": 15,
    "询比采购": 10,
    "询价": 8,
    "竞价": 8,
    "公开招标": 5,
}
METHOD_UNKNOWN_SCORE = 10

# ③ 供应商集中度（15分）
SUPPLIER_CONCENTRATION = [
    (5, 15),   # >= 5次/年
    (3, 10),   # >= 3次/年
]
SUPPLIER_LOW_SCORE = 5

# ④ 频次异常（15分） — 同供应商同年度笔数
FREQ_THRESHOLDS = [
    (5, 15),   # >= 5次
    (3, 10),   # >= 3次
]
FREQ_LOW_SCORE = 5

# ⑤ 时效异常（10分）
# 从备注重匹配以下关键字
TIME_ANOMALY_KEYWORDS = ["滞后", "补签", "未及时", "先实施", "先执行"]
TIME_ANOMALY_SCORE = 10

# ========== 风险等级阈值 ==========
HIGH_RISK_THRESHOLD = 60   # >= 60 为高风险
MID_RISK_THRESHOLD = 40    # 40-59 为中风险

# ========== 抽样比率 ==========
MID_RISK_SAMPLE_RATE = 0.3   # 中风险 30%
LOW_RISK_SAMPLE_RATE = 0.1   # 低风险 10%

# ========== 规则引擎阈值 ==========
RULE_AMOUNT_BIG = 200     # "大额"定义（万元）
RULE_SUPPLIER_THRESHOLD = 3  # 供应商频次阈值
RULE_CONCENTRATED = 5        # 高度集中阈值（次/年）
