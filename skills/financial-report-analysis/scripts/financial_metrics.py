#!/usr/bin/env python3
"""
财务指标计算器
实现7个核心财务指标，带异常处理和类型标注
"""

import pandas as pd
import numpy as np
from typing import Dict, Optional, Tuple
import warnings
warnings.filterwarnings('ignore')


class FinancialMetrics:
    """
    核心财务指标计算器

    支持7个核心指标:
    1. ROE(净资产收益率)
    2. 毛利率
    3. 净利率
    4. 资产负债率
    5. 经营现金流/总负债
    6. 营收CAGR(近3年)
    7. PE历史分位（数据源缺失时返回None）
    """

    def __init__(self):
        pass

    def calculate_roe(self,
                      balance: pd.DataFrame,
                      income: pd.DataFrame,
                      periods: int = 4) -> Optional[float]:
        """
        计算ROE(净资产收益率)
        ROE = 净利润 / 平均所有者权益

        Args:
            balance: 资产负债表
            income: 利润表
            periods: 取最近N期计算平均

        Returns:
            平均ROE（百分比），失败返回None
        """
        try:
            np_col = None
            for c in ['净利润', '归母净利润', '股东应占溢利', '持续经营业务税后利润']:
                if c in income.columns:
                    np_col = c
                    break
            if np_col is None:
                return None

            equity_col = None
            # Try columns in order of priority (more specific first)
            for c in ['所有者权益(或股东权益)合计', '所有者权益合计', '归属于母公司股东权益合计', '所有者权益', '股东权益', '总权益', '净资产']:
                if c in balance.columns:
                    # Check if column has at least some non-NaN values
                    if balance[c].notna().any():
                        equity_col = c
                        break
            if equity_col is None:
                return None

            common_dates = set(balance['报告日']) & set(income['报告日']) if '报告日' in balance.columns and '报告日' in income.columns else set()
            if len(common_dates) < 2:
                return None

            annual_dates = sorted([d for d in common_dates if d.endswith('12-31')])[-periods:]
            if len(annual_dates) < 2:
                annual_dates = sorted(common_dates)[-periods:]

            if len(annual_dates) < 2:
                return None

            roe_list = []
            for i in range(1, len(annual_dates)):
                date_curr = annual_dates[i]
                date_prev = annual_dates[i-1]

                np_row = income[income['报告日'] == date_curr]
                if np_row.empty:
                    continue
                net_profit = pd.to_numeric(np_row[np_col].iloc[0], errors='coerce')

                eq_curr_row = balance[balance['报告日'] == date_curr]
                eq_prev_row = balance[balance['报告日'] == date_prev]
                if eq_curr_row.empty or eq_prev_row.empty:
                    continue

                eq_curr = pd.to_numeric(eq_curr_row[equity_col].iloc[0], errors='coerce')
                eq_prev = pd.to_numeric(eq_prev_row[equity_col].iloc[0], errors='coerce')

                if pd.isna(net_profit) or pd.isna(eq_curr) or pd.isna(eq_prev):
                    continue
                if eq_curr <= 0 or eq_prev <= 0:
                    continue

                avg_equity = (eq_curr + eq_prev) / 2
                roe = net_profit / avg_equity
                if abs(roe) < 5:
                    roe_list.append(roe)

            if not roe_list:
                return None

            return round(np.mean(roe_list) * 100, 2)
        except Exception:
            return None

    def calculate_gross_margin(self,
                               income: pd.DataFrame,
                               periods: int = 4) -> Optional[float]:
        """
        计算毛利率
        毛利率 = (营业收入 - 营业成本) / 营业收入

        Returns:
            平均毛利率（百分比），失败返回None
        """
        try:
            rev_col = None
            for c in ['营业收入', '营业额', '总收入', '营业总收入']:
                if c in income.columns:
                    rev_col = c
                    break

            cost_col = None
            for c in ['营业成本', '销售成本']:
                if c in income.columns:
                    cost_col = c
                    break

            if rev_col is None or cost_col is None:
                return None

            revenue = pd.to_numeric(income[rev_col], errors='coerce')
            cost = pd.to_numeric(income[cost_col], errors='coerce')

            margin = 1 - cost / revenue
            valid = margin[margin.notna() & (margin.abs() < 1)]

            if len(valid) == 0:
                return None

            return round(valid.tail(periods).mean() * 100, 2)
        except Exception:
            return None

    def calculate_net_margin(self,
                             income: pd.DataFrame,
                             periods: int = 4) -> Optional[float]:
        """
        计算净利率
        净利率 = 净利润 / 营业收入

        Returns:
            平均净利率（百分比），失败返回None
        """
        try:
            rev_col = None
            for c in ['营业收入', '营业额', '总收入', '营业总收入']:
                if c in income.columns:
                    rev_col = c
                    break

            np_col = None
            for c in ['净利润', '归母净利润', '股东应占溢利', '持续经营业务税后利润']:
                if c in income.columns:
                    np_col = c
                    break

            if rev_col is None or np_col is None:
                return None

            revenue = pd.to_numeric(income[rev_col], errors='coerce')
            net_profit = pd.to_numeric(income[np_col], errors='coerce')

            margin = net_profit / revenue
            valid = margin[margin.notna() & (margin.abs() < 1)]

            if len(valid) == 0:
                return None

            return round(valid.tail(periods).mean() * 100, 2)
        except Exception:
            return None

    def calculate_debt_ratio(self,
                             balance: pd.DataFrame,
                             periods: int = 2) -> Optional[float]:
        """
        计算资产负债率
        资产负债率 = 总负债 / 总资产

        Returns:
            平均资产负债率（百分比），失败返回None
        """
        try:
            asset_col = None
            for c in ['总资产', '资产总计']:
                if c in balance.columns:
                    asset_col = c
                    break

            liability_col = None
            for c in ['总负债', '负债合计']:
                if c in balance.columns:
                    liability_col = c
                    break

            if asset_col is None or liability_col is None:
                return None

            total_assets = pd.to_numeric(balance[asset_col], errors='coerce')
            total_liabilities = pd.to_numeric(balance[liability_col], errors='coerce')

            ratio = total_liabilities / total_assets
            valid = ratio[ratio.notna() & (ratio.abs() < 2)]

            if len(valid) == 0:
                return None

            return round(valid.tail(periods).mean() * 100, 2)
        except Exception:
            return None

    def calculate_ocf_to_debt(self,
                              balance: pd.DataFrame,
                              cashflow: pd.DataFrame,
                              periods: int = 3) -> Optional[float]:
        """
        计算经营现金流/总负债
        反映公司用经营现金流偿还债务的能力

        Returns:
            经营现金流/总负债（百分比），失败返回None
        """
        try:
            ocf_col = None
            for c in ['经营现金流净额', '经营业务现金净额', '经营产生现金',
                      '经营活动产生的现金流量净额']:
                if c in cashflow.columns:
                    ocf_col = c
                    break

            liability_col = None
            for c in ['总负债', '负债合计']:
                if c in balance.columns:
                    liability_col = c
                    break

            if ocf_col is None or liability_col is None:
                return None

            common_dates = set(balance['报告日']) & set(cashflow['报告日']) if '报告日' in balance.columns and '报告日' in cashflow.columns else set()
            if len(common_dates) < 1:
                return None

            ratios = []
            for date in sorted(common_dates)[-periods:]:
                bal_row = balance[balance['报告日'] == date]
                cf_row = cashflow[cashflow['报告日'] == date]
                if bal_row.empty or cf_row.empty:
                    continue

                debt = pd.to_numeric(bal_row[liability_col].iloc[0], errors='coerce')
                ocf = pd.to_numeric(cf_row[ocf_col].iloc[0], errors='coerce')

                if pd.isna(debt) or pd.isna(ocf) or debt <= 0:
                    continue

                ratio = ocf / debt
                if abs(ratio) < 5:
                    ratios.append(ratio)

            if not ratios:
                return None

            return round(np.mean(ratios) * 100, 2)
        except Exception:
            return None

    def calculate_revenue_cagr(self,
                               income: pd.DataFrame,
                               years: int = 3) -> Optional[float]:
        """
        计算营收复合增长率(CAGR)

        Args:
            income: 利润表
            years: 计算年数

        Returns:
            营收CAGR（百分比），失败返回None
        """
        try:
            rev_col = None
            for c in ['营业收入', '营业额', '总收入', '营业总收入']:
                if c in income.columns:
                    rev_col = c
                    break

            if rev_col is None:
                return None

            if '报告日' in income.columns:
                annual_rows = income[income['报告日'].str.endswith('12-31')].copy()
                if len(annual_rows) < years + 1:
                    annual_rows = income
            else:
                annual_rows = income

            if len(annual_rows) < years + 1:
                return None

            annual_rows = annual_rows.reset_index(drop=True)
            revenue = pd.to_numeric(annual_rows[rev_col], errors='coerce').dropna()

            if len(revenue) < years + 1:
                return None

            revenue = revenue.tail(years + 1)
            start_rev = revenue.iloc[0]
            end_rev = revenue.iloc[-1]

            if start_rev <= 0 or end_rev <= 0:
                return None

            cagr = (end_rev / start_rev) ** (1 / years) - 1

            if abs(cagr) > 5:
                return None

            return round(cagr * 100, 2)
        except Exception:
            return None

    def calculate_pe_percentile(self,
                                stock_code: str = None,
                                pe_history: pd.Series = None,
                                current_pe: float = None) -> Optional[float]:
        """
        计算PE历史分位

        Returns:
            PE历史分位（0-100），失败返回None
        """
        try:
            if pe_history is None or len(pe_history) < 20:
                return None

            pe_valid = pd.to_numeric(pe_history, errors='coerce').dropna()
            pe_valid = pe_valid[(pe_valid > 0) & (pe_valid < 500)]

            if len(pe_valid) < 20:
                return None

            if current_pe is None:
                current_pe = pe_valid.iloc[-1]

            percentile = (pe_valid < current_pe).sum() / len(pe_valid) * 100

            return round(percentile, 2)
        except Exception:
            return None

    def calculate_all(self,
                      balance: pd.DataFrame,
                      income: pd.DataFrame,
                      cashflow: pd.DataFrame,
                      pe_history: pd.Series = None,
                      current_pe: float = None) -> Dict[str, Optional[float]]:
        """
        一键计算全部7个核心指标

        Returns:
            包含全部7个指标的字典
        """
        return {
            'roe': self.calculate_roe(balance, income),
            'gross_margin': self.calculate_gross_margin(income),
            'net_margin': self.calculate_net_margin(income),
            'debt_ratio': self.calculate_debt_ratio(balance),
            'ocf_to_debt': self.calculate_ocf_to_debt(balance, cashflow),
            'revenue_cagr_3y': self.calculate_revenue_cagr(income, years=3),
            'pe_percentile': self.calculate_pe_percentile(pe_history=pe_history, current_pe=current_pe)
        }

    def format_metrics(self, metrics: dict = None) -> str:
        """
        格式化输出财务指标

        Args:
            metrics: 结果字典

        Returns:
            格式化字符串
        """
        lines = ["=" * 50, "📊 核心财务指标", "=" * 50]

        m = metrics or {}

        labels = {
            'roe': 'ROE(净资产收益率)',
            'gross_margin': '毛利率',
            'net_margin': '净利率',
            'debt_ratio': '资产负债率',
            'ocf_to_debt': '经营现金流/总负债',
            'revenue_cagr_3y': '营收3年CAGR',
            'pe_percentile': 'PE历史分位'
        }

        for key, label in labels.items():
            value = m.get(key)
            if value is None:
                lines.append(f"  {label}: N/A (数据不足)")
            else:
                lines.append(f"  {label}: {value:.2f}%")

        lines.append("=" * 50)
        return "\n".join(lines)


if __name__ == "__main__":
    print("FinancialMetrics 已加载，使用 test_analyzer.py 进行测试")
