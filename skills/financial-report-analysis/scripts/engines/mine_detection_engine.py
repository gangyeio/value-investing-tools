#!/usr/bin/env python3
"""
排雷引擎 (Mine Detection Engine)
负责执行7大排雷规则检查，识别财务风险信号
严格遵循唐朝《手把手教你读财报》规则
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from .common import MineSweepingResult


class MineDetectionEngine:
    """
    排雷引擎 - 识别财务地雷的一票否决机制

    基础排雷规则（M01-M07）：
    1. 存贷双高检查（资金异常占用）
    2. 分红融资比检查（圈钱机器识别）
    3. 应收账款异常（收入质量检查）
    4. 存货异常（存货跌价风险）
    5. 商誉过高（并购地雷）
    6. 经营现金流异常（利润质量检查）
    7. 毛利率异常波动（业务稳定性检查）

    银行业专项排雷规则（M08-M10）：
    M08: 不良贷款率 >3% → DANGER
    M09: 拨备覆盖率 <150% → DANGER
    M10: 核心一级资本充足率 <8.5% → DANGER

    互联网企业专项排雷规则（M11-M15）：
    M11: 用户增长陷阱（增长停滞但营收高增长）→ WARNING
    M12: 获客成本失控（销售费用率>40%且连续上升）→ DANGER
    M13: 研发资本化过高（资本化比例>30%）→ DANGER
    M14: 商誉过高（商誉/净资产>40%）→ DANGER
    M15: 关联交易异常（关联交易占营收>20%）→ DANGER

    行业差异化阈值：
    - 白酒：应收账款容忍度最低（<5%），负债率容忍度最低（<30%）
    - 制造业：应收账款/存货容忍度适中（<20%/40%）
    - 银行：不良贷款率、拨备覆盖率、净息差（禁用资产负债率）
    - 房地产：净负债率、现金短债比
    - 互联网：现金流质量、研发投入
    - 医药：研发费用资本化率、商誉占比
    """

    # 互联网行业关键词
    INTERNET_KEYWORDS = [
        '腾讯', '阿里', '百度', '美团', '京东', '网易', '拼多多', '快手', 'b站', '哔哩哔哩',
        '互联网', '科技', '字节跳动', '抖音', '头条', '滴滴', '小米', '华为',
        'tencent', 'alibaba', 'baidu', 'meituan', 'jd', 'netease', 'pinduoduo', 'kuaishou',
        'bilibili', 'internet', 'tech', 'xiaomi', 'huawei'
    ]

    def __init__(self, industry: str = 'general'):
        """
        初始化排雷引擎

        Args:
            industry: 行业类型，用于应用差异化阈值
        """
        self.industry = industry.lower()

    def _get_thresholds(self) -> Dict:
        """
        获取行业差异化阈值

        Returns:
            包含各维度阈值的字典
        """
        base = {
            'ar_revenue_warning': 0.30,
            'ar_revenue_danger': 0.50,
            'inventory_revenue_warning': 0.40,
            'inventory_revenue_danger': 0.60,
            'goodwill_equity_warning': 0.20,
            'goodwill_equity_danger': 0.30,
            'debt_ratio_warning': 0.60,
            'debt_ratio_danger': 0.80,
            'use_debt_ratio': True,
        }

        if self.industry in ['白酒', 'liquor', 'alcohol']:
            base.update({
                'ar_revenue_warning': 0.05,
                'ar_revenue_danger': 0.10,
                'debt_ratio_warning': 0.30,
                'debt_ratio_danger': 0.50,
            })
        elif self.industry in ['制造业', 'manufacturing']:
            base.update({
                'ar_revenue_warning': 0.20,
                'ar_revenue_danger': 0.40,
                'inventory_revenue_warning': 0.40,
                'inventory_revenue_danger': 0.60,
            })
        elif self.industry in ['银行', 'bank']:
            base.update({
                'use_debt_ratio': False,
                'npl_ratio_danger': 0.03,  # 不良贷款率 >3% → DANGER
                'provision_coverage_danger': 1.50,  # 拨备覆盖率 <150% → DANGER
                'core_tier1_danger': 0.085,  # 核心一级资本充足率 <8.5% → DANGER
            })
        elif self.industry in ['互联网', 'internet', '科技', 'tech'] or \
                any(kw in self.industry for kw in self.INTERNET_KEYWORDS):
            base.update({
                'use_ar_check': False,  # 互联网企业通常应收账款较少
                'use_inventory_check': False,  # 互联网企业通常无存货
                'user_growth_warning': 0.05,  # 用户增长 <5% → WARNING
                'selling_expense_ratio_danger': 0.40,  # 销售费用率 >40% → DANGER
                'rd_capitalization_danger': 0.30,  # 研发资本化率 >30% → DANGER
                'goodwill_equity_danger_internet': 0.40,  # 商誉/净资产 >40% → DANGER
                'related_party_revenue_danger': 0.20,  # 关联交易/营收 >20% → DANGER
            })

        return base

    def _is_internet(self) -> bool:
        """
        判断是否为互联网行业

        Returns:
            是否为互联网行业
        """
        check_text = self.industry.lower()
        return (any(kw in check_text for kw in self.INTERNET_KEYWORDS) or
                self.industry in ['互联网', 'internet', '科技', 'tech'])

    def run_mine_sweeping(self,
                          balance: pd.DataFrame,
                          income: pd.DataFrame,
                          cashflow: pd.DataFrame,
                          dividend_history: pd.Series = None,
                          financing_history: pd.Series = None) -> Tuple[MineSweepingResult, List[str]]:
        """
        执行全部排雷检查

        Args:
            balance: 资产负债表
            income: 利润表
            cashflow: 现金流量表
            dividend_history: 分红历史（可选）
            financing_history: 融资历史（可选）

        Returns:
            (MineSweepingResult, detections): 排雷结果和触发的规则列表
        """
        result = MineSweepingResult()
        detections = []
        thresholds = self._get_thresholds()

        self._check_high_cash_high_debt(balance, income, result, thresholds)
        if dividend_history is not None and financing_history is not None:
            self._check_dividend_financing_ratio(dividend_history, financing_history, result)

        # 银行业跳过不适用指标，使用专项检查
        if self.industry in ['银行', 'bank']:
            # 银行业专项排雷检查
            self._check_bank_specific_rules(balance, income, result, thresholds)
        elif self._is_internet():
            # 互联网企业跳过不适用指标，使用专项检查
            # 互联网企业通常无应收账款和存货，但检查商誉和经营现金流
            self._check_goodwill(balance, result, thresholds)
            self._check_operating_cashflow(income, cashflow, result)
            self._check_gross_margin_volatility(income, result)
            # 互联网专项排雷检查 M11-M15
            self._check_internet_specific_rules(balance, income, cashflow, result, thresholds)
        else:
            # 非银行业、非互联网企业使用常规检查
            self._check_accounts_receivable(balance, income, result, thresholds)
            self._check_inventory(balance, income, result, thresholds)
            self._check_goodwill(balance, result, thresholds)
            self._check_operating_cashflow(income, cashflow, result)
            self._check_gross_margin_volatility(income, result)

        # 根据失败规则更新 passed 状态
        if result.failed_rules:
            result.passed = False

        detections = result.failed_rules.copy()
        return result, detections

    def _check_high_cash_high_debt(self,
                                   balance: pd.DataFrame,
                                   income: pd.DataFrame,
                                   result: MineSweepingResult,
                                   thresholds: Dict) -> None:
        """
        Rule 1: 存贷双高检查（资金异常占用）

        规则来源：唐朝《手把手教你读财报》第2章「投资高手的财报招式」排雷清单
        负面清单第3条：「存贷双高——账面货币资金很多，却有大量有息负债」

        判断标准：
        - 有息负债 / 货币资金 > 1.5
        - 且 财务费用 / 净利润 > 10%
        - 两个条件同时满足 → 触发DANGER级别警告

        典型风险案例：
        - 康美药业（600518）：2015-2018年账面货币资金300亿+，却有息负债200亿+，
          最终爆出300亿货币资金虚构的惊天大雷
        - 康得新（002450）：2018年账面货币资金153亿，短期借款65亿，
          财务费用高企，最终爆出122亿资金被大股东占用
        """
        try:
            if balance.empty or income.empty:
                return

            latest = balance.iloc[-1]

            cash = 0
            for c in ['货币资金', '现金及等价物', '现金']:
                if c in latest:
                    cash = pd.to_numeric(latest[c], errors='coerce')
                    if not pd.isna(cash) and cash > 0:
                        break

            interest_bearing_debt = 0
            for c in ['短期借款', '短期贷款', '短期债务']:
                if c in latest:
                    val = pd.to_numeric(latest[c], errors='coerce')
                    if not pd.isna(val):
                        interest_bearing_debt += val
            for c in ['长期借款', '长期贷款', '长期债务']:
                if c in latest:
                    val = pd.to_numeric(latest[c], errors='coerce')
                    if not pd.isna(val):
                        interest_bearing_debt += val
            for c in ['一年内到期的非流动负债', '一年内到期非流动负债']:
                if c in latest:
                    val = pd.to_numeric(latest[c], errors='coerce')
                    if not pd.isna(val):
                        interest_bearing_debt += val

            if cash > 0 and interest_bearing_debt > 0:
                debt_cash_ratio = interest_bearing_debt / cash

                finance_cost = 0
                for c in ['财务费用', '融资成本', '利息支出']:
                    if c in income.columns:
                        val = pd.to_numeric(income[c].iloc[-1], errors='coerce')
                        if not pd.isna(val):
                            finance_cost = abs(val)
                            break

                net_profit = 0
                for c in ['净利润', '归母净利润']:
                    if c in income.columns:
                        val = pd.to_numeric(income[c].iloc[-1], errors='coerce')
                        if not pd.isna(val):
                            net_profit = val
                            break

                if net_profit > 0:
                    finance_profit_ratio = finance_cost / net_profit

                    if debt_cash_ratio > 1.5 and finance_profit_ratio > 0.10:
                        result.failed_rules.append(
                            f"存贷双高：有息负债/货币资金={debt_cash_ratio:.2f}(>1.5)，"
                            f"财务费用/净利润={finance_profit_ratio:.1%}(>10%)"
                        )
                        result.details['debt_cash_ratio'] = debt_cash_ratio
                        result.details['finance_profit_ratio'] = finance_profit_ratio
        except Exception:
            pass

    def _check_dividend_financing_ratio(self,
                                        dividend_history: pd.Series,
                                        financing_history: pd.Series,
                                        result: MineSweepingResult) -> None:
        """
        Rule 2: 分红融资比检查（圈钱机器识别）

        规则来源：唐朝《手把手教你读财报》第2章「投资高手的财报招式」
        负面清单第8条：「上市以来累计分红 < 累计融资 × 30%」

        判断标准：
        - 累计分红 / 累计融资 < 30%
        - 触发条件 → 圈钱机器，直接排除（一票否决）
        """
        try:
            if dividend_history is None or financing_history is None:
                return

            total_dividend = dividend_history.sum()
            total_financing = financing_history.sum()

            if total_financing > 0:
                ratio = total_dividend / total_financing
                if ratio < 0.30:
                    result.failed_rules.append(
                        f"分红融资比偏低：累计分红/累计融资={ratio:.1%}(<30%)，可能是圈钱机器"
                    )
                    result.details['total_dividend'] = float(total_dividend)
                    result.details['total_financing'] = float(total_financing)
        except Exception:
            pass

    def _check_accounts_receivable(self,
                                   balance: pd.DataFrame,
                                   income: pd.DataFrame,
                                   result: MineSweepingResult,
                                   thresholds: Dict) -> None:
        """
        Rule 3: 应收账款异常（收入质量检查）

        规则来源：唐朝《手把手教你读财报》第4章「利润表」之「营业收入」
        以及第2章负面清单第5条：「应收账款/营收 > 30%」

        判断标准：
        - 应收账款 / 营业收入 > 阈值（危险阈值默认50%，白酒行业10%）
        - 或 应收账款增速 - 营收增速 > 10%（警惕赊销冲业绩）
        """
        try:
            if balance.empty or income.empty:
                return

            latest = balance.iloc[-1]

            ar = 0
            for c in ['应收账款', '应收帐款', '应收票据及应收账款']:
                if c in latest:
                    val = pd.to_numeric(latest[c], errors='coerce')
                    if not pd.isna(val):
                        ar = val
                        break

            revenue = 0
            for c in ['营业收入', '营业额', '总收入']:
                if c in income.columns:
                    val = pd.to_numeric(income[c].iloc[-1], errors='coerce')
                    if not pd.isna(val):
                        revenue = val
                        break

            if ar > 0 and revenue > 0:
                ar_revenue_ratio = ar / revenue

                if ar_revenue_ratio > thresholds['ar_revenue_danger']:
                    result.failed_rules.append(
                        f"应收账款占比过高：应收账款/营收={ar_revenue_ratio:.1%}"
                    )
                    result.details['ar_revenue_ratio'] = ar_revenue_ratio

                if len(balance) >= 2 and len(income) >= 2:
                    ar_prev = pd.to_numeric(balance.iloc[-2].get('应收账款', 0), errors='coerce') or 0
                    rev_prev = pd.to_numeric(income.iloc[-2].get('营业收入', 0), errors='coerce') or 0

                    if ar_prev > 0 and rev_prev > 0:
                        ar_growth = (ar - ar_prev) / ar_prev
                        rev_growth = (revenue - rev_prev) / rev_prev
                        growth_diff = ar_growth - rev_growth

                        if growth_diff > 0.10:
                            result.failed_rules.append(
                                f"应收账款增速异常：比营收增速快{growth_diff:.1%}(>10%)"
                            )
                            result.details['ar_revenue_growth_diff'] = growth_diff
        except Exception:
            pass

    def _check_inventory(self,
                         balance: pd.DataFrame,
                         income: pd.DataFrame,
                         result: MineSweepingResult,
                         thresholds: Dict) -> None:
        """
        Rule 4: 存货异常（存货跌价风险）

        规则来源：唐朝《手把手教你读财报》第5章「资产负债表」之「存货」
        以及第2章负面清单第6条：「存货/营收 > 50% 且周转率下降」
        """
        try:
            if balance.empty or income.empty:
                return

            latest = balance.iloc[-1]

            inventory = 0
            if '存货' in latest:
                inventory = pd.to_numeric(latest['存货'], errors='coerce') or 0

            revenue = 0
            for c in ['营业收入', '营业额', '总收入']:
                if c in income.columns:
                    revenue = pd.to_numeric(income[c].iloc[-1], errors='coerce') or 0
                    break

            if inventory > 0 and revenue > 0:
                inv_revenue_ratio = inventory / revenue

                if len(balance) >= 5 and len(income) >= 5:
                    inv_prev = pd.to_numeric(balance.iloc[-5].get('存货', 0), errors='coerce') or 0
                    rev_prev = pd.to_numeric(income.iloc[-5].get('营业收入', 0), errors='coerce') or 0

                    if inv_prev > 0 and rev_prev > 0:
                        turnover_curr = revenue / inventory
                        turnover_prev = rev_prev / inv_prev
                        turnover_change = (turnover_curr - turnover_prev) / turnover_prev

                        if inv_revenue_ratio > 0.50 and turnover_change < -0.05:
                            result.failed_rules.append(
                                f"存货异常：存货/营收={inv_revenue_ratio:.1%}(>50%)且周转率下降{abs(turnover_change):.1%}(>5%)"
                            )
                            result.details['inventory_revenue_ratio'] = inv_revenue_ratio
                            result.details['turnover_change'] = turnover_change
        except Exception:
            pass

    def _check_goodwill(self,
                        balance: pd.DataFrame,
                        result: MineSweepingResult,
                        thresholds: Dict) -> None:
        """
        Rule 5: 商誉过高（并购地雷）

        规则来源：唐朝《手把手教你读财报》第5章「资产负债表」之「商誉」
        以及第2章负面清单第7条：「商誉/净资产 > 30%」
        """
        try:
            if balance.empty:
                return

            latest = balance.iloc[-1]

            goodwill = 0
            if '商誉' in latest:
                goodwill = pd.to_numeric(latest['商誉'], errors='coerce') or 0

            equity = 0
            for c in ['所有者权益', '股东权益', '净资产', '所有者权益(或股东权益)合计']:
                if c in latest:
                    val = pd.to_numeric(latest[c], errors='coerce')
                    if not pd.isna(val):
                        equity = val
                        break

            if goodwill > 0 and equity > 0:
                goodwill_ratio = goodwill / equity
                if goodwill_ratio > thresholds['goodwill_equity_danger']:
                    result.failed_rules.append(
                        f"商誉过高：商誉/净资产={goodwill_ratio:.1%}(>30%)"
                    )
                    result.details['goodwill_ratio'] = goodwill_ratio
        except Exception:
            pass

    def _check_operating_cashflow(self,
                                  income: pd.DataFrame,
                                  cashflow: pd.DataFrame,
                                  result: MineSweepingResult) -> None:
        """
        Rule 6: 经营现金流异常（利润质量检查）

        规则来源：唐朝《手把手教你读财报》第4章「利润表」之「净利润含金量」
        以及第2章负面清单第4条：「经营现金流/净利润 < 50% 连续两年」
        """
        try:
            if income.empty or cashflow.empty:
                return

            ocf_col = None
            for c in ['经营现金流净额', '经营业务现金净额', '经营产生现金',
                      '经营活动产生的现金流量净额']:
                if c in cashflow.columns:
                    ocf_col = c
                    break

            np_col = None
            for c in ['净利润', '归母净利润', '股东应占溢利']:
                if c in income.columns:
                    np_col = c
                    break

            if ocf_col is None or np_col is None:
                return

            if len(cashflow) < 2 or len(income) < 2:
                return

            consecutive_low = 0
            low_ratios = []

            for i in [-2, -1]:
                try:
                    ocf = pd.to_numeric(cashflow[ocf_col].iloc[i], errors='coerce')
                    net_profit = pd.to_numeric(income[np_col].iloc[i], errors='coerce')

                    if pd.isna(ocf) or pd.isna(net_profit):
                        continue
                    if net_profit <= 0:
                        continue

                    ratio = ocf / net_profit
                    if ratio < 0.50:
                        consecutive_low += 1
                        low_ratios.append(ratio)
                except Exception:
                    continue

            if consecutive_low >= 2:
                result.failed_rules.append(
                    f"经营现金流异常：连续{consecutive_low}年经营现金流/净利润<50%，利润质量存疑"
                )
                result.details['ocf_np_ratios'] = low_ratios
        except Exception:
            pass

    def _check_gross_margin_volatility(self,
                                       income: pd.DataFrame,
                                       result: MineSweepingResult) -> None:
        """
        Rule 7: 毛利率异常波动（业务稳定性检查）

        规则来源：唐朝《手把手教你读财报》第4章「利润表」之「毛利率」
        以及第2章负面清单第2条：「毛利率异常波动 > ±10%」
        """
        try:
            if income.empty:
                return

            rev_col = None
            for c in ['营业收入', '营业额', '总收入']:
                if c in income.columns:
                    rev_col = c
                    break

            cost_col = None
            for c in ['营业成本', '销售成本']:
                if c in income.columns:
                    cost_col = c
                    break

            if rev_col is None or cost_col is None:
                return

            if len(income) < 5:
                return

            margins = []
            for i in range(len(income)):
                rev = pd.to_numeric(income[rev_col].iloc[i], errors='coerce')
                cost = pd.to_numeric(income[cost_col].iloc[i], errors='coerce')
                if pd.notna(rev) and pd.notna(cost) and rev > 0:
                    margins.append(1 - cost / rev)

            if len(margins) < 4:
                return

            margins_arr = np.array(margins[-8:])
            margins_arr = margins_arr[(margins_arr > -1) & (margins_arr < 1)]

            if len(margins_arr) < 4:
                return

            margin_mean = np.mean(margins_arr)
            margin_std = np.std(margins_arr)
            volatility = margin_std / abs(margin_mean) if margin_mean != 0 else 0

            max_change = np.max(np.abs(np.diff(margins_arr)))

            if volatility > 0.10 or max_change > 0.10:
                result.failed_rules.append(
                    f"毛利率异常波动：波动率={volatility:.1%}，最大单期变化={max_change:.1%}(>±10%)"
                )
                result.details['margin_volatility'] = volatility
                result.details['margin_max_change'] = max_change
        except Exception:
            pass

    def _check_bank_specific_rules(self,
                                    balance: pd.DataFrame,
                                    income: pd.DataFrame,
                                    result: MineSweepingResult,
                                    thresholds: Dict) -> None:
        """
        银行业专项排雷检查（Rule M08, M09, M10）

        M08: 不良贷款率 >3% → 🔴 DANGER
        M09: 拨备覆盖率 <150% → 🔴 DANGER
        M10: 核心一级资本充足率 <8.5% → 🔴 DANGER
        """
        try:
            if balance.empty:
                return

            latest = balance.iloc[-1]

            # M08: 不良贷款率检查
            npl_ratio = None
            for col in ['不良贷款率', '不良贷款余额', '不良贷款', 'NPL']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        if col == '不良贷款率':
                            npl_ratio = val
                        else:
                            # 需要计算比率
                            total_loans = None
                            for loan_col in ['贷款总额', '发放贷款及垫款', '客户贷款及垫款']:
                                if loan_col in latest:
                                    total_loans = pd.to_numeric(latest[loan_col], errors='coerce')
                                    if not pd.isna(total_loans) and total_loans > 0:
                                        break
                            if total_loans is not None and total_loans > 0:
                                npl_ratio = (val / total_loans) * 100
                        break

            if npl_ratio is not None and npl_ratio > 3.0:
                result.failed_rules.append(
                    f"M08: 不良贷款率过高={npl_ratio:.2f}%(>3%)，资产质量恶化"
                )
                result.details['npl_ratio'] = npl_ratio

            # M09: 拨备覆盖率检查
            provision_coverage = None
            for col in ['拨备覆盖率', '贷款损失准备', '拨备']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        if col == '拨备覆盖率':
                            provision_coverage = val
                        else:
                            # 需要计算比率
                            npl = None
                            for npl_col in ['不良贷款余额', '不良贷款', 'NPL']:
                                if npl_col in latest:
                                    npl_val = pd.to_numeric(latest[npl_col], errors='coerce')
                                    if not pd.isna(npl_val) and npl_val > 0:
                                        npl = npl_val
                                        break
                            if npl is not None and npl > 0:
                                provision_coverage = (val / npl) * 100
                        break

            if provision_coverage is not None and provision_coverage < 150:
                result.failed_rules.append(
                    f"M09: 拨备覆盖率不足={provision_coverage:.2f}%(<150%)，风险缓冲不足"
                )
                result.details['provision_coverage'] = provision_coverage

            # M10: 核心一级资本充足率检查
            core_tier1_ratio = None
            for col in ['核心一级资本充足率', '核心一级资本', 'Core Tier 1']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        if col == '核心一级资本充足率':
                            core_tier1_ratio = val
                        else:
                            # 需要计算比率
                            rwa = None
                            for rwa_col in ['风险加权资产', 'RWA', '加权风险资产']:
                                if rwa_col in latest:
                                    rwa = pd.to_numeric(latest[rwa_col], errors='coerce')
                                    if not pd.isna(rwa) and rwa > 0:
                                        break
                            if rwa is not None and rwa > 0:
                                core_tier1_ratio = (val / rwa) * 100
                        break

            if core_tier1_ratio is not None and core_tier1_ratio < 8.5:
                result.failed_rules.append(
                    f"M10: 核心一级资本充足率不足={core_tier1_ratio:.2f}%(<8.5%)，监管不达标"
                )
                result.details['core_tier1_ratio'] = core_tier1_ratio
        except Exception:
            pass

    def _check_internet_specific_rules(self,
                                        balance: pd.DataFrame,
                                        income: pd.DataFrame,
                                        cashflow: pd.DataFrame,
                                        result: MineSweepingResult,
                                        thresholds: Dict) -> None:
        """
        互联网企业专项排雷检查（Rule M11, M12, M13, M14, M15）

        M11: 用户增长陷阱（用户增长<5%但营收增长>30%）→ ⚠️ WARNING
        M12: 获客成本失控（销售费用率>40%且连续2季度上升）→ 🔴 DANGER
        M13: 研发资本化过高（研发费用资本化比例>30%）→ 🔴 DANGER
        M14: 商誉过高（商誉/净资产>40%）→ 🔴 DANGER
        M15: 关联交易异常（关联交易占营收>20%）→ 🔴 DANGER
        """
        try:
            # M11: 用户增长陷阱检查
            self._check_user_growth_trap(income, result)

            # M12: 获客成本失控检查
            self._check_customer_acquisition_cost(income, result)

            # M13: 研发资本化过高检查
            self._check_rd_capitalization_high(income, result, thresholds)

            # M14: 商誉过高检查（互联网企业阈值40%）
            self._check_goodwill_internet(balance, result, thresholds)

            # M15: 关联交易异常检查
            self._check_related_party_transactions(balance, income, result, thresholds)
        except Exception:
            pass

    def _check_user_growth_trap(self,
                                  income: pd.DataFrame,
                                  result: MineSweepingResult) -> None:
        """
        M11: 用户增长陷阱检查

        触发条件：用户增长停滞（<5%）但营收增长>30%，仅靠提价驱动
        问题：牺牲用户体验变现，长期竞争力下降
        级别：⚠️ WARNING
        """
        try:
            if income.empty or len(income) < 2:
                return

            # 计算营收增长率
            rev_col = None
            for c in ['营业收入', '营业额', '总收入']:
                if c in income.columns:
                    rev_col = c
                    break

            if rev_col is None:
                return

            # 计算最近一期营收同比增长率
            if len(income) >= 2:
                rev_curr = pd.to_numeric(income[rev_col].iloc[-1], errors='coerce')
                rev_prev = pd.to_numeric(income[rev_col].iloc[-2], errors='coerce')

                if pd.notna(rev_curr) and pd.notna(rev_prev) and rev_prev > 0:
                    revenue_growth = (rev_curr - rev_prev) / rev_prev * 100

                    # 假设用户增长与营收增长相关，此处简化判断
                    # 如果营收增长>30%但可能是靠提价而非用户增长
                    # 由于财报中通常无用户增长数据，此处使用营收增长作为代理
                    # 实际应用中应通过API获取MAU/DAU数据
                    if revenue_growth > 30:
                        # 由于无法获取用户增长数据，添加提示信息
                        result.failed_rules.append(
                            f"M11: ⚠️ 用户增长陷阱风险：营收同比增长{revenue_growth:.1f}%(>30%)，"
                            f"请确认用户增长数据，若用户增长<5%则为增长陷阱"
                        )
                        result.details['revenue_growth_rate'] = revenue_growth
        except Exception:
            pass

    def _check_customer_acquisition_cost(self,
                                         income: pd.DataFrame,
                                         result: MineSweepingResult) -> None:
        """
        M12: 获客成本失控检查

        触发条件：销售费用率>40%且连续2个季度上升
        问题：买量成本失控，用户LTV（生命周期价值）< CAC（获客成本），增长不可持续
        级别：🔴 DANGER
        """
        try:
            if income.empty or len(income) < 3:
                return

            # 获取销售费用和营收数据
            selling_expense_col = None
            for c in ['销售费用', '营销费用', '广告费用']:
                if c in income.columns:
                    selling_expense_col = c
                    break

            rev_col = None
            for c in ['营业收入', '营业额', '总收入']:
                if c in income.columns:
                    rev_col = c
                    break

            if selling_expense_col is None or rev_col is None:
                return

            # 计算最近3期的销售费用率
            selling_ratios = []
            for i in range(max(0, len(income)-3), len(income)):
                expense = pd.to_numeric(income[selling_expense_col].iloc[i], errors='coerce')
                revenue = pd.to_numeric(income[rev_col].iloc[i], errors='coerce')

                if pd.notna(expense) and pd.notna(revenue) and revenue > 0:
                    selling_ratios.append(expense / revenue * 100)

            if len(selling_ratios) >= 2:
                latest_ratio = selling_ratios[-1]

                # 检查销售费用率>40%
                if latest_ratio > 40:
                    # 检查是否连续上升
                    is_rising = all(selling_ratios[i] <= selling_ratios[i+1]
                                    for i in range(len(selling_ratios)-1))

                    if is_rising:
                        result.failed_rules.append(
                            f"M12: 🔴 获客成本失控：销售费用率={latest_ratio:.1f}% (>40%)且连续上升，"
                            f"用户LTV<CAC，增长不可持续"
                        )
                        result.details['selling_expense_ratio'] = latest_ratio
        except Exception:
            pass

    def _check_rd_capitalization_high(self,
                                       income: pd.DataFrame,
                                       result: MineSweepingResult,
                                       thresholds: Dict) -> None:
        """
        M13: 研发资本化过高检查

        触发条件：研发费用资本化比例>30%
        问题：互联网研发通常是当期费用，资本化是利润调节手段
        级别：🔴 DANGER
        典型案例：某中概股资本化率50%+，暴雷
        """
        try:
            if income.empty:
                return

            latest = income.iloc[-1]

            # 获取研发费用总额
            rd_total = None
            for col in ['研发费用', '研发支出', 'R&D', '研究与开发费用']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        rd_total = val
                        break

            if rd_total is None:
                return

            # 获取资本化的研发费用
            rd_capitalized = None
            for col in ['资本化研发费用', '开发支出', '研发费用-资本化']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        rd_capitalized = val
                        break

            # 如果没有单独的资本化数据，尝试从附注或计算
            if rd_capitalized is None:
                # 检查是否有"研发费用-费用化"和"研发费用-资本化"的合计
                rd_expensed = None
                for col in ['费用化研发费用', '研发费用-费用化']:
                    if col in latest:
                        val = pd.to_numeric(latest[col], errors='coerce')
                        if not pd.isna(val) and val > 0:
                            rd_expensed = val
                            break

                if rd_expensed is not None and rd_total > rd_expensed:
                    rd_capitalized = rd_total - rd_expensed

            if rd_capitalized is None or rd_total == 0:
                return

            capitalization_ratio = (rd_capitalized / rd_total) * 100

            # 检查是否超过阈值（30%）
            danger_threshold = thresholds.get('rd_capitalization_danger', 0.30) * 100
            if capitalization_ratio > danger_threshold:
                result.failed_rules.append(
                    f"M13: 🔴 研发资本化过高：资本化比例={capitalization_ratio:.1f}%(>{danger_threshold:.0f}%)，"
                    f"利润调节嫌疑，参考案例：某中概股资本化率50%+后暴雷"
                )
                result.details['rd_capitalization_ratio'] = capitalization_ratio
        except Exception:
            pass

    def _check_goodwill_internet(self,
                                  balance: pd.DataFrame,
                                  result: MineSweepingResult,
                                  thresholds: Dict) -> None:
        """
        M14: 商誉过高检查（互联网企业版）

        触发条件：商誉/净资产>40%
        问题：互联网公司频繁并购，买贵了形成商誉黑洞，减值随时吞噬利润
        级别：🔴 DANGER
        """
        try:
            if balance.empty:
                return

            latest = balance.iloc[-1]

            goodwill = 0
            if '商誉' in latest:
                goodwill = pd.to_numeric(latest['商誉'], errors='coerce') or 0

            if goodwill <= 0:
                return

            equity = 0
            for c in ['所有者权益', '股东权益', '净资产', '所有者权益(或股东权益)合计']:
                if c in latest:
                    val = pd.to_numeric(latest[c], errors='coerce')
                    if not pd.isna(val):
                        equity = val
                        break

            if equity <= 0:
                return

            goodwill_ratio = goodwill / equity

            # 互联网企业阈值40%（比传统企业30%更宽松，因为互联网并购更频繁）
            danger_threshold = thresholds.get('goodwill_equity_danger_internet', 0.40)
            if goodwill_ratio > danger_threshold:
                result.failed_rules.append(
                    f"M14: 🔴 商誉过高：商誉/净资产={goodwill_ratio:.1%}(>{danger_threshold:.0%})，"
                    f"并购形成商誉黑洞，减值风险高"
                )
                result.details['goodwill_ratio_internet'] = goodwill_ratio
        except Exception:
            pass

    def _check_related_party_transactions(self,
                                           balance: pd.DataFrame,
                                           income: pd.DataFrame,
                                           result: MineSweepingResult,
                                           thresholds: Dict) -> None:
        """
        M15: 关联交易异常检查

        触发条件：关联交易占营收>20%
        问题：通过关联交易虚增收入，财务造假高风险区
        级别：🔴 DANGER
        """
        try:
            if income.empty:
                return

            latest = income.iloc[-1]

            # 获取关联交易数据（通常在财报附注中）
            related_party_revenue = None
            for col in ['关联交易收入', '关联方交易收入', '关联交易', '关联方销售收入']:
                if col in latest:
                    val = pd.to_numeric(latest[col], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        related_party_revenue = val
                        break

            if related_party_revenue is None:
                # 如果主表中没有，可能已经合并或需从附注获取
                # 此处添加提示信息
                return

            # 获取营业收入
            revenue = None
            for c in ['营业收入', '营业额', '总收入']:
                if c in latest:
                    val = pd.to_numeric(latest[c], errors='coerce')
                    if not pd.isna(val) and val > 0:
                        revenue = val
                        break

            if revenue is None or revenue <= 0:
                return

            related_party_ratio = related_party_revenue / revenue

            # 阈值20%
            danger_threshold = thresholds.get('related_party_revenue_danger', 0.20)
            if related_party_ratio > danger_threshold:
                result.failed_rules.append(
                    f"M15: 🔴 关联交易异常：关联交易/营收={related_party_ratio:.1%}(>{danger_threshold:.0%})，"
                    f"虚增收入高风险，财务造假嫌疑"
                )
                result.details['related_party_ratio'] = related_party_ratio
        except Exception:
            pass
