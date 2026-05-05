#!/usr/bin/env python3
"""
财务分析引擎包
四层架构：商业模式画像(L0) → 排雷(L1) → 脆弱性+健康度(L2) → 竞争对手对比(L3)
"""

from .common import (
    MineSweepingResult,
    VulnerabilityScore,
    FinancialHealthScore,
    AnalysisResult
)
from .mine_detection_engine import MineDetectionEngine
from .vulnerability_scoring_engine import VulnerabilityScoringEngine
from .financial_health_scoring_engine import FinancialHealthScoringEngine
from .business_model_engine import (
    BusinessModelEngine,
    BusinessModelPortrait,
    CashflowPortrait,
    CashflowPortraitType,
    ScaleEffectResult,
    ProfitModelResult
)
from .competitor_comparison_engine import (
    CompetitorComparisonEngine,
    CompetitorData,
    ComparisonResult,
    DEFAULT_COMPETITORS,
)

__all__ = [
    'MineSweepingResult',
    'VulnerabilityScore',
    'FinancialHealthScore',
    'AnalysisResult',
    'MineDetectionEngine',
    'VulnerabilityScoringEngine',
    'FinancialHealthScoringEngine',
    'BusinessModelEngine',
    'BusinessModelPortrait',
    'CashflowPortrait',
    'CashflowPortraitType',
    'ScaleEffectResult',
    'ProfitModelResult',
    'CompetitorComparisonEngine',
    'CompetitorData',
    'ComparisonResult',
    'DEFAULT_COMPETITORS',
]
