"""
三层漏斗抽样 - 主程序入口
========================
用法:
    python -m procurement_audit.tiered_sampling \\
        --input /path/to/采购台账.xlsx --output /path/to/结果.xlsx

也可通过环境变量设置路径:
    export PROCUREMENT_SRC=采购台账.xlsx
    export PROCUREMENT_DEST=审计结果.xlsx

输入说明:
    采购台账Excel的列映射在 config.py 的 COLUMN_MAPPING 中定义。
    用户根据自己的台账字段顺序修改映射即可，无需改代码。
"""

import argparse
import math
import random
import os
import sys
from collections import defaultdict

import openpyxl
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side

from . import config
from .risk_scoring import calculate_risk_score, determine_risk_level
from .rule_engine import check_rules, RULE_META, RULE_ORDER


# ============ 样式定义 ============
RED_FILL = PatternFill(start_color="FF4444", end_color="FF4444", fill_type="solid")
YELLOW_FILL = PatternFill(start_color="FFDD00", end_color="FFDD00", fill_type="solid")
LIGHT_RED = PatternFill(start_color="FFCCCC", end_color="FFCCCC", fill_type="solid")
HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
THIN_BORDER = Border(
    left=Side(style='thin'), right=Side(style='thin'),
    top=Side(style='thin'), bottom=Side(style='thin')
)


def load_ledger(filepath: str, sheet_name: str = "采购台账", header_rows: int = 3):
    """加载采购台账Excel，返回记录列表

    列映射由 config.COLUMN_MAPPING 定义，用户可根据实际台账调整。
    """
    print(f" 读取数据: {filepath}")
    wb = openpyxl.load_workbook(filepath, data_only=True)
    ws = wb[sheet_name]

    cm = config.COLUMN_MAPPING
    records = []
    for row in ws.iter_rows(min_row=header_rows + 1, values_only=True):
        seq_col = cm.get("seq")
        if seq_col is None or seq_col >= len(row) or row[seq_col] is None:
            continue
        seq_raw = str(row[seq_col]).strip()
        if seq_raw == '':
            continue
        try:
            seq = int(seq_raw)
        except (ValueError, TypeError):
            continue

        def _get(col_key, default=""):
            idx = cm.get(col_key)
            if idx is None or idx >= len(row):
                return default
            v = row[idx]
            return str(v).strip() if v is not None else default

        amount = 0.0
        amt_idx = cm.get("amount")
        if amt_idx is not None and amt_idx < len(row):
            amt_raw = row[amt_idx]
            if amt_raw is not None:
                amt_str = str(amt_raw).strip().replace(',', '').replace('，', '')
                try:
                    amount = float(amt_str)
                except ValueError:
                    amount = 0.0

        records.append({
            'seq': seq,
            'category': _get("category"),
            'time_num': row[cm["time_num"]] if cm.get("time_num") is not None and cm["time_num"] < len(row) else None,
            'year': _get("year"),
            'method': _get("method"),
            'amount': amount,
            'supplier': _get("supplier"),
            'remark': _get("remark"),
        })

    print(f" 读取 {len(records)} 条有效记录")
    return records


def compute_stats(records: list):
    """计算辅助统计量：供应商年度频次、首次出现年份"""
    supplier_year_count = defaultdict(int)
    for r in records:
        supplier_year_count[(r['supplier'], r['year'])] += 1

    supplier_first_year = {}
    for r in records:
        if r['supplier'] and r['year']:
            if r['supplier'] not in supplier_first_year or r['year'] < supplier_first_year[r['supplier']]:
                supplier_first_year[r['supplier']] = r['year']

    # 供应商年度总金额（用于拆分规则判断）
    supplier_year_total = defaultdict(float)
    for r in records:
        supplier_year_total[(r['supplier'], r['year'])] += r['amount']

    return supplier_year_count, supplier_first_year, supplier_year_total


