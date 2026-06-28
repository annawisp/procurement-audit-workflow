"""
第二层：风险评分模型（100分制）
==============================
5维度评分：金额(35) + 采购方式(25) + 供应商集中度(15)
          + 频次异常(15) + 时效异常(10)
"""

from . import config


def score_amount(amount: float) -> int:
    """金额系数评分（满分35）"""
    for threshold, score in config.AMOUNT_THRESHOLDS:
        if amount >= threshold:
            return score
    return config.AMOUNT_LOW_SCORE


def score_method(method: str) -> int:
    """采购方式评分（满分25）"""
    method_lower = method.lower()
    for keyword, score in config.METHOD_SCORES.items():
        if keyword.lower() in method_lower:
            return score
    # 部分采购方式是组合描述，再检查一次
    if "邀" in method_lower:
        return 20
    if "竞争" in method_lower:
        return 15
    if "询" in method_lower:
        return 10
    if "竞" in method_lower:
        return 8
    return config.METHOD_UNKNOWN_SCORE


def score_supplier_concentration(year_count: int) -> int:
    """供应商集中度评分（满分15）"""
    for threshold, score in config.SUPPLIER_CONCENTRATION:
        if year_count >= threshold:
            return score
    return config.SUPPLIER_LOW_SCORE


def score_frequency(year_count: int) -> int:
    """频次异常评分（满分15）"""
    for threshold, score in config.FREQ_THRESHOLDS:
        if year_count >= threshold:
            return score
    return config.FREQ_LOW_SCORE


def score_time_anomaly(remark: str) -> int:
    """时效异常评分（满分10）"""
    for kw in config.TIME_ANOMALY_KEYWORDS:
        if kw in remark:
            return config.TIME_ANOMALY_SCORE
    return 0


def calculate_risk_score(
    amount: float,
    method: str,
    year_count: int,
    remark: str,
) -> int:
    """计算综合风险评分（0-100）"""
    return (
        score_amount(amount)
        + score_method(method)
        + score_supplier_concentration(year_count)
        + score_frequency(year_count)
        + score_time_anomaly(remark)
    )


def determine_risk_level(
    total_score: int,
    is_one_ticket: bool = False,
) -> str:
    """确定风险等级"""
    if total_score >= config.HIGH_RISK_THRESHOLD or is_one_ticket:
        return "🔴高风险"
    if total_score >= config.MID_RISK_THRESHOLD:
        return "🟡中风险"
    return "🟢低风险"
