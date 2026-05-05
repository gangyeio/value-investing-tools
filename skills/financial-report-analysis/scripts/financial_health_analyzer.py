#!/usr/bin/env python3
"""
财务健康度分析器
四层架构: 商业模式画像(L0) → 排雷引擎(L1) → 脆弱性评分+财务健康度(L2) → 竞争对手对比(L3)
严格遵循唐朝《手把手教你读财报》规则

重构说明 (Phase 1.6):
- 排雷逻辑 → engines/mine_detection_engine.py
- 脆弱性评分 → engines/vulnerability_scoring_engine.py
- 健康度评分 → engines/financial_health_scoring_engine.py
- 本文件作为统一入口，整合三个引擎

Phase 3.0 新增:
- 商业模式画像 → engines/business_model_engine.py (Layer 0)
- 竞争对手对比 → engines/competitor_comparison_engine.py (Layer 3)
"""

from typing import Optional
from dataclasses import dataclass

from engines import (
    MineDetectionEngine,
    VulnerabilityScoringEngine,
    FinancialHealthScoringEngine,
    BusinessModelEngine,
    CompetitorComparisonEngine,
    MineSweepingResult,
    VulnerabilityScore,
    FinancialHealthScore,
    AnalysisResult,
    BusinessModelPortrait,
    CompetitorData,
    ComparisonResult,
)


@dataclass
class HealthScore:
    """财务健康度评分（向后兼容，仅用于通过排雷的公司）"""
    total_score: float = 0.0  # 0-100
    profitability: float = 0.0
    growth: float = 0.0
    cashflow_quality: float = 0.0
    level: str = "未知"  # 优秀/良好/一般

    # 银行业专项
    is_bank: bool = False
    bank_npl_ratio: Optional[float] = None  # 不良贷款率
    bank_provision_coverage: Optional[float] = None  # 拨备覆盖率
    bank_nim: Optional[float] = None  # 净息差
    bank_core_tier1: Optional[float] = None  # 核心一级资本充足率

    # 互联网企业专项
    is_internet: bool = False
    internet_user_value_score: float = 0.0  # 用户价值评分（权重35%）
    internet_monetization_score: float = 0.0  # 变现能力评分（权重25%）
    internet_profitability_score: float = 0.0  # 盈利能力评分（权重20%）
    internet_cashflow_quality_score: float = 0.0  # 现金流质量评分（权重15%）
    internet_innovation_score: float = 0.0  # 研发与创新评分（权重5%）

    def __post_init__(self):
        """从 FinancialHealthScore 转换"""
        pass

    @classmethod
    def from_financial_health_score(cls, fhs: FinancialHealthScore,
                                     stock_name: str = '',
                                     industry: str = '') -> 'HealthScore':
        """从新的 FinancialHealthScore 转换为旧的 HealthScore 格式"""
        result = cls(
            total_score=fhs.total_score,
            profitability=fhs.profit_quality,
            growth=fhs.growth_quality,
            cashflow_quality=fhs.cashflow_quality,
            level=fhs.level,
        )

        # 处理银行业专项指标
        if fhs.is_bank and fhs.bank_metrics:
            result.is_bank = True
            result.bank_npl_ratio = fhs.bank_metrics.npl_ratio
            result.bank_provision_coverage = fhs.bank_metrics.provision_coverage_ratio
            result.bank_nim = fhs.bank_metrics.nim
            result.bank_core_tier1 = fhs.bank_metrics.core_tier1_ratio

        # 处理互联网企业专项指标
        if fhs.is_internet and fhs.internet_metrics:
            result.is_internet = True
            result.internet_user_value_score = fhs.internet_metrics.user_value_score
            result.internet_monetization_score = fhs.internet_metrics.monetization_score
            result.internet_profitability_score = fhs.internet_metrics.profitability_score
            result.internet_cashflow_quality_score = fhs.internet_metrics.cashflow_quality_score
            result.internet_innovation_score = fhs.internet_metrics.innovation_score

        return result


