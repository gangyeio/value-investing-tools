#!/usr/bin/env python3
"""
排雷规则反向测试用例
测试存贷双高规则是否能正确识别高风险公司
"""

import pandas as pd
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from financial_health_analyzer import FinancialHealthAnalyzer, MineSweepingResult


def create_high_cash_high_debt_test_data():
    """
    构造存贷双高测试数据
    场景：有息负债 = 货币资金 × 2，财务费用/净利润 = 15%
    预期结果：触发存贷双高警告（DANGER级别）
    """
    # 创建资产负债表数据
    balance_data = {
        '报告日': ['2023-12-31', '2022-12-31'],
        '货币资金': [100000, 95000],
        '短期借款': [120000, 110000],  # 有息负债 = 200000，是货币资金的2倍
        '长期借款': [80000, 75000],
        '一年内到期的非流动负债': [0, 0],
        '总资产': [500000, 480000],
        '总负债': [300000, 290000],
        '所有者权益': [200000, 190000],
        '商誉': [5000, 5000],
        '应收账款': [10000, 9500],
        '存货': [20000, 19000],
    }

    # 创建利润表数据
    income_data = {
        '报告日': ['2023-12-31', '2022-12-31'],
        '营业收入': [200000, 180000],
        '营业成本': [120000, 110000],
        '净利润': [10000, 9000],  # 净利润
        '财务费用': [1500, 1400],  # 财务费用/净利润 = 1500/10000 = 15%
        '归母净利润': [10000, 9000],
    }

    # 创建现金流量表数据
    cashflow_data = {
        '报告日': ['2023-12-31', '2022-12-31'],
        '经营活动产生的现金流量净额': [8000, 7500],
    }

    balance = pd.DataFrame(balance_data)
    income = pd.DataFrame(income_data)
    cashflow = pd.DataFrame(cashflow_data)

    return balance, income, cashflow


def test_high_cash_high_debt_detection():
    """测试存贷双高规则识别"""
    print("=" * 60)
    print("测试：存贷双高反向测试用例")
    print("=" * 60)

    # 创建测试数据
    balance, income, cashflow = create_high_cash_high_debt_test_data()

    # 验证测试数据
    latest_cash = balance.iloc[-1]['货币资金']
    latest_debt = balance.iloc[-1]['短期借款'] + balance.iloc[-1]['长期借款']
    latest_finance_cost = income.iloc[-1]['财务费用']
    latest_net_profit = income.iloc[-1]['净利润']

    print(f"\n测试数据验证：")
    print(f"  货币资金: {latest_cash:.0f}")
    print(f"  有息负债: {latest_debt:.0f} (短期借款 + 长期借款)")
    print(f"  有息负债/货币资金: {latest_debt / latest_cash:.2f} (预期 > 1.5)")
    print(f"  财务费用: {latest_finance_cost:.0f}")
    print(f"  净利润: {latest_net_profit:.0f}")
    print(f"  财务费用/净利润: {latest_finance_cost / latest_net_profit:.1%} (预期 > 10%)")

    # 执行排雷检查
    analyzer = FinancialHealthAnalyzer()
    result = analyzer.run_mine_sweeping(balance, income, cashflow)

    print(f"\n排雷结果：")
    print(f"  是否通过: {result.passed}")
    print(f"  失败规则数: {len(result.failed_rules)}")

    if result.failed_rules:
        print(f"\n触发的规则：")
        for i, rule in enumerate(result.failed_rules, 1):
            print(f"  {i}. {rule}")

    # 验证结果
    expected_triggered = False
    for rule in result.failed_rules:
        if "存贷双高" in rule:
            expected_triggered = True
            break

    print(f"\n验证结果：")
    if expected_triggered:
        print("  ✅ 测试通过：存贷双高规则正确识别为风险")
    else:
        print("  ❌ 测试失败：存贷双高规则未触发")

    return expected_triggered


def test_normal_company():
    """测试正常公司不应触发存贷双高"""
    print("\n" + "=" * 60)
    print("测试：正常公司（不应触发存贷双高）")
    print("=" * 60)

    balance_data = {
        '报告日': ['2023-12-31'],
        '货币资金': [100000],
        '短期借款': [30000],  # 有息负债较低
        '长期借款': [20000],
        '一年内到期的非流动负债': [0],
        '总资产': [500000],
        '总负债': [300000],
        '所有者权益': [200000],
        '商誉': [5000],
        '应收账款': [10000],
        '存货': [20000],
    }

    income_data = {
        '报告日': ['2023-12-31'],
        '营业收入': [200000],
        '营业成本': [120000],
        '净利润': [10000],
        '财务费用': [500],  # 财务费用/净利润 = 5%，低于10%
        '归母净利润': [10000],
    }

    cashflow_data = {
        '报告日': ['2023-12-31'],
        '经营活动产生的现金流量净额': [15000],
    }

    balance = pd.DataFrame(balance_data)
    income = pd.DataFrame(income_data)
    cashflow = pd.DataFrame(cashflow_data)

    analyzer = FinancialHealthAnalyzer()
    result = analyzer.run_mine_sweeping(balance, income, cashflow)

    print(f"\n排雷结果：")
    print(f"  是否通过: {result.passed}")
    print(f"  失败规则数: {len(result.failed_rules)}")

    if result.failed_rules:
        print(f"\n触发的规则：")
        for i, rule in enumerate(result.failed_rules, 1):
            print(f"  {i}. {rule}")

    # 验证正常公司不应触发存贷双高
    triggered = any("存贷双高" in rule for rule in result.failed_rules)

    print(f"\n验证结果：")
    if not triggered:
        print("  ✅ 测试通过：正常公司未触发存贷双高")
    else:
        print("  ❌ 测试失败：正常公司误触发存贷双高")

    return not triggered


if __name__ == "__main__":
    print("\n🧪 开始排雷规则测试...\n")

    test1_passed = test_high_cash_high_debt_detection()
    test2_passed = test_normal_company()

    print("\n" + "=" * 60)
    print("测试总结")
    print("=" * 60)
    print(f"存贷双高识别测试: {'✅ 通过' if test1_passed else '❌ 失败'}")
    print(f"正常公司不触发测试: {'✅ 通过' if test2_passed else '❌ 失败'}")

    if test1_passed and test2_passed:
        print("\n🎉 全部测试通过！")
        sys.exit(0)
    else:
        print("\n⚠️  部分测试失败！")
        sys.exit(1)
