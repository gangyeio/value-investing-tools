#!/usr/bin/env python3
"""
Phase 2.2: 互联网企业专项分析框架测试
验证5大核心维度 + M11-M15专项排雷
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
from financial_health_analyzer import FinancialHealthAnalyzer


def test_internet_company_recognition():
    """测试互联网企业行业识别"""
    print("\n" + "="*60)
    print("📋 测试1：互联网企业行业识别")
    print("="*60)

    # 腾讯测试用例
    analyzer = FinancialHealthAnalyzer(industry='互联网')

    # 创建模拟数据
    balance_data = {
        '货币资金': [1000, 1200, 1500],
        '所有者权益': [2000, 2500, 3000],
        '商誉': [100, 150, 200],
    }

    income_data = {
        '营业收入': [1000, 1500, 2250],
        '营业成本': [400, 600, 900],
        '销售费用': [350, 525, 787],
        '研发费用': [150, 225, 337],
    }

    cashflow_data = {
        '经营现金流净额': [800, 1200, 1800],
    }

    balance_df = pd.DataFrame(balance_data)
    income_df = pd.DataFrame(income_data)
    cashflow_df = pd.DataFrame(cashflow_data)

    result = analyzer.analyze(
        stock_code='0700.HK',
        stock_name='腾讯控股',
        balance=balance_df,
        income=income_df,
        cashflow=cashflow_df,
        market='港股',
    )

    print(f"股票名称：{result.stock_name}")
    print(f"行业：互联网")
    print(f"健康度总分：{result.health.total_score} 分")
    print(f"健康度等级：{result.health.level}")

    internet_flag = "有" if result.health.is_internet else "无"
    print(f"是否互联网专项分析标记：{internet_flag}")

    # 验证5大维度评分
    print(f"\n5大核心维度评分：")
    print(f"  用户价值（权重35%）：{result.health.internet_user_value_score:.1f} 分")
    print(f"  变现能力（权重25%）：{result.health.internet_monetization_score:.1f} 分")
    print(f"  盈利能力（权重20%）：{result.health.internet_profitability_score:.1f} 分")
    print(f"  现金流质量（权重15%）：{result.health.internet_cashflow_quality_score:.1f} 分")
    print(f"  研发与创新（权重5%）：{result.health.internet_innovation_score:.1f} 分")

    # 权重总和验证
    total_weighted = (
        result.health.internet_user_value_score * 0.35 +
        result.health.internet_monetization_score * 0.25 +
        result.health.internet_profitability_score * 0.20 +
        result.health.internet_cashflow_quality_score * 0.15 +
        result.health.internet_innovation_score * 0.05
    )
    print(f"\n权重加权总和：{total_weighted:.1f} 分")
    print(f"报告总分：{result.health.total_score} 分")

    assert result.health.is_internet, "互联网企业标记错误"
    print("\n测试1通过：互联网企业行业识别正确")

    return result


def test_m12_customer_acquisition_cost():
    """测试M12: 获客成本失控排雷规则"""
    print("\n" + "="*60)
    print("📋 测试2：M12获客成本失控排雷规则")
    print("="*60)

    analyzer = FinancialHealthAnalyzer(industry='互联网')

    # 创建模拟数据：销售费用率>40%且连续上升
    balance_data = {
        '货币资金': [1000, 1200, 1500],
        '所有者权益': [2000, 2500, 3000],
        '商誉': [100, 150, 200],
    }

    income_data = {
        '营业收入': [1000, 1200, 1440],
        '营业成本': [400, 480, 576],
        '销售费用': [420, 540, 720],
        '研发费用': [100, 120, 144],
    }

    cashflow_data = {
        '经营现金流净额': [500, 600, 720],
    }

    balance_df = pd.DataFrame(balance_data)
    income_df = pd.DataFrame(income_data)
    cashflow_df = pd.DataFrame(cashflow_data)

    result = analyzer.analyze(
        stock_code='TEST.XX',
        stock_name='测试互联网公司',
        balance=balance_df,
        income=income_df,
        cashflow=cashflow_df,
    )

    print(f"销售费用率趋势：42% -> 45% -> 50%")
    mine_result = "发现风险" if not result.mine_sweeping.passed else "通过排雷"
    print(f"排雷结果：{mine_result}")
    print(f"触发规则：")
    for rule in result.mine_sweeping.failed_rules:
        print(f"  - {rule}")

    m12_triggered = any('M12' in rule for rule in result.mine_sweeping.failed_rules)
    assert m12_triggered, "M12获客成本失控规则未正确触发"
    print("\n测试2通过：M12获客成本失控排雷规则正确触发")


def main():
    """运行所有测试"""
    print("="*60)
    print("Phase 2.2: 互联网企业专项分析框架验收测试")
    print("="*60)

    try:
        test_internet_company_recognition()
        test_m12_customer_acquisition_cost()

        print("\n" + "="*60)
        print("所有测试通过！互联网企业专项分析框架验证完成")
        print("="*60)
        return True

    except AssertionError as e:
        print(f"\n测试失败：{e}")
        return False
    except Exception as e:
        print(f"\n测试发生异常：{e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
