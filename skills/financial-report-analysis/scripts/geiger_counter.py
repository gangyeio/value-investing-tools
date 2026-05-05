#!/usr/bin/env python3
"""
📡 价值投资盖革计数器 - 主入口
整合所有分析引擎：排雷 + 财务指标 + 数据获取
"""

import sys
import pandas as pd

# 导入所有子模块
from financial_analyzer import FinancialReportAnalyzer
from financial_metrics import FinancialMetrics
from stock_data_fetcher import StockDataFetcher


class GeigerCounter:
    """
    价值投资盖革计数器 - 整合分析主引擎
    
    功能整合：
    1. 数据获取层（Phase 1）：一键获取所有财务数据
    2. 财务指标计算（Phase 0.5）：7个核心财务指标
    3. 基础排雷分析（Phase 0）：基础排雷+护城河验证
    4. 财报健康度分析（Phase 1.5）：三层架构深度分析
    """
    
    def __init__(self):
        self.fetcher = StockDataFetcher()
        self.metrics_calculator = FinancialMetrics()
        self.basic_analyzer = FinancialReportAnalyzer()
    
    def analyze_stock(self, stock_code: str, show_details: bool = True) -> dict:
        """
        执行完整的股票分析
        
        Args:
            stock_code: 股票代码
            show_details: 是否显示详细结果
            
        Returns:
            分析结果字典
        """
        print(f"📡 开始分析 {stock_code}...")
        
        # 第一步：获取数据
        print("  🔍 正在获取财务数据...")
        all_data = self.fetcher.fetch_all(stock_code)
        
        if all_data['利润表'] is None:
            print(f"  ❌ 获取数据失败，请检查股票代码")
            return {'success': False, 'error': '数据获取失败'}
        
        stock_name = all_data.get('name', stock_code)
        print(f"  ✅ 数据获取成功：{stock_name}")
        
        # 第二步：计算核心财务指标
        print("  📊 正在计算核心财务指标...")
        metrics_result = self.metrics_calculator.calculate_all(
            all_data['利润表'],
            all_data['资产负债表'],
            all_data['现金流量表']
        )
        
        # 第三步：基础排雷分析
        print("  ⚡ 正在执行基础排雷分析...")
        basic_result = self.basic_analyzer.analyze(stock_code)
        
        # 整合结果
        result = {
            'success': True,
            'stock_code': stock_code,
            'stock_name': stock_name,
            'valuation': all_data['valuation'],
            'metrics': metrics_result,
            'basic_analysis': basic_result,
        }
        
        # 输出结果
        if show_details:
            self._print_result(result)
        
        return result
    
    def _print_result(self, result: dict):
        """打印分析结果"""
        print("\n" + "=" * 60)
        print(f"📡 价值投资盖革计数器分析报告")
        print("=" * 60)
        print(f"📌 股票：{result['stock_name']} ({result['stock_code']})")
        
        # 估值信息
        val = result['valuation']
        if val:
            print(f"🏭 行业：{val.get('industry', '未知')}")
            print(f"💹 PE(TTM)：{val.get('pe_ttm', 'N/A')}")
        
        # 核心财务指标
        print("\n" + "-" * 60)
        print("📊 核心财务指标")
        print("-" * 60)
        m = result['metrics']
        roe = m.get('roe')
        gross_margin = m.get('gross_margin')
        net_margin = m.get('net_margin')
        debt_ratio = m.get('debt_ratio')
        ocf_debt = m.get('ocf_to_debt')
        revenue_cagr = m.get('revenue_cagr_3y')

        print(f"  ROE(净资产收益率):    {roe:.2f}%" if roe is not None else "  ROE(净资产收益率):    数据不足")
        print(f"  毛利率:              {gross_margin:.2f}%" if gross_margin is not None else "  毛利率:              数据不足")
        print(f"  净利率:              {net_margin:.2f}%" if net_margin is not None else "  净利率:              数据不足")
        print(f"  资产负债率:          {debt_ratio:.2f}%" if debt_ratio is not None else "  资产负债率:          数据不足")
        print(f"  经营现金流/总负债:    {ocf_debt:.2f}%" if ocf_debt is not None else "  经营现金流/总负债:    数据不足")
        print(f"  营收CAGR(近3年):     {revenue_cagr:.2f}%" if revenue_cagr is not None else "  营收CAGR(近3年):     数据不足")
        
        # 基础分析结果
        print("\n" + "-" * 60)
        print("⚡ 基础排雷分析结果")
        print("-" * 60)
        b = result['basic_analysis']
        print(f"  🎯 总评级：{b['rating']}")
        print(f"  ✅ 核心亮点：")
        for i, h in enumerate(b.get('highlights', []), 1):
            print(f"     {i}. {h}")
        print(f"  ⚠️ 主要风险：")
        for i, r in enumerate(b.get('risks', []), 1):
            print(f"     {i}. {r}")
        print(f"  💡 研究建议：{b['suggestion']}")
        
        print("\n" + "=" * 60)
        print("✅ 分析完成")
        print("=" * 60)
    
    def batch_analyze_batch(self, stock_codes: list) -> dict:
        """批量分析多个股票"""
        results = {}
        for code in stock_codes:
            results[code] = self.analyze_stock(code, show_details=False)
        return results


# ================ 命令行入口 ================
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("=" * 60)
        print("📡 价值投资盖革计数器")
        print("=" * 60)
        print("用法: python geiger_counter.py <股票代码>")
        print("示例: python geiger_counter.py 600519")
        print("\n功能：")
        print("  ✅ Phase 0: 基础排雷分析（已完成）")
        print("  ✅ Phase 0.5: 7个核心财务指标计算（已完成）")
        print("  ✅ Phase 1: 自动获取财务数据（已完成）")
        print("  ⏳ Phase 1.5: 三层架构财报健康度分析（开发中）")
        print()
        sys.exit(0)
    
    counter = GeigerCounter()
    counter.analyze_stock(sys.argv[1])
