#!/usr/bin/env python3
"""调试银行业输出格式问题"""

import sys
sys.path.insert(0, '.')

from financial_health_analyzer import FinancialHealthAnalyzer
import pandas as pd

analyzer = FinancialHealthAnalyzer(industry='银行')

balance_good = pd.DataFrame({
    '报告日': ['2023-12-31'],
    '不良贷款率': [0.9],
    '拨备覆盖率': [350],
    '核心一级资本充足率': [13],
})
income_good = pd.DataFrame({'报告日': ['2023-12-31']})
cashflow_good = pd.DataFrame({'报告日': ['2023-12-31']})

result_good = analyzer.analyze('600036', '招商银行', balance_good, income_good, cashflow_good)

print("排雷结果:")
print(f"  passed: {result_good.mine_sweeping.passed}")
print(f"  failed_rules: {result_good.mine_sweeping.failed_rules}")
print()
print("Health 对象:")
print(f"  health is None: {result_good.health is None}")
if result_good.health:
    print(f"  health.is_bank: {result_good.health.is_bank}")
    print(f"  total_score: {result_good.health.total_score}")
    print(f"  level: {result_good.health.level}")
    print(f"  专项指标:")
    print(f"    NPL: {result_good.health.bank_npl_ratio}")
    print(f"    Provision: {result_good.health.bank_provision_coverage}")
    print(f"    NIM: {result_good.health.bank_nim}")
    print(f"    Core Tier1: {result_good.health.bank_core_tier1}")
print()
print("=" * 60)
print("格式化输出:")
print("=" * 60)
print(analyzer.format_result(result_good))