class FinancialHealthAnalyzer:
    """
    财务健康度分析器（统一入口）

    四层架构 (Phase 3.0):
    0. 📊 商业模式画像：现金流肖像 + 规模效应 + 盈利模式识别
    1. 🔴 排雷引擎（一票否决，离散决策）：7大排雷规则
    2. 🟡 脆弱性评分 + 🟢 财务健康度：0-100分连续得分
    3. 🆚 竞争对手对比：同行业横向对比 + 透明化综合排名

    行业差异化阈值:
    - 白酒：应收账款容忍度最低（<5%），负债率容忍度最低（<30%）
    - 制造业：应收账款/存货容忍度适中（<20%/40%）
    - 银行：不良贷款率、拨备覆盖率、净息差（禁用资产负债率）
    - 房地产：净负债率、现金短债比
    - 互联网：现金流质量、研发投入
    - 医药：研发费用资本化率、商誉占比
    """

    def __init__(self, industry: str = 'general'):
        """
        初始化分析器

        Args:
            industry: 行业类型，用于应用差异化阈值
        """
        self.industry = industry
        self.mine_engine = MineDetectionEngine(industry)
        self.vulnerability_engine = VulnerabilityScoringEngine()
        self.health_engine = FinancialHealthScoringEngine()

    def set_industry(self, industry: str) -> None:
        """设置行业以应用差异化阈值"""
        self.industry = industry
        self.mine_engine = MineDetectionEngine(industry)

    def run_mine_sweeping(self,
                          balance: object,
                          income: object,
                          cashflow: object,
                          dividend_history: object = None,
                          financing_history: object = None) -> MineSweepingResult:
        """
        执行排雷检查（向后兼容接口）

        Args:
            balance: 资产负债表
            income: 利润表
            cashflow: 现金流量表
            dividend_history: 分红历史（可选）
            financing_history: 融资历史（可选）

        Returns:
            MineSweepingResult 对象
        """
        import pandas as pd
        balance_df = balance if isinstance(balance, pd.DataFrame) else pd.DataFrame(balance)
        income_df = income if isinstance(income, pd.DataFrame) else pd.DataFrame(income)
        cashflow_df = cashflow if isinstance(cashflow, pd.DataFrame) else pd.DataFrame(cashflow)

        dividend_series = dividend_history if isinstance(dividend_history, pd.Series) else None
        financing_series = financing_history if isinstance(financing_history, pd.Series) else None

        result, _ = self.mine_engine.run_mine_sweeping(
            balance_df, income_df, cashflow_df, dividend_series, financing_series
        )
        return result

    def calculate_vulnerability(self,
                                balance: object,
                                income: object,
                                cashflow: object) -> VulnerabilityScore:
        """
        计算脆弱性评分（向后兼容接口）

        Args:
            balance: 资产负债表
            income: 利润表
            cashflow: 现金流量表

        Returns:
            VulnerabilityScore 对象
        """
        import pandas as pd
        balance_df = balance if isinstance(balance, pd.DataFrame) else pd.DataFrame(balance)
        income_df = income if isinstance(income, pd.DataFrame) else pd.DataFrame(income)
        cashflow_df = cashflow if isinstance(cashflow, pd.DataFrame) else pd.DataFrame(cashflow)

        return self.vulnerability_engine.calculate_vulnerability(
            balance_df, income_df, cashflow_df
        )

    def calculate_health_score(self,
                               balance: object,
                               income: object,
                               cashflow: object) -> HealthScore:
        """
        计算财务健康度评分（向后兼容接口）

        Args:
            balance: 资产负债表
            income: 利润表
            cashflow: 现金流量表

        Returns:
            HealthScore 对象（旧格式）
        """
        import pandas as pd
        balance_df = balance if isinstance(balance, pd.DataFrame) else pd.DataFrame(balance)
        income_df = income if isinstance(income, pd.DataFrame) else pd.DataFrame(income)
        cashflow_df = cashflow if isinstance(cashflow, pd.DataFrame) else pd.DataFrame(cashflow)

        health_score = self.health_engine.calculate_health_score(
            balance_df, income_df, cashflow_df
        )
        return HealthScore.from_financial_health_score(health_score)

    def analyze(self,
                stock_code: str,
                stock_name: str,
                balance: object,
                income: object,
                cashflow: object,
                market: str = 'A股',
                dividend_history: object = None,
                financing_history: object = None) -> AnalysisResult:
        """
        执行完整的三层财务健康度分析

        Args:
            stock_code: 股票代码
            stock_name: 股票名称
            balance: 资产负债表
            income: 利润表
            cashflow: 现金流量表
            market: 市场类型
            dividend_history: 分红历史（可选）
            financing_history: 融资历史（可选）

        Returns:
            AnalysisResult 对象
        """
        import pandas as pd
        balance_df = balance if isinstance(balance, pd.DataFrame) else pd.DataFrame(balance)
        income_df = income if isinstance(income, pd.DataFrame) else pd.DataFrame(income)
        cashflow_df = cashflow if isinstance(cashflow, pd.DataFrame) else pd.DataFrame(cashflow)

        dividend_series = dividend_history if isinstance(dividend_history, pd.Series) else None
        financing_series = financing_history if isinstance(financing_history, pd.Series) else None

        mine_result, _ = self.mine_engine.run_mine_sweeping(
            balance_df, income_df, cashflow_df, dividend_series, financing_series
        )

        vulnerability = self.vulnerability_engine.calculate_vulnerability(
            balance_df, income_df, cashflow_df
        )

        health = None
        if mine_result.passed:
            health_score = self.health_engine.calculate_health_score(
                balance_df, income_df, cashflow_df,
                stock_name=stock_name, industry=self.industry
            )
            health = HealthScore.from_financial_health_score(health_score, stock_name, self.industry)

        if not mine_result.passed:
            overall_rating = '🔴 高风险（排雷未通过）'
            recommendation = '不建议纳入研究范围，存在明确财务风险信号'
        elif vulnerability.level == '危险':
            overall_rating = '🟠 脆弱性偏高'
            recommendation = '财务结构存在隐患，建议谨慎观察'
        elif vulnerability.level == '关注':
            overall_rating = '🟡 需关注'
            recommendation = '通过排雷但部分指标需关注，可进一步研究'
        elif health and health.level == '优秀':
            overall_rating = '🟢 财务优秀'
            recommendation = '财务质量优秀，可重点跟踪'
        elif health and health.level == '良好':
            overall_rating = '🟢 财务良好'
            recommendation = '财务状况健康，可纳入研究范围'
        else:
            overall_rating = '🟡 财务一般'
            recommendation = '财务状况尚可，需结合行业特性进一步评估'

        return AnalysisResult(
            stock_code=stock_code,
            stock_name=stock_name,
            market=market,
            mine_sweeping=mine_result,
            vulnerability=vulnerability,
            health=health,
            overall_rating=overall_rating,
            recommendation=recommendation
        )

    def format_result(self, result: AnalysisResult) -> str:
        """格式化分析结果为可读字符串（向后兼容）"""
        lines = []
        lines.append("=" * 60)
        lines.append(f"📊 财务健康度分析报告：{result.stock_name}（{result.stock_code}）")
        lines.append("=" * 60)
        lines.append(f"市场：{result.market}")
        lines.append(f"综合评级：{result.overall_rating}")
        lines.append(f"投资建议：{result.recommendation}")
        lines.append("")

        # 检查是否为银行业或互联网企业
        is_bank = result.health and hasattr(result.health, 'is_bank') and result.health.is_bank
        is_internet = result.health and hasattr(result.health, 'is_internet') and result.health.is_internet

        lines.append("【🔴 第一层：排雷结果】")
        if result.mine_sweeping.passed:
            lines.append("  ✅ 通过全部排雷检查")
        else:
            lines.append("  ❌ 发现以下风险：")
            for rule in result.mine_sweeping.failed_rules:
                lines.append(f"    - {rule}")
        lines.append("")

        lines.append("【🟡 第二层：脆弱性评分（0-100，越高越安全）】")
        lines.append(f"  总分：{result.vulnerability.total_score} 分")
        lines.append(f"  等级：{result.vulnerability.level}")
        lines.append("  各维度得分：")
        for dim, score in result.vulnerability.dimensions.items():
            lines.append(f"    - {dim}: {score} 分")
        lines.append("")

        if result.health:
            if is_bank:
                # 银行业专项分析
                lines.append("【🏦 第三层：银行业专项健康度分析】")
                lines.append(f"  总分：{result.health.total_score} 分")
                lines.append(f"  等级：{result.health.level}")
                lines.append("")
                lines.append("  专项指标评分（权重）：")
                if result.health.bank_npl_ratio is not None:
                    npl_status = "✅" if result.health.bank_npl_ratio < 1 else ("⚠️" if result.health.bank_npl_ratio <= 3 else "🔴")
                    lines.append(f"    {npl_status} 不良贷款率：{result.health.bank_npl_ratio:.2f}%（权重25%）")
                if result.health.bank_provision_coverage is not None:
                    prov_status = "✅" if result.health.bank_provision_coverage > 300 else ("⚠️" if result.health.bank_provision_coverage >= 150 else "🔴")
                    lines.append(f"    {prov_status} 拨备覆盖率：{result.health.bank_provision_coverage:.2f}%（权重25%）")
                if result.health.bank_nim is not None:
                    nim_status = "✅" if result.health.bank_nim > 2.5 else ("⚠️" if result.health.bank_nim >= 1.5 else "🔴")
                    lines.append(f"    {nim_status} 净息差：{result.health.bank_nim:.2f}%（权重20%）")
                if result.health.bank_core_tier1 is not None:
                    core_status = "✅" if result.health.bank_core_tier1 > 12 else ("⚠️" if result.health.bank_core_tier1 >= 8.5 else "🔴")
                    lines.append(f"    {core_status} 核心一级资本充足率：{result.health.bank_core_tier1:.2f}%（权重30%）")
            elif is_internet:
                # 互联网企业专项分析
                lines.append("【🌐 第三层：互联网企业专项健康度分析】")
                lines.append(f"  总分：{result.health.total_score} 分")
                lines.append(f"  等级：{result.health.level}")
                lines.append("")
                lines.append("  专项指标评分（权重）：")
                # 用户价值（权重35%）
                uv_score = result.health.internet_user_value_score
                uv_status = "✅" if uv_score >= 70 else ("⚠️" if uv_score >= 50 else "🔴")
                lines.append(f"    {uv_status} 用户价值：{uv_score:.1f} 分（权重35%）")
                # 变现能力（权重25%）
                mon_score = result.health.internet_monetization_score
                mon_status = "✅" if mon_score >= 70 else ("⚠️" if mon_score >= 50 else "🔴")
                lines.append(f"    {mon_status} 变现能力：{mon_score:.1f} 分（权重25%）")
                # 盈利能力（权重20%）
                prof_score = result.health.internet_profitability_score
                prof_status = "✅" if prof_score >= 70 else ("⚠️" if prof_score >= 50 else "🔴")
                lines.append(f"    {prof_status} 盈利能力：{prof_score:.1f} 分（权重20%）")
                # 现金流质量（权重15%）
                cf_score = result.health.internet_cashflow_quality_score
                cf_status = "✅" if cf_score >= 70 else ("⚠️" if cf_score >= 50 else "🔴")
                lines.append(f"    {cf_status} 现金流质量：{cf_score:.1f} 分（权重15%）")
                # 研发与创新（权重5%）
                inn_score = result.health.internet_innovation_score
                inn_status = "✅" if inn_score >= 70 else ("⚠️" if inn_score >= 50 else "🔴")
                lines.append(f"    {inn_status} 研发与创新：{inn_score:.1f} 分（权重5%）")
            else:
                # 非银行业、非互联网企业常规分析
                lines.append("【🟢 第三层：财务健康度（仅通过排雷企业）】")
                lines.append(f"  总分：{result.health.total_score} 分")
                lines.append(f"  等级：{result.health.level}")
                lines.append(f"    - 盈利能力：{result.health.profitability} 分")
                lines.append(f"    - 成长性：{result.health.growth} 分")
                lines.append(f"    - 现金流质量：{result.health.cashflow_quality} 分")
        else:
            lines.append("【🟢 第三层：财务健康度】")
            lines.append("  ⚠️  未通过排雷，跳过健康度评估")

        lines.append("")
        lines.append("=" * 60)

        return "\n".join(lines)


if __name__ == "__main__":
    print("FinancialHealthAnalyzer 已加载，使用 test_analyzer.py 进行测试")
