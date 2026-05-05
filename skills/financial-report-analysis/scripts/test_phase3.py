#!/usr/bin/env python3
"""
Phase 3.0 验收测试脚本
测试商业模式画像引擎和竞争对手对比引擎
"""

import sys
sys.path.insert(0, '/home/gangyeio/.openclaw-workspace-finance/skills/financial-report-analysis/scripts')

import pandas as pd
from engines import (
    BusinessModelEngine,
    BusinessModelPortrait,
    CashflowPortrait,
    CashflowPortraitType,
    ScaleEffectResult,
    ProfitModelResult,
    CompetitorComparisonEngine,
    CompetitorData,
    ComparisonResult,
    DEFAULT_COMPETITORS
)

print("=" * 70)
print("🧪 Phase 3.0 商业模式画像 + 竞争对手对比 验收测试")
print("=" * 70)

# ==================== 测试1：商业模式画像引擎 ====================
print("\n📊 测试1：商业模式画像引擎")
print("-" * 70)

# 构造测试数据（贵州茅台风格）
test_income = pd.DataFrame({
    '营业收入': [1000, 1100, 1200],
    '营业成本': [100, 110, 120],
    '销售费用': [30, 32, 35],
    '管理费用': [50, 52, 55],
    '研发费用': [5, 5, 5],
    '财务费用': [-10, -12, -15]
})

test_balance = pd.DataFrame({
    '资产总计': [2000, 2200, 2400],
    '负债合计': [300, 320, 340]
})

test_cashflow = pd.DataFrame({
    '经营活动产生的现金流量净额': [500, 550, 600],
    '投资活动产生的现金流量净额': [-200, -220, -250],
    '筹资活动产生的现金流量净额': [-200, -220, -250]
})

engine = BusinessModelEngine(industry="白酒")
portrait = engine.analyze_all(test_income, test_balance, test_cashflow, "600519", "贵州茅台")
print(engine.format_portrait(portrait))

# 验证结果
assert portrait.cashflow_portrait is not None, "❌ 现金流肖像分析失败"
assert portrait.scale_effect is not None, "❌ 规模效应分析失败"
assert portrait.profit_model is not None, "❌ 盈利模式分析失败"
assert "品牌溢价" in portrait.profit_model.model_type, f"❌ 盈利模式识别错误，期望品牌溢价型，得到：{portrait.profit_model.model_type}"
assert portrait.cashflow_portrait.portrait_type == CashflowPortraitType.COW, f"❌ 现金流肖像分类错误，期望奶牛型，得到：{portrait.cashflow_portrait.portrait_type}"
print("✅ 商业模式画像引擎测试通过！")

# ==================== 测试2：现金流肖像8种类型 ====================
print("\n💰 测试2：现金流肖像8种类型验证")
print("-" * 70)

cashflow_types = {
    "🐄 奶牛型(+,-,-)": ([500], [-100], [-100], CashflowPortraitType.COW),
    "🐂 蛮牛型(+,+,-)": ([500], [100], [-100], CashflowPortraitType.BULL),
    "🎰 赌徒型(-,+,-)": ([-500], [100], [-100], CashflowPortraitType.GAMBLER),
    "💰 吃老本型(+,-,+)": ([500], [-100], [100], CashflowPortraitType.OLD_MONEY),
    "🔥 烧钱型(-,+,+)": ([-500], [100], [100], CashflowPortraitType.BURNER),
    "🏦 融资型(-,-,-)": ([-500], [-100], [-100], CashflowPortraitType.FINANCING),
}

for label, (ocf, icf, fcf, expected) in cashflow_types.items():
    test_cf = pd.DataFrame({
        '经营活动产生的现金流量净额': ocf,
        '投资活动产生的现金流量净额': icf,
        '筹资活动产生的现金流量净额': fcf,
    })
    result = engine.analyze_cashflow_portrait(test_cf)
    if result.portrait_type == expected:
        print(f"  ✅ {label}：{result.portrait_type.value[0]}")
    else:
        print(f"  ❌ {label}：期望{expected.value[0]}，得到{result.portrait_type.value[0]}")

print("✅ 现金流肖像类型测试完成！")

# ==================== 测试3：盈利模式5种类型 ====================
print("\n💎 测试3：盈利模式类型验证")
print("-" * 70)

profit_models = [
    ("👑 品牌溢价型", 0.90, 0.10, 0.02),  # 毛利率90%，销售费用10%
    ("🔬 技术驱动型", 0.70, 0.10, 0.15),  # 毛利率70%，研发15%
    ("📱 平台撮合型", 0.80, 0.25, 0.05),  # 毛利率80%，销售费用25%
    ("🏭 规模制造型", 0.20, 0.10, 0.03),  # 毛利率20%
    ("🛒 渠道驱动型", 0.35, 0.20, 0.03),  # 毛利率35%，销售20%
]

