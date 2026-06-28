"""
第三层：异常规则引擎
====================
12条规则（4条一票直达 + 8条加分异常规则）
"""

from . import config


ONE_TICKET_MARKER = "(一票直达)"


def check_rules(
    amount: float,
    method: str,
    year_count: int,
    year_total: float,
    supplier_year: str,
    is_first_year: bool,
    remark: str,
) -> list:
    """
    检查所有规则，返回触发的规则列表。
    
    返回格式: [(规则编号, 规则名, 是否一票直达, 描述), ...]
    """
    triggered = []
    method_lower = method.lower()
    is_single_source = "单一" in method_lower or "直接" in method_lower

    # R1: 应招未招嫌疑（金额≥200万 + 单一来源/直接采购）
    if amount >= config.RULE_AMOUNT_BIG and is_single_source:
        triggered.append((
            "R1", "应招未招嫌疑" + ONE_TICKET_MARKER, True,
            f"金额{amount}万元，方式为{method}"
        ))

    # R2: 拆分嫌疑（同一供应商同一年度多笔小额，累计超200万）
    if year_count >= config.RULE_SUPPLIER_THRESHOLD and amount < config.RULE_AMOUNT_BIG:
        if year_total >= config.RULE_AMOUNT_BIG:
            triggered.append((
                "R2", "拆分嫌疑", False,
                f"同供应商同年度{year_count}笔，累计{year_total}万元"
            ))

    # R3: 化整为零（同一年度同供应商多笔且单笔金额靠近但不超过阈值）
    if year_count >= config.RULE_CONCENTRATED and amount < config.RULE_AMOUNT_BIG:
        triggered.append((
            "R3", "化整为零嫌疑", False,
            f"同供应商同年度{year_count}笔，单笔<{config.RULE_AMOUNT_BIG}万"
        ))

    # R4: 围标嫌疑/单一来源大额
    if amount >= config.RULE_AMOUNT_BIG and is_single_source:
        triggered.append((
            "R4", "围标/单一来源大额" + ONE_TICKET_MARKER, True,
            f"金额{amount}万元，单一来源"
        ))

    # R5: 关联交易（同供应商高频次+大额）
    if year_count >= config.RULE_SUPPLIER_THRESHOLD and amount >= config.RULE_AMOUNT_BIG:
        triggered.append((
            "R5", "关联交易嫌疑", False,
            f"同供应商{year_count}笔且单笔{amount}万元"
        ))

    # R6: 新供应商大额（台账首次出现 + 金额≥200万）
    if is_first_year and amount >= config.RULE_AMOUNT_BIG:
        triggered.append((
            "R6", "新供应商大额采购" + ONE_TICKET_MARKER, True,
            f"供应商首次出现年份{year}，金额{amount}万元"
        ))

    # R7: 单一来源高频次
    if is_single_source and year_count >= 2:
        triggered.append((
            "R7", "单一来源高频次", False,
            f"单一来源同年度{year_count}次"
        ))

    # R8: 价格异常（备注包含异常/争议）
    if "异常" in remark or "争议" in remark:
        triggered.append((
            "R8", "价格异常", False,
            f"备注含异常信息: {remark[:30]}"
        ))

    # R9: 无竞争采购（单一来源/直接采购）
    if is_single_source:
        triggered.append((
            "R9", "无竞争采购", False,
            f"采购方式为{method}"
        ))

    # R10: 反复采购（同供应商同年度≥5次）
    if year_count >= config.RULE_CONCENTRATED:
        triggered.append((
            "R10", "反复采购", False,
            f"同年度{year_count}次"
        ))

    # R11: 中标价异常（暂缺控制价数据，留空）
    # (需要控制价数据方可实现)

    # R12: 先实施后招标（从备注重判断）
    if any(kw in remark for kw in ["先实施", "先执行", "补签", "滞后"]):
        triggered.append((
            "R12", "先实施后招标" + ONE_TICKET_MARKER, True,
            f"备注含先实施/补签信息: {remark[:30]}"
        ))

    return triggered


# ========== 规则元信息 ==========

RULE_META = {
    "R1":  {"name": "应招未招嫌疑",         "type": "一票直达", "area": "㊂招标前期准备"},
    "R2":  {"name": "拆分嫌疑",             "type": "异常",     "area": "㊂招标前期准备"},
    "R3":  {"name": "化整为零嫌疑",         "type": "异常",     "area": "㊂招标前期准备"},
    "R4":  {"name": "围标/单一来源大额",    "type": "一票直达", "area": "㊄开标评标"},
    "R5":  {"name": "关联交易嫌疑",         "type": "异常",     "area": "㊄开标评标"},
    "R6":  {"name": "新供应商大额采购",     "type": "一票直达", "area": "㊁合格供应商管理"},
    "R7":  {"name": "单一来源高频次",       "type": "异常",     "area": "㊂招标前期准备"},
    "R8":  {"name": "价格异常",             "type": "异常",     "area": "㊃招标过程"},
    "R9":  {"name": "无竞争采购",           "type": "异常",     "area": "㊃招标过程"},
    "R10": {"name": "反复采购",             "type": "异常",     "area": "㊆日常采购"},
    "R11": {"name": "中标价异常",           "type": "异常",     "area": "㊃招标过程"},
    "R12": {"name": "先实施后招标",         "type": "一票直达", "area": "㊅合同签订与履行"},
}

RULE_ORDER = ["R1", "R4", "R6", "R12", "R2", "R3", "R5", "R7", "R9", "R10", "R8"]
