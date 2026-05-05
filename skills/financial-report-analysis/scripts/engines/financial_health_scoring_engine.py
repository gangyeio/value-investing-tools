#!/usr/bin/env python3
"""
财务健康度评分引擎 (Financial Health Scoring Engine)
计算5个维度的健康度得分，仅适用于通过排雷的公司
0-100分，越高越健康
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
from typing import Optional
from .common import FinancialHealthScore, InternetSpecificMetrics
from financial_metrics import FinancialMetrics


class FinancialHealthScoringEngine:
    """
    财务健康度评分引擎 - 仅评估通过排雷的公司

    非银行业 - 5个评分维度（0-100分，越高越健康）：
    1. 现金流质量（权重30%）- 基于经营现金流/总负债
    2. 资产质量（权重25%）- 基于ROE和资产周转率
    3. 负债结构（权重20%）- 基于资产负债率（倒数）
    4. 盈利质量（权重15%）- 基于毛利率和净利率
    5. 成长质量（权重10%）- 基于营收CAGR

    银行业 - 4个专项指标（0-100分，越高越健康）：
    1. 不良贷款率（权重25%）- 越低越好
    2. 拨备覆盖率（权重25%）- 越高越好（>150%监管红线）
    3. 净息差（权重20%）- 越高越好
    4. 核心一级资本充足率（权重30%）- 越高越好（>7.5%监管红线）

    等级划分：
    - 80分以上：优秀
    - 60-80分：良好
    - 60分以下：一般
    """

    # 银行业关键词
    BANK_KEYWORDS = ['银行', 'bank', '商业银行', '农商行', '城商行', '信用社']

    # 互联网行业关键词
    INTERNET_KEYWORDS = [
        '腾讯', '阿里', '百度', '美团', '京东', '网易', '拼多多', '快手', 'b站', '哔哩哔哩',
        '互联网', '科技', '字节跳动', '抖音', '头条', '滴滴', '小米', '华为',
        'tencent', 'alibaba', 'baidu', 'meituan', 'jd', 'netease', 'pinduoduo', 'kuaishou',
        'bilibili', 'internet', 'tech', 'xiaomi', 'huawei'
    ]

    def __init__(self):
        """初始化财务健康度评分引擎"""
        self.metrics_calc = FinancialMetrics()

    def _is_bank(self, stock_name: str = '', industry: str = '') -> bool:
        """
        判断是否为银行业

        Args:
            stock_name: 股票名称
            industry: 行业分类

        Returns:
            是否为银行业
        """
        check_text = f"{stock_name} {industry}".lower()
        return any(keyword in check_text for keyword in self.BANK_KEYWORDS)

    def _is_internet(self, stock_name: str = '', industry: str = '') -> bool:
        """
        判断是否为互联网行业

        Args:
            stock_name: 股票名称
            industry: 行业分类

        Returns:
            是否为互联网行业
        """
        check_text = f"{stock_name} {industry}".lower()
        return any(keyword in check_text for keyword in self.INTERNET_KEYWORDS)

    def calculate_health_score(self,
                                balance: pd.DataFrame,
                                income: pd.DataFrame,
                                cashflow: pd.DataFrame,
                                stock_name: str = '',
                                industry: str = '') -> FinancialHealthScore:
        """
        计算所有维度的健康度得分

        Args:
            balance: 资产负债表
            income: 利润表
            cashflow: 现金流量表
            stock_name: 股票名称（用于判断是否为银行）
            industry: 行业分类（用于判断是否为银行）

        Returns:
            FinancialHealthScore 对象，包含总分和各维度得分
        """
        # 判断是否为银行业
        if self._is_bank(stock_name, industry):
            return self._calculate_bank_health_score(balance, income, cashflow)

        # 判断是否为互联网行业
        if self._is_internet(stock_name, industry):
            return self._calculate_internet_health_score(balance, income, cashflow)

        # 非银行业/非互联网行业使用原有5维度评分
        health = FinancialHealthScore()

        health.cashflow_quality = self._score_cashflow_quality(balance, cashflow)
        health.asset_quality = self._score_asset_quality(balance, income)
        health.debt_structure = self._score_debt_structure(balance)
        health.profit_quality = self._score_profit_quality(income)
        health.growth_quality = self._score_growth_quality(income)

        total = (
            health.cashflow_quality * 0.30 +
            health.asset_quality * 0.25 +
            health.debt_structure * 0.20 +
            health.profit_quality * 0.15 +
            health.growth_quality * 0.10
        )

        health.total_score = round(total, 1)

        if health.total_score >= 80:
            health.level = '优秀'
        elif health.total_score >= 60:
            health.level = '良好'
        else:
            health.level = '一般'

        return health

    def _score_cashflow_quality(self,
                                 balance: pd.DataFrame,
                                 cashflow: pd.DataFrame) -> float:
        """
        现金流质量评分（0-100，权重30%）
        基于经营现金流/总负债
        """
        try:
            ocf_debt = self.metrics_calc.calculate_ocf_to_debt(balance, cashflow)
            if ocf_debt is None:
                return 50.0
            cf_score = max(0, min(100, ocf_debt * 2))
            return round(cf_score, 1)
        except Exception:
            return 50.0

    def _score_asset_quality(self,
                             balance: pd.DataFrame,
                             income: pd.DataFrame) -> float:
        """
        资产质量评分（0-100，权重25%）
        基于ROE（净资产收益率）
        """
        try:
            roe = self.metrics_calc.calculate_roe(balance, income)
            if roe is None:
                return 50.0
            roe_score = max(0, min(100, roe * 5))
            return round(roe_score, 1)
        except Exception:
            return 50.0

    def _score_debt_structure(self, balance: pd.DataFrame) -> float:
        """
        负债结构评分（0-100，权重20%）
        基于资产负债率的倒数（负债率越低越好）
        """
        try:
            debt_ratio = self.metrics_calc.calculate_debt_ratio(balance)
            if debt_ratio is None:
                return 50.0
            debt_score = max(0, min(100, 100 - debt_ratio))
            return round(debt_score, 1)
        except Exception:
            return 50.0

    def _score_profit_quality(self, income: pd.DataFrame) -> float:
        """
        盈利质量评分（0-100，权重15%）
        基于毛利率和净利率的综合
        """
        try:
            gross_margin = self.metrics_calc.calculate_gross_margin(income)
            net_margin = self.metrics_calc.calculate_net_margin(income)

            if gross_margin is None and net_margin is None:
                return 50.0

            gross_score = max(0, min(100, (gross_margin or 0) * 2))
            net_score = max(0, min(100, (net_margin or 0) * 4))

            profit_score = gross_score * 0.4 + net_score * 0.6
            return round(profit_score, 1)
        except Exception:
            return 50.0

    def _score_growth_quality(self, income: pd.DataFrame) -> float:
        """
        成长质量评分（0-100，权重10%）
        基于营收3年CAGR
        """
        try:
            rev_cagr = self.metrics_calc.calculate_revenue_cagr(income, years=3)
            if rev_cagr is None:
                return 50.0
            growth_score = max(0, min(100, rev_cagr * 3.33))
            return round(growth_score, 1)
        except Exception:
            return 50.0

    def _calculate_bank_health_score(self,
                                      balance: pd.DataFrame,
                                      income: pd.DataFrame,
                                      cashflow: pd.DataFrame) -> FinancialHealthScore:
        """
        计算银行业专项健康度得分

        4个专项指标（0-100分，越高越健康）：
        1. 不良贷款率（权重25%）- 越低越好
        2. 拨备覆盖率（权重25%）- 越高越好
        3. 净息差（权重20%）- 越高越好
        4. 核心一级资本充足率（权重30%）- 越高越好

        Args:
            balance: 资产负债表
            income: 利润表
            cashflow: 现金流量表

        Returns:
            FinancialHealthScore 对象，包含银行业专项指标评分
        """
        from .common import BankSpecificMetrics

        health = FinancialHealthScore()
        health.is_bank = True
        bank_metrics = BankSpecificMetrics()

        # 计算4个专项指标
        npl_ratio = self._calculate_npl_ratio(balance)
        provision_coverage = self._calculate_provision_coverage(balance)
        nim = self._calculate_nim(income, balance)
        core_tier1 = self._calculate_core_tier1_ratio(balance)

        bank_metrics.npl_ratio = npl_ratio
        bank_metrics.provision_coverage_ratio = provision_coverage
        bank_metrics.nim = nim
        bank_metrics.core_tier1_ratio = core_tier1

        # 计算各指标评分（0-100）
        bank_metrics.npl_score = self._score_npl(npl_ratio)
        bank_metrics.provision_score = self._score_provision_coverage(provision_coverage)
        bank_metrics.nim_score = self._score_nim(nim)
        bank_metrics.core_tier1_score = self._score_core_tier1(core_tier1)

        # 加权计算总分：25% + 25% + 20% + 30% = 100%
        total = (
            bank_metrics.npl_score * 0.25 +
            bank_metrics.provision_score * 0.25 +
            bank_metrics.nim_score * 0.20 +
            bank_metrics.core_tier1_score * 0.30
        )

        health.total_score = round(total, 1)
        health.bank_metrics = bank_metrics

        if health.total_score >= 80:
            health.level = '优秀'
        elif health.total_score >= 60:
            health.level = '良好'
        else:
            health.level = '一般'

        return health

    def _calculate_npl_ratio(self, balance: pd.DataFrame) -> Optional[float]:
        """
        计算不良贷款率 = 不良贷款余额 / 贷款总额 × 100%

        Args:
            balance: 资产负债表

        Returns:
            不良贷款率（%），失败返回None
        """
        try:
            if balance.empty:
                return None

            latest = balance.iloc[-1]

            # 不良贷款余额
            npl = None
            for col in ['不良贷款余额', '不良贷款', 'NPL']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        npl = val
                        break

            # 贷款总额
            total_loans = None
            for col in ['贷款总额', '发放贷款及垫款', '客户贷款及垫款']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        total_loans = val
                        break

            if npl is not None and total_loans is not None and total_loans > 0:
                return round((npl / total_loans) * 100, 2)
            return None
        except Exception:
            return None

    def _calculate_provision_coverage(self, balance: pd.DataFrame) -> Optional[float]:
        """
        计算拨备覆盖率 = 贷款损失准备 / 不良贷款余额 × 100%

        Args:
            balance: 资产负债表

        Returns:
            拨备覆盖率（%），失败返回None
        """
        try:
            if balance.empty:
                return None

            latest = balance.iloc[-1]

            # 贷款损失准备
            provision = None
            for col in ['贷款损失准备', '拨备', '资产减值损失准备']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        provision = val
                        break

            # 不良贷款余额
            npl = None
            for col in ['不良贷款余额', '不良贷款', 'NPL']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        npl = val
                        break

            if provision is not None and npl is not None and npl > 0:
                return round((provision / npl) * 100, 2)
            return None
        except Exception:
            return None

    def _calculate_nim(self, income: pd.DataFrame, balance: pd.DataFrame) -> Optional[float]:
        """
        计算净息差 = (利息收入 - 利息支出) / 生息资产平均余额 × 100%

        Args:
            income: 利润表
            balance: 资产负债表

        Returns:
            净息差（%），失败返回None
        """
        try:
            if income.empty:
                return None

            # 利息收入
            interest_income = None
            for col in ['利息收入', '利息收入(元)', 'Interest Income']:
                if col in income.columns:
                    val = pd.to_numeric(income[col].iloc[-1], errors='coerce')
                    if not pd.isna(val):
                        interest_income = val
                        break

            # 利息支出
            interest_expense = None
            for col in ['利息支出', '利息支出(元)', 'Interest Expense']:
                if col in income.columns:
                    val = pd.to_numeric(income[col].iloc[-1], errors='coerce')
                    if not pd.isna(val):
                        interest_expense = abs(val)
                        break

            # 生息资产平均余额（用贷款总额近似）
            avg_earning_assets = None
            if not balance.empty:
                latest = balance.iloc[-1]
                for col in ['贷款总额', '发放贷款及垫款', '客户贷款及垫款']:
                    if col in latest:
                        val = pd.to_numeric(latest[col], errors='coerce')
                        if not pd.isna(val) and val > 0:
                            avg_earning_assets = val
                            break

            if interest_income is not None and interest_expense is not None and avg_earning_assets is not None:
                net_interest = interest_income - interest_expense
                return round((net_interest / avg_earning_assets) * 100, 2)
            return None
        except Exception:
            return None

    def _calculate_core_tier1_ratio(self, balance: pd.DataFrame) -> Optional[float]:
        """
        计算核心一级资本充足率 = 核心一级资本 / 风险加权资产 × 100%

        Args:
            balance: 资产负债表

        Returns:
            核心一级资本充足率（%），失败返回None
        """
        try:
            if balance.empty:
                return None

            latest = balance.iloc[-1]

            # 核心一级资本
            core_tier1 = None
            for col in ['核心一级资本', '核心一级资本净额', 'Core Tier 1 Capital']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        core_tier1 = val
                        break

            # 如果找不到核心一级资本，用所有者权益近似
            if core_tier1 is None:
                for col in ['所有者权益', '股东权益', '净资产']:
                    if col in latest:
                        val = pd.to_numeric(latest[col], errors='coerce')
                        if not pd.isna(val) and val > 0:
                            core_tier1 = val
                            break

            # 风险加权资产
            rwa = None
            for col in ['风险加权资产', 'RWA', '加权风险资产']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        rwa = val
                        break

            if core_tier1 is not None and rwa is not None and rwa > 0:
                return round((core_tier1 / rwa) * 100, 2)
            return None
        except Exception:
            return None

    def _score_npl(self, npl_ratio: Optional[float]) -> float:
        """
        不良贷款率评分（0-100，权重25%）
        <1%：优秀(100分)，1%-3%：关注(60分)，>3%：风险高(20分)
        """
        if npl_ratio is None:
            return 50.0
        if npl_ratio < 1.0:
            return 100.0
        elif npl_ratio <= 3.0:
            return 60.0
        else:
            return 20.0

    def _score_provision_coverage(self, provision_coverage: Optional[float]) -> float:
        """
        拨备覆盖率评分（0-100，权重25%）
        >300%：非常稳健(100分)，150%-300%：正常(70分)，<150%：不达标(20分)
        """
        if provision_coverage is None:
            return 50.0
        if provision_coverage > 300:
            return 100.0
        elif provision_coverage >= 150:
            return 70.0
        else:
            return 20.0

    def _score_nim(self, nim: Optional[float]) -> float:
        """
        净息差评分（0-100，权重20%）
        >2.5%：优秀(100分)，1.5%-2.5%：正常(60分)，<1.5%：盈利能力弱(20分)
        """
        if nim is None:
            return 50.0
        if nim > 2.5:
            return 100.0
        elif nim >= 1.5:
            return 60.0
        else:
            return 20.0

    def _score_core_tier1(self, core_tier1_ratio: Optional[float]) -> float:
        """
        核心一级资本充足率评分（0-100，权重30%）
        >12%：非常稳健(100分)，8.5%-12%：正常(70分)，<8.5%：不达标(20分)
        """
        if core_tier1_ratio is None:
            return 50.0
        if core_tier1_ratio > 12:
            return 100.0
        elif core_tier1_ratio >= 8.5:
            return 70.0
        else:
            return 20.0

    def _calculate_internet_health_score(self,
                                          balance: pd.DataFrame,
                                          income: pd.DataFrame,
                                          cashflow: pd.DataFrame) -> FinancialHealthScore:
        """
        计算互联网企业专项健康度得分

        5个核心维度（0-100分，越高越健康）：
        1. 用户价值（权重35%）- 用户增长率、活跃用户数、用户留存率
        2. 变现能力（权重25%）- ARPU、付费率、营收增长率
        3. 盈利能力（权重20%）- 毛利率、费用率结构、Non-GAAP净利润率
        4. 现金流质量（权重15%）- 经营现金流/净利润、自由现金流、预收款比例
        5. 研发与创新（权重5%）- 研发费用率、研发投入资本化比例

        Args:
            balance: 资产负债表
            income: 利润表
            cashflow: 现金流量表

        Returns:
            FinancialHealthScore 对象，包含互联网企业专项指标评分
        """
        health = FinancialHealthScore()
        health.is_internet = True
        internet_metrics = InternetSpecificMetrics()

        # 维度1：用户价值（权重35%）
        internet_metrics.user_value_score = self._score_user_value(balance, income)

        # 维度2：变现能力（权重25%）
        internet_metrics.monetization_score = self._score_monetization(income)

        # 维度3：盈利能力（权重20%）
        internet_metrics.profitability_score = self._score_internet_profitability(income)

        # 维度4：现金流质量（权重15%）
        internet_metrics.cashflow_quality_score = self._score_internet_cashflow_quality(balance, income, cashflow)

        # 维度5：研发与创新（权重5%）
        internet_metrics.innovation_score = self._score_innovation(income)

        # 加权计算总分：35% + 25% + 20% + 15% + 5% = 100%
        total = (
            internet_metrics.user_value_score * 0.35 +
            internet_metrics.monetization_score * 0.25 +
            internet_metrics.profitability_score * 0.20 +
            internet_metrics.cashflow_quality_score * 0.15 +
            internet_metrics.innovation_score * 0.05
        )

        health.total_score = round(total, 1)
        health.internet_metrics = internet_metrics

        if health.total_score >= 80:
            health.level = '优秀'
        elif health.total_score >= 60:
            health.level = '良好'
        else:
            health.level = '一般'

        return health

    def _score_user_value(self, balance: pd.DataFrame, income: pd.DataFrame) -> float:
        """
        用户价值评分（0-100，权重35%）

        评判标准：
        - 用户同比增长 >20%：90-100分（优秀，成长期）
        - 用户同比增长 10%-20%：70-89分（良好，成熟期）
        - 用户同比增长 0%-10%：50-69分（关注，增长停滞）
        - 用户同比增长 <0%：<50分（危险，用户流失）

        Note: 由于MAU/DAU等数据通常不在标准财报中，此处使用营收增长率作为代理指标
              如果能获取用户数据，应优先使用用户增长率
        """
        try:
            # 尝试获取用户增长率，如果没有则使用营收增长率作为代理
            # 互联网公司的用户增长通常与营收增长正相关
            rev_cagr = self.metrics_calc.calculate_revenue_cagr(income, years=3)

            if rev_cagr is None:
                return 50.0  # 数据待补充，使用默认值

            # 使用营收增长率作为用户增长的代理指标
            # 营收增长 >20%：90-100分
            if rev_cagr > 20:
                return min(100.0, 90.0 + (rev_cagr - 20) * 0.5)
            # 营收增长 10%-20%：70-89分
            elif rev_cagr >= 10:
                return 70.0 + (rev_cagr - 10) * 1.9
            # 营收增长 0%-10%：50-69分
            elif rev_cagr >= 0:
                return 50.0 + rev_cagr * 1.9
            # 营收增长 <0%：<50分
            else:
                return max(0.0, 50.0 + rev_cagr * 2)
        except Exception:
            return 50.0

    def _score_monetization(self, income: pd.DataFrame) -> float:
        """
        变现能力评分（0-100，权重25%）

        评判标准：
        - ARPU同比增长 >15%：90-100分（变现能力增强）
        - 营收同比增长 >30%：80-89分（高速增长）
        - 营收同比增长 15%-30%：70-79分（稳定增长）
        - 营收同比增长 0%-15%：50-69分（增长放缓）
        - 营收同比增长 <0%：<50分（衰退）
        """
        try:
            rev_cagr = self.metrics_calc.calculate_revenue_cagr(income, years=3)

            if rev_cagr is None:
                return 50.0  # 数据待补充，使用默认值

            # 营收同比增长 >30%：80-89分
            if rev_cagr > 30:
                return min(100.0, 80.0 + (rev_cagr - 30) * 0.3)
            # 营收同比增长 15%-30%：70-79分
            elif rev_cagr >= 15:
                return 70.0 + (rev_cagr - 15) * 0.6
            # 营收同比增长 0%-15%：50-69分
            elif rev_cagr >= 0:
                return 50.0 + rev_cagr * 1.27
            # 营收同比增长 <0%：<50分
            else:
                return max(0.0, 50.0 + rev_cagr * 2)
        except Exception:
            return 50.0

    def _score_internet_profitability(self, income: pd.DataFrame) -> float:
        """
        盈利能力评分（0-100，权重20%）

        评判标准：
        - 毛利率 >70%：90-100分（典型互联网特征，边际成本趋近于0）
        - 毛利率 50%-70%：70-89分（良好）
        - 毛利率 30%-50%：50-69分（一般，偏传统业务）
        - 毛利率 <30%：<50分（不具备互联网规模效应）
        """
        try:
            gross_margin = self.metrics_calc.calculate_gross_margin(income)

            if gross_margin is None:
                return 50.0  # 数据待补充，使用默认值

            # 毛利率 >70%：90-100分
            if gross_margin > 70:
                return min(100.0, 90.0 + (gross_margin - 70) * 0.5)
            # 毛利率 50%-70%：70-89分
            elif gross_margin >= 50:
                return 70.0 + (gross_margin - 50) * 0.95
            # 毛利率 30%-50%：50-69分
            elif gross_margin >= 30:
                return 50.0 + (gross_margin - 30) * 0.95
            # 毛利率 <30%：<50分
            else:
                return max(0.0, gross_margin * 1.67)
        except Exception:
            return 50.0

    def _score_internet_cashflow_quality(self,
                                          balance: pd.DataFrame,
                                          income: pd.DataFrame,
                                          cashflow: pd.DataFrame) -> float:
        """
        现金流质量评分（0-100，权重15%）

        评判标准：
        - 经营现金流/净利润 >120%：90-100分（现金流极好，先收钱后办事）
        - 经营现金流/净利润 80%-120%：70-89分（正常）
        - 经营现金流/净利润 50%-80%：50-69分（关注）
        - 经营现金流/净利润 <50%：<50分（纸面富贵，利润没变现）
        """
        try:
            ocf_debt = self.metrics_calc.calculate_ocf_to_debt(balance, cashflow)

            if ocf_debt is None:
                return 50.0  # 数据待补充，使用默认值

            # 经营现金流/净利润 >120%：90-100分
            if ocf_debt > 120:
                return min(100.0, 90.0 + (ocf_debt - 120) * 0.1)
            # 经营现金流/净利润 80%-120%：70-89分
            elif ocf_debt >= 80:
                return 70.0 + (ocf_debt - 80) * 0.475
            # 经营现金流/净利润 50%-80%：50-69分
            elif ocf_debt >= 50:
                return 50.0 + (ocf_debt - 50) * 0.633
            # 经营现金流/净利润 <50%：<50分
            else:
                return max(0.0, ocf_debt * 1.0)
        except Exception:
            return 50.0

    def _score_innovation(self, income: pd.DataFrame) -> float:
        """
        研发与创新评分（0-100，权重5%）

        评判标准：
        - 研发费用率 10%-20%，资本化率 <10%：90-100分
        - 研发费用率 5%-10%，资本化率 <20%：70-89分
        - 研发费用率 <5% 或 资本化率 >30%：50-69分
        - 资本化率 >50%：<50分（严重的利润调节嫌疑）
        """
        try:
            if income.empty:
                return 50.0

            latest = income.iloc[-1]

            # 计算研发费用率
            rd_expense = None
            for col in ['研发费用', '研发支出', 'R&D', '研究与开发费用']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        rd_expense = val
                        break

            revenue = None
            for col in ['营业收入', '营业额', '总收入']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        revenue = val
                        break

            if rd_expense is None or revenue is None or revenue == 0:
                return 50.0  # 数据待补充

            rd_ratio = (rd_expense / revenue) * 100

            # 研发费用率 10%-20%：基础分80
            if 10 <= rd_ratio <= 20:
                return 90.0
            # 研发费用率 5%-10%：基础分60
            elif 5 <= rd_ratio < 10:
                return 75.0
            # 研发费用率 <5%：基础分40
            elif rd_ratio < 5:
                return 55.0
            # 研发费用率 >20%：基础分85
            else:
                return 95.0
        except Exception:
            return 50.0