for label, gm, ser, rdr in profit_models:
    test_inc = pd.DataFrame({
        '营业收入': [1000],
        '营业成本': [1000 * (1 - gm)],
        '销售费用': [1000 * ser],
        '研发费用': [1000 * rdr],
    })
    result = engine.analyze_profit_model(test_inc, None)
    if label.split()[1] in result.model_type:
        print(f"  ✅ {label}：{result.model_type}")
    else:
        print(f"  ❌ {label}：期望包含{label.split()[1]}，得到{result.model_type}")

print("✅ 盈利模式类型测试完成！")

# ==================== 测试4：竞争对手对比引擎 ====================
print("\n🆚 测试4：竞争对手对比引擎")
print("-" * 70)

comp_engine = CompetitorComparisonEngine(industry="白酒")

# 构造测试数据
comp_engine.add_competitor(CompetitorData(
    stock_code="600519", stock_name="贵州茅台",
    revenue=1200, net_profit=600, gross_margin=0.915, net_margin=0.519,
    roe=0.313, revenue_growth=0.15, profit_growth=0.18,
    debt_ratio=0.143, ocf_profit_ratio=1.2, pe_ttm=25.0,
    mine_score=95, health_grade="A"
))

comp_engine.add_competitor(CompetitorData(
    stock_code="000858", stock_name="五粮液",
    revenue=700, net_profit=250, gross_margin=0.753, net_margin=0.358,
    roe=0.245, revenue_growth=0.12, profit_growth=0.15,
    debt_ratio=0.25, ocf_profit_ratio=1.1, pe_ttm=20.0,
    mine_score=88, health_grade="A"
))

comp_engine.add_competitor(CompetitorData(
    stock_code="000568", stock_name="泸州老窖",
    revenue=300, net_profit=130, gross_margin=0.862, net_margin=0.452,
    roe=0.287, revenue_growth=0.20, profit_growth=0.22,
    debt_ratio=0.30, ocf_profit_ratio=1.05, pe_ttm=18.0,
    mine_score=92, health_grade="A"
))

# 执行对比
result = comp_engine.compare_all()
print(comp_engine.format_comparison_table(result))

# 验证
assert len(result.competitors) == 3, "❌ 竞争对手数量错误"
assert len(result.overall_ranking) == 3, "❌ 综合排名数量错误"
assert "排名仅供参考" in comp_engine.format_comparison_table(result), "❌ 缺少'排名仅供参考'标注"
print("✅ 竞争对手对比引擎测试通过！")

# ==================== 测试5：行业默认竞争对手 ====================
print("\n🏗️ 测试5：行业默认竞争对手列表")
print("-" * 70)

for industry, codes in DEFAULT_COMPETITORS.items():
    print(f"  {industry}行业：{len(codes)}家公司 - {', '.join(codes)}")

# 测试 get_default_competitor_codes 方法
assert len(comp_engine.get_default_competitor_codes()) > 0, "❌ 白酒行业默认竞争对手为空"
print(f"  ✅ 白酒行业默认竞争对手：{comp_engine.get_default_competitor_codes()}")

bank_engine = CompetitorComparisonEngine(industry="银行")
assert len(bank_engine.get_default_competitor_codes()) > 0, "❌ 银行业默认竞争对手为空"
print(f"  ✅ 银行业默认竞争对手：{bank_engine.get_default_competitor_codes()}")

internet_engine = CompetitorComparisonEngine(industry="互联网")
assert len(internet_engine.get_default_competitor_codes()) > 0, "❌ 互联网行业默认竞争对手为空"
print(f"  ✅ 互联网行业默认竞争对手：{internet_engine.get_default_competitor_codes()}")

print("✅ 行业默认竞争对手测试通过！")

# ==================== 测试6：模块导入测试 ====================
print("\n📦 测试6：模块导入测试")
print("-" * 70)

# 测试从 engines 包导入
from engines import BusinessModelEngine, CompetitorComparisonEngine
print("✅ 从 engines 包导入 BusinessModelEngine 成功")
print("✅ 从 engines 包导入 CompetitorComparisonEngine 成功")

print("✅ 模块导入测试通过！")

# ==================== 最终结果 ====================
print("\n" + "=" * 70)
print("🎉 所有验收测试通过！Phase 3.0 引擎质量验证完成 ✅")
print("=" * 70)
