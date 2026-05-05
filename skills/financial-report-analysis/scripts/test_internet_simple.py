#!/usr/bin/env python3
"""简单测试互联网功能"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
from financial_health_analyzer import FinancialHealthAnalyzer
from engines.financial_health_scoring_engine import FinancialHealthScoringEngine

# 测试行业识别
scoring_engine = FinancialHealthScoringEngine()

test_keywords = ['腾讯', '阿里', '百度', '互联网', '科技']
print("测试行业识别：")
for kw in test_keywords:
    is_internet = scoring_engine._is_internet(stock_name=kw)
    print(f"  {kw} -> is_internet={is_internet}")

print("\n测试非互联网行业：")
for kw in ['贵州茅台', '工商银行', '万科']:
    is_internet = scoring_engine._is_internet(stock_name=kw)
    print(f"  {kw} -> is_internet={is_internet}")

# 创建简单测试数据
balance_df = pd.DataFrame({
    '货币资金': [1000],
    '所有者权益': [2000],
})

income_df = pd.DataFrame({
    '营业收入': [1000],
    '营业成本': [400],
    '销售费用': [200],
    '研发费用': [100],
})

cashflow_df = pd.DataFrame({
    '经营现金流净额': [600],
})

# 测试健康度评分
print("\n测试互联网健康度评分：")
health = scoring_engine.calculate_health_score(
    balance_df, income_df, cashflow_df, stock_name='腾讯控股', industry='互联网'
)
print(f"  is_internet: {health.is_internet}")
print(f"  total_score: {health.total_score}")
print(f"  level: {health.level}")

if health.is_internet and health.internet_metrics:
    print(f"  user_value_score: {health.internet_metrics.user_value_score}")
    print(f"  monetization_score: {health.internet_metrics.monetization_score}")
    print(f"  profitability_score: {health.internet_metrics.profitability_score}")
    print(f"  cashflow_quality_score: {health.internet_metrics.cashflow_quality_score}")
    print(f"  innovation_score: {health.internet_metrics.innovation_score}")

print("\n✅ 基本功能测试完成")
