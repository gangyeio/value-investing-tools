#!/usr/bin/env python3
"""
财务分析共享数据类
包含排雷、脆弱性评分、健康度评分的通用数据结构
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class MineSweepingResult:
    """排雷结果"""
    passed: bool = True
    failed_rules: List[str] = field(default_factory=list)
    details: Dict = field(default_factory=dict)

    def __post_init__(self):
        if self.failed_rules:
            self.passed = False


@dataclass
class VulnerabilityScore:
    """脆弱性评分"""
    total_score: float = 0.0  # 0-100，越低越脆弱
    dimensions: Dict[str, float] = field(default_factory=dict)
    level: str = "未知"  # 安全/关注/危险


@dataclass
class BankSpecificMetrics:
    """银行业专项指标"""
    npl_ratio: Optional[float] = None  # 不良贷款率（%）
    provision_coverage_ratio: Optional[float] = None  # 拨备覆盖率（%）
    nim: Optional[float] = None  # 净息差（%）
    core_tier1_ratio: Optional[float] = None  # 核心一级资本充足率（%）

    # 各指标评分（0-100）
    npl_score: float = 0.0  # 不良贷款率评分（权重25%）
    provision_score: float = 0.0  # 拨备覆盖率评分（权重25%）
    nim_score: float = 0.0  # 净息差评分（权重20%）
    core_tier1_score: float = 0.0  # 核心一级资本充足率评分（权重30%）


@dataclass
class InternetSpecificMetrics:
    """互联网企业专项指标"""
    # 用户价值维度（权重35%）
    user_growth_rate: Optional[float] = None  # 用户同比增长率（%）
    mau: Optional[float] = None  # 月活跃用户数
    dau: Optional[float] = None  # 日活跃用户数
    user_retention_rate: Optional[float] = None  # 用户留存率（%）
    user_value_score: float = 0.0  # 用户价值评分（0-100）

    # 变现能力维度（权重25%）
    arpu: Optional[float] = None  # 每用户平均收入
    arpu_growth: Optional[float] = None  # ARPU同比增长率（%）
    paid_rate: Optional[float] = None  # 付费率（%）
    revenue_growth: Optional[float] = None  # 营收增长率（%）
    monetization_score: float = 0.0  # 变现能力评分（0-100）

    # 盈利能力维度（权重20%）
    gross_margin: Optional[float] = None  # 毛利率（%）
    selling_expense_ratio: Optional[float] = None  # 销售费用率（%）
    admin_expense_ratio: Optional[float] = None  # 管理费用率（%）
    rd_expense_ratio: Optional[float] = None  # 研发费用率（%）
    non_gaap_net_margin: Optional[float] = None  # Non-GAAP净利润率（%）
    profitability_score: float = 0.0  # 盈利能力评分（0-100）

    # 现金流质量维度（权重15%）
    ocf_to_np: Optional[float] = None  # 经营现金流/净利润（%）
    free_cash_flow: Optional[float] = None  # 自由现金流
    advance_receipts_ratio: Optional[float] = None  # 预收款比例（%）
    cashflow_quality_score: float = 0.0  # 现金流质量评分（0-100）

    # 研发与创新维度（权重5%）
    rd_ratio: Optional[float] = None  # 研发费用率（%）
    rd_capitalization_ratio: Optional[float] = None  # 研发费用资本化比例（%）
    innovation_score: float = 0.0  # 研发与创新评分（0-100）


@dataclass
class FinancialHealthScore:
    """财务健康度评分（仅用于通过排雷的公司）"""
    total_score: float = 0.0  # 0-100
    cashflow_quality: float = 0.0  # 权重30%
    asset_quality: float = 0.0  # 权重25%
    debt_structure: float = 0.0  # 权重20%
    profit_quality: float = 0.0  # 权重15%
    growth_quality: float = 0.0  # 权重10%
    level: str = "未知"  # 优秀/良好/一般

    # 银行业专项（仅银行业使用）
    is_bank: bool = False
    bank_metrics: Optional[BankSpecificMetrics] = None

    # 互联网企业专项（仅互联网企业使用）
    is_internet: bool = False
    internet_metrics: Optional[InternetSpecificMetrics] = None


@dataclass
class AnalysisResult:
    """完整分析结果"""
    stock_code: str
    stock_name: str
    market: str
    mine_sweeping: MineSweepingResult
    vulnerability: VulnerabilityScore
    health: Optional[FinancialHealthScore]
    overall_rating: str
    recommendation: str