def analyze(records: list):
    """三层漏斗分析主逻辑"""
    supplier_year_count, supplier_first_year, supplier_year_total = compute_stats(records)
    results = []

    for r in records:
        amount = r['amount']
        method = r['method']
        supplier = r['supplier']
        year = r['year']
        remark = r['remark']
        key = (supplier, year)

        year_count = supplier_year_count.get(key, 0)

        # 第二层：风险评分
        total_score = calculate_risk_score(amount, method, year_count, remark)
        score_details = {
            '金额系数(35)': min(35, amount // 100 * 5 + 5),
            '采购方式(25)': 0,
            '供应商集中度(15)': min(15, year_count * 3 + 3),
            '频次异常(15)': min(15, year_count * 3 + 3),
            '时效异常(10)': 10 if any(k in remark for k in config.TIME_ANOMALY_KEYWORDS) else 0,
        }

        # 第三层：规则引擎
        is_first_year = (supplier_first_year.get(supplier, '9999') == year)
        triggered = check_rules(
            amount, method, year_count,
            supplier_year_total.get(key, 0),
            year, is_first_year, remark
        )
        is_one_ticket = any(t[2] for t in triggered)
        risk_level = determine_risk_level(total_score, is_one_ticket)
        rule_text = '; '.join(f"{t[1]}" for t in triggered) if triggered else '-'

        results.append({
            '序号': r['seq'],
            '采购年度': year,
            '采购标的': r['category'],
            '采购方式': method,
            '金额(万元)': amount,
            '供应商名称': supplier,
            '备注': remark,
            **score_details,
            '风险总分': total_score,
            '一票直达': '是' if is_one_ticket else '否',
            '触发规则': rule_text,
            '规则数': len(triggered),
            '风险等级': risk_level
        })

    print(f"✅ 完成 {len(results)} 条评分")
    return results


def generate_sample(results: list):
    """根据风险分层生成抽样建议"""
    high_risk = [r for r in results if r['风险等级'] == '🔴高风险']
    mid_risk = [r for r in results if r['风险等级'] == '🟡中风险']
    low_risk = [r for r in results if r['风险等级'] == '🟢低风险']

    random.shuffle(mid_risk)
    mid_sample = mid_risk[:max(1, math.ceil(len(mid_risk) * config.MID_RISK_SAMPLE_RATE))]
    random.shuffle(low_risk)
    low_sample = low_risk[:max(1, math.ceil(len(low_risk) * config.LOW_RISK_SAMPLE_RATE))]

    print(f"📊 风险分布：高风险{len(high_risk)}条 | 中风险{len(mid_risk)}条 | 低风险{len(low_risk)}条")
    print(f"🎯 抽样建议：高风险全部{len(high_risk)}条 + 中风险30%={len(mid_sample)}条 + 低风险10%={len(low_sample)}条")

    return high_risk, mid_sample, low_sample


def write_excel(results, high_risk, mid_sample, low_sample, dest_path):
    """生成多Sheet Excel工作底稿"""
    print("📝 生成Excel...")
    os.makedirs(os.path.dirname(dest_path) or '.', exist_ok=True)
    wb = openpyxl.Workbook()

    # ---------- Sheet 1: 全量风险评分 ----------
    ws1 = wb.active
    ws1.title = "全量风险评分"
    headers1 = [
        '序号', '采购年度', '采购标的', '采购方式', '金额(万元)', '供应商名称',
        '备注',
        '金额系数(35)', '采购方式(25)', '供应商集中度(15)', '频次异常(15)', '时效异常(10)',
        '风险总分', '一票直达', '触发规则', '规则数', '风险等级'
    ]
    for c, h in enumerate(headers1, 1):
        cell = ws1.cell(row=1, column=c, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = THIN_BORDER

    for i, r in enumerate(results, 2):
        for c, h in enumerate(headers1, 1):
            cell = ws1.cell(row=i, column=c, value=r[h])
            cell.border = THIN_BORDER
            cell.alignment = Alignment(horizontal='center' if c <= 2 or c >= 8 else 'left', wrap_text=True)
        if r['风险等级'] == '🔴高风险':
            for c in range(1, len(headers1) + 1):
                ws1.cell(row=i, column=c).fill = LIGHT_RED

    ws1.column_dimensions['D'].width = 16
    ws1.column_dimensions['F'].width = 30
    ws1.column_dimensions['G'].width = 25
    ws1.column_dimensions['O'].width = 40
    ws1.freeze_panes = 'A2'

    # ---------- Sheet 2: 高危项目清单 ----------
    ws2 = wb.create_sheet("高危项目清单")
    for c, h in enumerate(headers1, 1):
        cell = ws2.cell(row=1, column=c, value=h)
        cell.fill = RED_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = THIN_BORDER

    for i, r in enumerate(high_risk, 2):
        for c, h in enumerate(headers1, 1):
            cell = ws2.cell(row=i, column=c, value=r[h])
            cell.border = THIN_BORDER
            cell.alignment = Alignment(horizontal='center' if c <= 2 or c >= 8 else 'left', wrap_text=True)

    ws2.column_dimensions['D'].width = 16
    ws2.column_dimensions['F'].width = 30
    ws2.column_dimensions['G'].width = 25
    ws2.column_dimensions['O'].width = 40
    ws2.freeze_panes = 'A2'

    # ---------- Sheet 3: 异常规则命中明细 ----------
    ws3 = wb.create_sheet("异常规则命中明细")
    headers3 = ['规则编号', '规则名称', '触发类型', '命中项目数', '命中合计金额(万元)', '关联关注领域']
    for c, h in enumerate(headers3, 1):
        cell = ws3.cell(row=1, column=c, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = THIN_BORDER

    rule_stats = defaultdict(lambda: {'count': 0, 'total_amount': 0.0})
    for r in results:
        if r['触发规则'] != '-':
            for rule_raw in r['触发规则'].split('; '):
                rule_raw = rule_raw.strip()
                if not rule_raw:
                    continue
                # 提取规则编号（R1-R12）
                for rid in RULE_ORDER:
                    if rid in rule_raw:
                        rule_stats[rid]['count'] += 1
                        rule_stats[rid]['total_amount'] += r['金额(万元)']
                        break

    row_idx = 2
    for rid in RULE_ORDER:
        if rid not in rule_stats:
            continue
        stats = rule_stats[rid]
        meta = RULE_META.get(rid, {"name": rid, "type": "未知", "area": "㊳其他"})
        ws3.cell(row=row_idx, column=1, value=rid).border = THIN_BORDER
        ws3.cell(row=row_idx, column=2, value=meta["name"]).border = THIN_BORDER
        cell3 = ws3.cell(row=row_idx, column=3, value=meta["type"])
        cell3.border = THIN_BORDER
        if meta["type"] == "一票直达":
            cell3.fill = RED_FILL
            cell3.font = Font(bold=True, color="FFFFFF")
        ws3.cell(row=row_idx, column=4, value=stats['count']).border = THIN_BORDER
        ws3.cell(row=row_idx, column=5, value=round(stats['total_amount'], 2)).border = THIN_BORDER
        ws3.cell(row=row_idx, column=6, value=meta["area"]).border = THIN_BORDER
        row_idx += 1

    ws3.column_dimensions['A'].width = 12
    ws3.column_dimensions['B'].width = 22
    ws3.column_dimensions['F'].width = 22
    ws3.freeze_panes = 'A2'

    # ---------- Sheet 4: 抽样建议清单 ----------
    ws4 = wb.create_sheet("抽样建议清单")
    headers4 = [
        '序号', '采购年度', '采购标的', '采购方式', '金额(万元)', '供应商名称',
        '风险总分', '风险等级', '抽样原因', '建议检查重点'
    ]
    for c, h in enumerate(headers4, 1):
        cell = ws4.cell(row=1, column=c, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = THIN_BORDER

    sample_items = []
    for r in high_risk:
        sample_items.append({**r, '抽样原因': '🔴 高风险（总分≥60或触发一票直达）',
                             '建议检查重点': _get_focus(r)})
    for r in mid_sample:
        sample_items.append({**r, '抽样原因': '🟡 中风险（30%随机抽样）',
                             '建议检查重点': _get_focus(r)})
    for r in low_sample:
        sample_items.append({**r, '抽样原因': '🟢 低风险（10%抽检覆盖）',
                             '建议检查重点': '低风险抽检，快速合规确认'})

    sample_items.sort(key=lambda x: x['风险总分'], reverse=True)

    for i, r in enumerate(sample_items, 2):
        for c, h in enumerate(headers4, 1):
            cell = ws4.cell(row=i, column=c, value=r[h])
            cell.border = THIN_BORDER
        if r['风险等级'] == '🔴高风险':
            for c in range(1, len(headers4) + 1):
                ws4.cell(row=i, column=c).fill = LIGHT_RED
        elif r['风险等级'] == '🟡中风险':
            for c in range(1, len(headers4) + 1):
                ws4.cell(row=i, column=c).fill = YELLOW_FILL

    ws4.column_dimensions['C'].width = 20
    ws4.column_dimensions['D'].width = 16
    ws4.column_dimensions['F'].width = 30
    ws4.column_dimensions['I'].width = 35
    ws4.column_dimensions['J'].width = 40
    ws4.freeze_panes = 'A2'

    wb.save(dest_path)
    print(f"\n✅ 分析完成！文件已保存至: {dest_path}")
    print(f"📊 统计概览:")
    print(f"   全量记录: {len(results)} 条")
    one_ticket_count = sum(1 for r in results if r['一票直达'] == '是')
    print(f"   🔴 高风险: {len(high_risk)} 条 (总分≥{config.HIGH_RISK_THRESHOLD} 或 触发一票直达)")
    print(f"   🟡 中风险: {len(results) - len(high_risk) - sum(1 for r in results if r['风险等级'] == '🟢低风险')} 条 ({config.MID_RISK_THRESHOLD}-{config.HIGH_RISK_THRESHOLD - 1}分)")
    print(f"   🟢 低风险: {sum(1 for r in results if r['风险等级'] == '🟢低风险')} 条 (<{config.MID_RISK_THRESHOLD}分)")
    print(f"   一票直达: {one_ticket_count} 条")
    print(f"\n🎯 最终抽样建议:")
    print(f"   高风险(全部检查): {len(high_risk)} 条")
    print(f"   中风险(30%抽样): {len(mid_sample)} 条")
    print(f"   低风险(10%抽检): {len(low_sample)} 条")
    print(f"   共计抽样: {len(sample_items)} 条")


def _get_focus(r):
    """生成建议检查重点"""
    focuses = []
    if r.get('金额系数(35)', 0) >= 25:
        focuses.append('大额采购审批程序')
    if r.get('采购方式(25)', 0) >= 20:
        focuses.append('采购方式选择合规性')
    if r['一票直达'] == '是':
        focuses.append('一票直达异常项核实')
    if '单一来源' in r['采购方式']:
        focuses.append('单一来源理由充分性')
    if r.get('供应商集中度(15)', 0) >= 10:
        focuses.append('供应商集中度与关联关系')
    if r.get('频次异常(15)', 0) >= 10:
        focuses.append('招标拆分嫌疑排查')
    if r.get('时效异常(10)', 0) >= 10:
        focuses.append('合同签订时效与先实施后招标')
    return '；'.join(focuses) if focuses else '常规合规检查'


def main():
    parser = argparse.ArgumentParser(description='三层漏斗抽样模型 - 采购审计抽样')
    parser.add_argument('--input', default=config.SRC_PATH, help='采购台账Excel路径')
    parser.add_argument('--output', default=config.DEST_PATH, help='输出Excel路径')
    args = parser.parse_args()

    records = load_ledger(args.input)
    results = analyze(records)
    high_risk, mid_sample, low_sample = generate_sample(results)
    write_excel(results, high_risk, mid_sample, low_sample, args.output)


if __name__ == '__main__':
    main()
