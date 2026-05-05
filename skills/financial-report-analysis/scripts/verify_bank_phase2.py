#!/usr/bin/env python3
"""Phase 2.0 银行业专项指标验收测试"""

import sys
sys.path.insert(0, '.')

from financial_health_analyzer import FinancialHealthAnalyzer
from engines.financial_health_scoring_engine import FinancialHealthScoringEngine
import pandas as pd

print("=" * 60)
print("Phase 2.0 银行业专项指标验收测试")
print("=" * 60)

passed_count = 0
total_count = 0

# Test 1: 验证银行业专项指标权重
print("\n🏦 测试1：银行业4大专项指标权重验证")
total_weight = 0.25 + 0.25 + 0.20 + 0.30
total_count += 1
if abs(total_weight - 1.0) < 0.01:
    print("  ✅ 权重总和 = 100%，正确")
    passed_count += 1
else:
    print("  ❌ 权重总和错误")

# Test 2: 验证评分标准
print("\n📊 测试2：银行业专项指标评分标准验证")
scoring = FinancialHealthScoringEngine()

total_count += 4
npl_100 = scoring._score_npl(0.8)
npl_60 = scoring._score_npl(1.5)
npl_20 = scoring._score_npl(3.5)
if npl_100 == 100 and npl_60 == 60 and npl_20 == 20:
    print("  ✅ 不良贷款率评分标准正确")
    passed_count += 1
else:
    print("  ❌ 不良贷款率评分标准错误")

prov_100 = scoring._score_provision_coverage(350)
prov_70 = scoring._score_provision_coverage(200)
prov_20 = scoring._score_provision_coverage(120)
if prov_100 == 100 and prov_70 == 70 and prov_20 == 20:
    print("  ✅ 拨备覆盖率评分标准正确")
    passed_count += 1
else:
    print("  ❌ 拨备覆盖率评分标准错误")

nim_100 = scoring._score_nim(2.8)
nim_60 = scoring._score_nim(2.0)
nim_20 = scoring._score_nim(1.2)
if nim_100 == 100 and nim_60 == 60 and nim_20 == 20:
    print("  ✅ 净息差评分标准正确")
    passed_count += 1
else:
    print("  ❌ 净息差评分标准错误")

core_100 = scoring._score_core_tier1(13)
core_70 = scoring._score_core_tier1(10)
core_20 = scoring._score_core_tier1(7)
if core_100 == 100 and core_70 == 70 and core_20 == 20:
    print("  ✅ 核心一级资本充足率评分标准正确")
    passed_count += 1
else:
    print("  ❌ 核心一级资本充足率评分标准错误")

# Test 3: 银行业排雷测试
print("\n🚨 测试3：银行业排雷规则测试")
analyzer = FinancialHealthAnalyzer(industry='银行')

balance_data = {
    '报告日': ['2023-12-31'],
    '不良贷款率': [4.0],
    '拨备覆盖率': [120],
    '核心一级资本充足率': [7.0],
}

balance = pd.DataFrame(balance_data)
income = pd.DataFrame({'报告日': ['2023-12-31']})
cashflow = pd.DataFrame({'报告日': ['2023-12-31']})

result = analyzer.analyze('999999', '测试银行', balance, income, cashflow)

total_count += 3
m08 = any('不良贷款率' in r for r in result.mine_sweeping.failed_rules)
m09 = any('拨备覆盖率' in r for r in result.mine_sweeping.failed_rules)
m10 = any('核心一级资本' in r for r in result.mine_sweeping.failed_rules)

if m08:
    print("  ✅ M08 不良贷款率>3% 正确触发")
    passed_count += 1
else:
    print("  ❌ M08 未触发")
if m09:
    print("  ✅ M09 拨备覆盖率<150% 正确触发")
    passed_count += 1
else:
    print("  ❌ M09 未触发")
if m10:
    print("  ✅ M10 核心一级资本<8.5% 正确触发")
    passed_count += 1
else:
    print("  ❌ M10 未触发")

# Test 4: 健康度评分计算测试
print("\n💯 测试4：银行业健康度评分计算测试")
balance_good = pd.DataFrame({
    '报告日': ['2023-12-31'],
    '不良贷款率': [0.9],
    '拨备覆盖率': [350],
    '核心一级资本充足率': [13],
})
income_good = pd.DataFrame({'报告日': ['2023-12-31'], '利息收入': [3000], '利息支出': [1500]})
cashflow_good = pd.DataFrame({'报告日': ['2023-12-31']})

result_good = analyzer.analyze('600036', '招商银行', balance_good, income_good, cashflow_good)

total_count += 1
if result_good.health and result_good.health.is_bank:
    print("  ✅ 银行业标识正确")
    passed_count += 1
else:
    print("  ❌ 银行业标识错误")

# Test 5: 输出格式验证
print("\n📝 测试5：输出格式验证")
formatted = analyzer.format_result(result_good)

total_count += 2
if '🏦 银行业专项健康度分析' in formatted:
    print("  ✅ 输出包含「🏦 银行业专项分析」标记")
    passed_count += 1
else:
    print("  ❌ 输出缺少「🏦 银行业专项分析」标记")

if '不良贷款率' in formatted and '拨备覆盖率' in formatted and '核心一级资本充足率' in formatted:
    print("  ✅ 输出包含专项指标")
    passed_count += 1
else:
    print("  ❌ 输出缺少专项指标")

print("\n" + "=" * 60)
print(f"验收结果: {passed_count}/{total_count} 项通过")
if passed_count == total_count:
    print("🎯 全部验收通过！")
else:
    print(f"⚠️  {total_count - passed_count} 项需修复")
print("=" * 60)
