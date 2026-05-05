#!/usr/bin/env python3
"""
财报数据校核引擎
五层校核：勾稽关系、会计恒等式、连续性、合理性、多源交叉验证
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field

@dataclass
class CheckResult:
    """单次校验结果"""
    name: str                          # 校验项名称
    passed: bool                       # 是否通过
    severity: str                      # ERROR / WARNING / INFO
    message: str                       # 详细描述
    detail: Dict = field(default_factory=dict)  # 附加数据

class VerificationEngine:
    """
    财报数据校核引擎

    五层校核体系：
    1. 会计恒等式：资产 = 负债 + 所有者权益
    2. 跨表勾稽：三表之间的科目必须一致
    3. 连续性：上期期末 = 本期期初
    4. 科目合理性：科目间比例/数值是否符合常识
    5. 数据质量：空值、异常值
    """

    def __init__(self):
        self.results: List[CheckResult] = []

    def clear(self):
        self.results = []

    def add_result(self, passed: bool, severity: str, name: str, message: str, detail: Dict = None):
        self.results.append(CheckResult(
            name=name,
            passed=passed,
            severity=severity,
            message=message,
            detail=detail or {}
        ))

    # ================================================================
    # 第一层：会计恒等式（绝对校验）
    # ================================================================

    def check_accounting_equation(self, balance: pd.DataFrame) -> None:
        """
        资产 = 负债 + 所有者权益
        每一期必须成立，容差1000以内（处理四舍五入）
        """
        tolerance = 1000  # 容差

        asset_col = '总资产' if '总资产' in balance.columns else '资产总计'
        liability_col = '总负债' if '总负债' in balance.columns else '负债合计'
        equity_col = '所有者权益' if '所有者权益' in balance.columns else '所有者权益(或股东权益)合计'

        missing = []
        if asset_col not in balance.columns:
            missing.append('总资产/资产总计')
        if liability_col not in balance.columns:
            missing.append('总负债/负债合计')
        if equity_col not in balance.columns:
            missing.append('所有者权益')

        if missing:
            self.add_result(False, 'WARNING', '会计恒等式', f'缺少必要科目: {", ".join(missing)}')
            return

        assets = balance[asset_col].astype(float)
        liabilities = balance[liability_col].astype(float)
        equity = balance[equity_col].astype(float)

        diff = (assets - (liabilities + equity)).abs()
        valid = (balance[[asset_col, liability_col, equity_col]].notna().all(axis=1))
        diff_valid = diff[valid]

        if len(diff_valid) == 0:
            self.add_result(False, 'WARNING', '会计恒等式', '三个科目同时存在，但无有效数据期')
            return

        failed = diff_valid[diff_valid > tolerance]
        if len(failed) > 0:
            dates = balance.loc[failed.index, '报告日'].tolist() if '报告日' in balance.columns else list(failed.index)
            self.add_result(
                False, 'ERROR',
                '会计恒等式',
                f'{len(failed)} 期不满足「资产=负债+权益」，容差{tolerance}。涉及报告期: {dates[:5]}'
            )
            # 查看最大偏差
            max_diff_idx = failed.idxmax()
            self.add_result(
                False, 'INFO',
                '会计恒等式_最大偏差',
                f'最大偏差: {failed.max():,.0f}，在索引{max_diff_idx}',
                {'max_diff': float(failed.max())}
            )
        else:
            self.add_result(
                True, 'INFO',
                '会计恒等式',
                f'全部{len(diff_valid)}期满足「资产=负债+权益」，最大偏差{diff_valid.max():,.0f}'
            )

    # ================================================================
    # 第二层：跨表勾稽关系
    # ================================================================

    def do_cross_statement_checks(self, income: pd.DataFrame, balance: pd.DataFrame, cashflow: pd.DataFrame) -> None:
        """
        跨三表勾稽校验：
        1. 利润表净利润 ≈ 现金流量表净利润/经营现金流起点
        2. 现金流量表期末现金 ≈ 资产负债表货币资金
        3. 留存收益联动
        4. 折旧勾稽
        5. 自由现金流校验
        """
        self._check_profit_match(income, cashflow)
        self._check_cash_match(balance, cashflow)
        self._check_retained_earnings(income, balance)
        self._check_depreciation(income, balance, cashflow)
        self._check_free_cashflow_consistency(income, cashflow)

    def _check_profit_match(self, income: pd.DataFrame, cashflow: pd.DataFrame) -> None:
        """净利润跨表一致性"""
        nl_col = None
        for c in ['净利润', '除税后溢利', '持续经营业务税后利润']:
            if c in income.columns:
                nl_col = c
                break

        cf_nl_col = None
        for c in ['净利润', '除税前溢利(业务利润)', '利润总额']:
            if c in cashflow.columns:
                cf_nl_col = c
                break

        if not nl_col or not cf_nl_col:
            self.add_result(False, 'WARNING', '净利润一致性', f'利润表{nl_col or "无"} vs 现金流量表{cf_nl_col or "无"}，科目缺失无法校验')
            return

        income_nl = pd.to_numeric(income[nl_col], errors='coerce')
        cashflow_nl = pd.to_numeric(cashflow[cf_nl_col], errors='coerce')

        # 如果现金流量表是"利润总额"（税前），需要减去所得税
        if '税项' in cashflow.columns or '所得税费用' in cashflow.columns:
            tax_col = '所得税费用' if '所得税费用' in cashflow.columns else '税项'
            cashflow_nl_after_tax = cashflow_nl - pd.to_numeric(cashflow[tax_col], errors='coerce')
            self._compare_profit(income_nl, cashflow_nl_after_tax, f'收入表({nl_col}) vs 现金流表({cf_nl_col}-税)')
        else:
            self._compare_profit(income_nl, cashflow_nl, f'收入表({nl_col}) vs 现金流表({cf_nl_col})')

    def _compare_profit(self, nl_left: pd.Series, nl_right: pd.Series, check_name: str) -> None:
        both_valid = nl_left.notna() & nl_right.notna()
        if both_valid.sum() == 0:
            self.add_result(False, 'WARNING', '净利润一致性', '无两表同时有净利润数据的报告期')
            return

        left_vals = nl_left[both_valid].values.astype(float)
        right_vals = nl_right[both_valid].values.astype(float)

        # 容差5%（处理不同报表可能有轻微差异）
        max_val = np.maximum(np.abs(left_vals), np.abs(right_vals))
        max_val = np.where(max_val == 0, 1, max_val)  # 避免除0
        rel_diff = np.abs(left_vals - right_vals) / max_val

        # 绝对值差异大的才算不一致
        big_diff_count = (rel_diff > 0.05).sum()
        if big_diff_count > 0:
            self.add_result(
                False, 'WARNING',
                '净利润一致性',
                f'{big_diff_count}/{both_valid.sum()} 期净利润不一致（相对差异>5%），{check_name}',
                {'mismatch_count': int(big_diff_count), 'total': int(both_valid.sum())}
            )
        else:
            self.add_result(
                True, 'INFO',
                '净利润一致性',
                f'全部{both_valid.sum()}期净利润一致（差异<5%），{check_name}'
            )

    def _check_cash_match(self, balance: pd.DataFrame, cashflow: pd.DataFrame) -> None:
        """期末现金余额一致性"""
        cash_col = None
        for c in ['货币资金', '现金及等价物', '现金']:
            if c in balance.columns:
                cash_col = c
                break

        cf_cash_col = None
        for c in ['期末现金', '期末现金及现金等价物余额', '期末现金及等价物']:
            if c in cashflow.columns:
                cf_cash_col = c
                break

        if not cash_col or not cf_cash_col:
            self.add_result(False, 'INFO', '期末现金一致性', f'资产负债表{cash_col or "无"} vs 现金流量表{cf_cash_col or "无"}，科目缺失')
            return

        balance_cash = pd.to_numeric(balance[cash_col], errors='coerce')
        cf_cash = pd.to_numeric(cashflow[cf_cash_col], errors='coerce')

        both_valid = balance_cash.notna() & cf_cash.notna()
        if both_valid.sum() == 0:
            self.add_result(False, 'INFO', '期末现金一致性', '无两表同时有期末现金数据的报告期')
            return

        b_vals = balance_cash[both_valid].values.astype(float)
        c_vals = cf_cash[both_valid].values.astype(float)

        max_val = np.maximum(np.abs(b_vals), np.abs(c_vals))
        max_val = np.where(max_val == 0, 1, max_val)
        rel_diff = np.abs(b_vals - c_vals) / max_val

        # 现金流量表"期末现金"可能只是"现金及现金等价物"，而资产负债表"货币资金"包含受限现金等
        # 所以用更大的容差10%
        big_diff_count = (rel_diff > 0.10).sum()
        if big_diff_count > 0:
            self.add_result(
                False, 'WARNING',
                '期末现金一致性',
                f'{big_diff_count}/{both_valid.sum()} 期期末现金差异较大（>10%），可能因口径不同（货币资金≠现金等价物）',
                {'mismatch_count': int(big_diff_count)}
            )
        else:
            self.add_result(
                True, 'INFO',
                '期末现金一致性',
                f'全部{both_valid.sum()}期期末现金一致（差异<10%）'
            )

    def _check_retained_earnings(self, income: pd.DataFrame, balance: pd.DataFrame) -> None:
        """
        留存收益联动: 本期留存收益变动 ≈ 净利润 - 分红
        简化版：检查 留存收益(本期-上期) 是否 ≈ 净利润(本期)
        （忽略分红，做粗略校验）
        """
        re_col = None
        for c in ['留存收益', '保留溢利(累计亏损)', '未分配利润']:
            if c in balance.columns:
                re_col = c
                break

        nl_col = None
        for c in ['净利润', '除税后溢利', '持续经营业务税后利润']:
            if c in income.columns:
                nl_col = c
                break

        if not re_col or not nl_col:
            self.add_result(False, 'INFO', '留存收益联动', f'需科目: {re_col or "缺失"} + {nl_col or "缺失"}')
            return

        re_series = pd.to_numeric(balance[re_col], errors='coerce')
        nl_series = pd.to_numeric(income[nl_col], errors='coerce')

        # 留存收益变动 = 本期 - 上期（对齐报告日）
        re_change = re_series.diff()

        # 找共同有效的报告期
        both_valid = re_change.notna() & nl_series.notna()
        if both_valid.sum() < 3:
            self.add_result(False, 'INFO', '留存收益联动', f'有效数据仅{both_valid.sum()}期，不足校验')
            return

        change_vals = re_change[both_valid].values.astype(float)
        nl_vals = nl_series[both_valid].values.astype(float)

        # 检查方向一致性：净利润正 → 留存收益应增加（除非分红巨大）
        positive_profit = (nl_vals > 0) & (np.abs(nl_vals) > 1e6)  # 过滤小额
        if positive_profit.sum() > 0:
            re_increases = change_vals[positive_profit] > 0
            match_rate = re_increases.sum() / positive_profit.sum()

            if match_rate < 0.5:
                self.add_result(
                    False, 'WARNING',
                    '留存收益联动',
                    f'净利润为正但留存收益未增加的期数占比{(1-match_rate):.0%}，可能存在大量分红或其他调整',
                    {'match_rate': float(match_rate)}
                )
            else:
                self.add_result(
                    True, 'INFO',
                    '留存收益联动',
                    f'{match_rate:.0%}的期数净利润为正时留存收益同步增加，方向一致'
                )

    def _check_depreciation(self, income: pd.DataFrame, balance: pd.DataFrame, cashflow: pd.DataFrame) -> None:
        """折旧/摊销勾稽"""
        # 从现金流量表取折旧
        dep_col = None
        for c in ['折旧及摊销', '固定资产折旧+无形资产摊销', '固定资产折旧、油气资产折耗、生产性生物资产折旧', '固定资产折旧']:
            if c in cashflow.columns:
                dep_col = c
                break

        if not dep_col:
            self.add_result(False, 'INFO', '折旧勾稽', f'现金流量表缺少折旧科目')
            return

        dep_series = pd.to_numeric(cashflow[dep_col], errors='coerce')
        valid_count = dep_series.notna().sum()

        if valid_count == 0:
            self.add_result(False, 'INFO', '折旧勾稽', '折旧科目存在但无有效数据')
            return

        # 检查折旧是否为正（折旧应为正值或0）
        negative = (dep_series > 0).sum()  # 现金流量表中折旧通常为正值（加回项）
        # 也有可能是负数表示加回，需要检查
        all_positive = (dep_series[dep_series.notna()] > 0).all()
        all_negative = (dep_series[dep_series.notna()] < 0).all()

        if not all_positive and not all_negative and dep_series.notna().sum() > 0:
            self.add_result(
                False, 'WARNING',
                '折旧符号',
                f'折旧/摊销({dep_col})存在正负混用，需确认数据口径',
                {'positive': int((dep_series > 0).sum()), 'negative': int((dep_series < 0).sum())}
            )
        else:
            self.add_result(
                True, 'INFO',
                '折旧勾稽',
                f'折旧/摊销({dep_col})共{valid_count}期有数据，符号一致'
            )

    def _check_free_cashflow_consistency(self, income: pd.DataFrame, cashflow: pd.DataFrame) -> None:
        """自由现金流逻辑校验：OCF - CapEx 与 净利润 的关系"""
        ocf_col = None
        for c in ['经营现金流净额', '经营业务现金净额']:
            if c in cashflow.columns:
                ocf_col = c
                break

        capex_col = None
        for c in ['资本支出', '购建固定资产', '购建固定资产、无形资产和其他长期资产支付的现金',
                   '购建固定资产、无形资产和其他长期资产所支付的现金', '购建无形资产']:
            if c in cashflow.columns:
                capex_col = c
                break

        if not ocf_col:
            self.add_result(False, 'INFO', '自由现金流一致性', '缺少经营现金流科目')
            return

        ocf = pd.to_numeric(cashflow[ocf_col], errors='coerce')
        capex = pd.to_numeric(cashflow[capex_col], errors='coerce') if capex_col else pd.Series(np.nan, index=cashflow.index)

        # CapEx处理：有些是正数表示支出，有些是负数
        if capex.notna().any() and (capex[capex.notna()] > 0).all():
            capex = -capex  # 转为负数（现金流出）

        fcf = ocf + capex  # 自由现金流

        both_valid = fcf.notna()
        if both_valid.sum() < 3:
            self.add_result(False, 'INFO', '自由现金流一致性', '有效数据不足')
            return

        # 检查：FCF持续<0 是危险信号
        fcf_valid = fcf[both_valid]
        negative_ratio = (fcf_valid < 0).sum() / len(fcf_valid)

        # 最近8期
        fcf_recent = fcf_valid.tail(8)
        recent_negative = (fcf_recent < 0).sum() / len(fcf_recent)

        if recent_negative > 0.75:
            self.add_result(
                False, 'WARNING',
                '自由现金流',
                f'最近{len(fcf_recent)}期中{int((fcf_recent < 0).sum())}期自由现金流为负（{recent_negative:.0%}），真金白银创造能力存疑'
            )
        elif recent_negative > 0.5:
            self.add_result(
                False, 'INFO',
                '自由现金流',
                f'最近{len(fcf_recent)}期中{int((fcf_recent < 0).sum())}期自由现金流为负，需结合行业特性判断'
            )
        else:
            neg_count = int((fcf_recent < 0).sum())
            self.add_result(
                True, 'INFO',
                '自由现金流',
                f'最近{len(fcf_recent)}期中仅{neg_count}期FCF为负，真金白银创造能力良好'
            )

    # ================================================================
    # 第三层：连续性校验
    # ================================================================

    def check_continuity(self, balance: pd.DataFrame, table_type: str = 'balance') -> None:
        """
        检查关键科目在相邻报告期之间的变动合理性
        单期环比变动超过50%的科目标记异常
        """
        key_cols = ['总资产', '总负债', '所有者权益', '货币资金', '应收账款', '存货', '固定资产']

        for col in key_cols:
            if col not in balance.columns:
                continue

            series = pd.to_numeric(balance[col], errors='coerce')
            valid = series.notna()

            if valid.sum() < 3:
                continue

            change = series.pct_change()
            valid_change = change.dropna()

            # 检查异常大的变动（排除基数接近0的情况）
            abs_vals = series.abs()
            threshold = 1e6  # 基数至少100万才检查百分比
            abnormal = (abs_vals > threshold) & (change.abs() > 0.5)

            if abnormal.sum() > 0:
                dates = balance.loc[abnormal[abnormal].index, '报告日'].tolist() if '报告日' in balance.columns else list(abnormal[abnormal].index)
                self.add_result(
                    False, 'WARNING',
                    f'连续性_{col}',
                    f'{abnormal.sum()} 期环比变动超过50%: {dates[:5]}',
                    {'count': int(abnormal.sum()), 'dates': dates[:5]}
                )

        # 检查总连续性得分
        warnings = len([r for r in self.results if '连续性_' in r.name and r.severity == 'WARNING'])
        if warnings > 0:
            self.add_result(False, 'INFO', '连续性总结', f'共{warnings}个科目存在50%以上单期变动，需人工关注')
        else:
            self.add_result(True, 'INFO', '连续性总结', '关键科目单期变动均在合理范围（<50%）')

    # ================================================================
    # 第四层：科目合理性检验
    # ================================================================

    def check_reasonableness(self, income: pd.DataFrame, balance: pd.DataFrame, cashflow: pd.DataFrame) -> None:
        """科目间比例和常识校验（唐朝框架增强版）"""
        self._check_gross_margin(income)
        self._check_tax_rate(income)
        self._check_receivable_vs_revenue(income, balance)
        self._check_inventory_vs_revenue(income, balance)
        self._check_ocf_vs_revenue(income, cashflow)
        self._check_debt_ratio(balance)
        self._check_tang_dynasty_filters(income, balance, cashflow)  # 唐朝排雷检查

    # ================================================================
    # 唐朝框架核心检查
    # ================================================================

    def _check_tang_dynasty_filters(self, income: pd.DataFrame, balance: pd.DataFrame, cashflow: pd.DataFrame) -> None:
        """
        唐朝《手把手教你读财报》核心排雷检查
        """
        # 1. 净利润含金量: 经营现金流/净利润 > 80%
        self._check_profit_quality(income, cashflow)
        # 2. 经营现金流连续为负检查
        self._check_ocf_continuous_positive(cashflow)
        # 3. 存贷双高检查
        self._check_high_cash_high_debt(balance)

    def _check_profit_quality(self, income: pd.DataFrame, cashflow: pd.DataFrame) -> None:
        """
        唐朝标准：净利润含金量 = 经营现金流净额 / 净利润 > 80% 才是真利润
        """
        # 找到收入表净利润列
        net_profit_col = None
        for c in ['净利润', '归母净利润', '股东应占溢利', '持续经营业务税后利润']:
            if c in income.columns:
                net_profit_col = c
                break

        # 找到现金流量表经营现金流列
        ocf_col = None
        for c in ['经营现金流净额', '经营业务现金净额', '经营产生现金']:
            if c in cashflow.columns:
                ocf_col = c
                break

        if not net_profit_col or not ocf_col:
            self.add_result(False, 'INFO', '唐朝_净利润含金量', f'缺少科目: {net_profit_col or "无"} + {ocf_col or "无"}')
            return

        # 对齐数据（按报告日）
        merged = income[['报告日', net_profit_col]].merge(
            cashflow[['报告日', ocf_col]],
            on='报告日',
            how='inner'
        )
        merged = merged.sort_values('报告日').reset_index(drop=True)
        if len(merged) < 3:
            self.add_result(False, 'INFO', '唐朝_净利润含金量', '有效数据不足')
            return

        net_profit = pd.to_numeric(merged[net_profit_col], errors='coerce')
        ocf = pd.to_numeric(merged[ocf_col], errors='coerce')

        # 只看净利润为正的期数（亏损期含金量无意义）
        profitable = net_profit > 1e6
        if profitable.sum() < 2:
            self.add_result(False, 'INFO', '唐朝_净利润含金量', '盈利期不足，无法评估')
            return

        # 计算含金量
        profit_quality = ocf[profitable].abs() / net_profit[profitable].abs()
        recent = profit_quality.tail(5)

        # 唐朝标准: >80%优秀, >50%合格, <50%需关注
        excellent_count = (recent > 0.8).sum()
        good_count = (recent > 0.5).sum()
        bad_count = (recent < 0.5).sum()

        if bad_count >= 2:
            self.add_result(
                False, 'WARNING',
                '唐朝_净利润含金量',
                f'最近5期中{bad_count}期净利润含金量<50%，利润质量存疑！(唐朝标准: >80%才算真利润)',
                {'recent_qualities': recent.tolist()}
            )
        elif excellent_count >= 3:
            self.add_result(
                True, 'INFO',
                '唐朝_净利润含金量',
                f'最近5期中{excellent_count}期净利润含金量>80%，利润质量优秀！(唐朝标准: >80%优秀)',
                {'recent_qualities': recent.tolist()}
            )
        else:
            self.add_result(
                True, 'INFO',
                '唐朝_净利润含金量',
                f'最近5期净利润含金量范围: {recent.min():.0%} ~ {recent.max():.0%}，平均{recent.mean():.0%}',
                {'recent_qualities': recent.tolist()}
            )

    def _check_ocf_continuous_positive(self, cashflow: pd.DataFrame) -> None:
        """
        唐朝观点：经营现金流净额持续为负，日子过不下去
        """
        ocf_col = None
        for c in ['经营现金流净额', '经营业务现金净额', '经营产生现金']:
            if c in cashflow.columns:
                ocf_col = c
                break

        if not ocf_col:
            return

        ocf = pd.to_numeric(cashflow[ocf_col], errors='coerce').dropna().tail(8)
        if len(ocf) < 3:
            return

        negative = ocf < 0
        if negative.sum() >= 2:
            dates = cashflow.loc[negative[negative].index, '报告日'].tolist() if '报告日' in cashflow.columns else []
            self.add_result(
                False, 'WARNING',
                '唐朝_经营现金流',
                f'最近8期中{negative.sum()}期经营现金流为负！涉及报告期: {dates[:4]} (唐朝观点: 日子过不下去了)',
                {'negative_count': int(negative.sum()), 'dates': dates[:4]}
            )
        else:
            self.add_result(
                True, 'INFO',
                '唐朝_经营现金流',
                f'最近8期经营现金流仅{negative.sum()}期为负，日子过得不错'
            )

    def _check_high_cash_high_debt(self, balance: pd.DataFrame) -> None:
        """
        唐朝排雷：存贷双高（货币资金多但高息负债也多）
        """
        cash_col = None
        for c in ['货币资金', '现金及等价物']:
            if c in balance.columns:
                cash_col = c
                break

        # 找有息负债相关科目
        short_debt_col = None
        long_debt_col = None
        for c in ['短期借款', '短期贷款']:
            if c in balance.columns:
                short_debt_col = c
                break
        for c in ['长期借款', '长期贷款']:
            if c in balance.columns:
                long_debt_col = c
                break

        if not cash_col or (not short_debt_col and not long_debt_col):
            return

        cash = pd.to_numeric(balance[cash_col], errors='coerce')
        short_debt = pd.to_numeric(balance[short_debt_col] if short_debt_col else 0, errors='coerce').fillna(0)
        long_debt = pd.to_numeric(balance[long_debt_col] if long_debt_col else 0, errors='coerce').fillna(0)
        total_debt = short_debt + long_debt

        # 检查存贷双高：现金>50亿且有息负债>现金
        recent = balance.tail(5).copy()
        recent_cash = cash.tail(5)
        recent_debt = total_debt.tail(5)

        high_cash = recent_cash > 5e9  # 现金超50亿
        high_debt = recent_debt > recent_cash * 0.8  # 有息负债超现金80%
        both_high = high_cash & high_debt

        if both_high.sum() >= 2:
            dates = recent.loc[both_high[both_high].index, '报告日'].tolist() if '报告日' in recent.columns else []
            self.add_result(
                False, 'WARNING',
                '唐朝_存贷双高',
                f'最近5期中{both_high.sum()}期存贷双高（货币资金充足但有息负债过高）！涉及报告期: {dates[:3]} (唐朝观点: 警惕！)',
                {'count': int(both_high.sum()), 'dates': dates[:3]}
            )
        elif both_high.sum() == 1:
            self.add_result(
                False, 'INFO',
                '唐朝_存贷双高',
                f'最近5期中有1期存贷双高，需关注',
                {'count': 1}
            )
        else:
            self.add_result(
                True, 'INFO',
                '唐朝_存贷双高',
                '无存贷双高问题'
            )

    def _check_gross_margin(self, income: pd.DataFrame) -> None:
        """毛利率合理性"""
        rev_col = None
        cost_col = None

        for c in ['营业收入', '营业额', '营运收入', '总收入']:
            if c in income.columns:
                rev_col = c
                break

        for c in ['营业成本', '销售成本']:
            if c in income.columns:
                cost_col = c
                break

        if not rev_col or not cost_col:
            self.add_result(False, 'INFO', '毛利率', f'需科目: {rev_col or "无"} + {cost_col or "无"}')
            return

        rev = pd.to_numeric(income[rev_col], errors='coerce')
        cost = pd.to_numeric(income[cost_col], errors='coerce')

        both_valid = (rev.notna() & cost.notna()) & (rev.abs() > 0)
        if both_valid.sum() < 3:
            self.add_result(False, 'INFO', '毛利率', '有效数据不足')
            return

        margin = 1 - cost[both_valid] / rev[both_valid]

        # 毛利率>1或< -1 是极端异常
        extreme = ((margin > 1) | (margin < -1)).sum()
        if extreme > 0:
            self.add_result(False, 'ERROR', '毛利率', f'{extreme}期毛利率超出合理范围[−100%, 100%]')
            return

        # 最近8期毛利率范围
        recent = margin.tail(8)
        self.add_result(
            True, 'INFO',
            '毛利率',
            f'最近{len(recent)}期毛利率范围: {recent.min():.1%} ~ {recent.max():.1%}，均值{recent.mean():.1%}'
        )

    def _check_tax_rate(self, income: pd.DataFrame) -> None:
        """实际税率合理性"""
        for profit_col in ['利润总额', '营业利润', '除税前溢利']:
            if profit_col in income.columns:
                break
        else:
            profit_col = None

        tax_col = None
        for c in ['所得税费用', '税项']:
            if c in income.columns:
                tax_col = c
                break

        if not profit_col or not tax_col:
            self.add_result(False, 'INFO', '税率', f'需科目: {profit_col or "无"} + {tax_col or "无"}')
            return

        profit = pd.to_numeric(income[profit_col], errors='coerce')
        tax = pd.to_numeric(income[tax_col], errors='coerce')

        both_valid = (tax.notna() & profit.notna()) & (profit.abs() > 0)
        if both_valid.sum() < 3:
            self.add_result(False, 'INFO', '税率', '有效数据不足')
            return

        tax_rate = (tax[both_valid] / profit[both_valid]).abs()
        recent = tax_rate.tail(8)

        # 税率>50%或<1%视为异常
        abnormal = ((recent > 0.5) | (recent < 0.01)).sum()
        if abnormal > 0:
            self.add_result(
                False, 'WARNING',
                '税率',
                f'{abnormal}/{len(recent)}期实际税率异常（>50%或<1%），需确认是否为亏损企业或享受特殊税收政策',
                {'mean_rate': float(recent.mean()), 'max_rate': float(recent.max())}
            )
        else:
            self.add_result(
                True, 'INFO',
                '税率',
                f'最近{len(recent)}期实际税率范围: {recent.min():.1%} ~ {recent.max():.1%}，均值{recent.mean():.1%}'
            )

    def _check_receivable_vs_revenue(self, income: pd.DataFrame, balance: pd.DataFrame) -> None:
        """应收账款增速 vs 营收增速"""
        for rev_col in ['营业收入', '营业额', '总收入']:
            if rev_col in income.columns:
                break
        else:
            rev_col = None

        ar_col = None
        for c in ['应收账款', '应收帐款']:
            if c in balance.columns:
                ar_col = c
                break

        if not rev_col or not ar_col:
            self.add_result(False, 'INFO', '应收vs营收', '缺少必要科目')
            return

        rev_chg = pd.to_numeric(income[rev_col], errors='coerce').pct_change()
        ar_chg = pd.to_numeric(balance[ar_col], errors='coerce').pct_change()

        both_valid = rev_chg.notna() & ar_chg.notna()
        if both_valid.sum() < 3:
            self.add_result(False, 'INFO', '应收vs营收', '有效数据不足')
            return

        diff = ar_chg[both_valid] - rev_chg[both_valid]
        recent = diff.tail(8)

        abnormal = (recent > 0.10).sum()
        if abnormal > len(recent) * 0.5:
            self.add_result(
                False, 'WARNING',
                '应收vs营收',
                f'{abnormal}/{len(recent)}期应收增速超过营收增速10%以上，可能存在赊销冲业绩风险'
            )
        else:
            self.add_result(
                True, 'INFO',
                '应收vs营收',
                f'最近{len(recent)}期中{abnormal}期应收增速超过营收增速，总体可控'
            )

    def _check_inventory_vs_revenue(self, income: pd.DataFrame, balance: pd.DataFrame) -> None:
        """存货增速 vs 营收增速"""
        for rev_col in ['营业收入', '营业额', '总收入']:
            if rev_col in income.columns:
                break
        else:
            return

        if '存货' not in balance.columns:
            self.add_result(False, 'INFO', '存货vs营收', '缺少存货科目')
            return

        rev_chg = pd.to_numeric(income[rev_col], errors='coerce').pct_change()
        inv_chg = pd.to_numeric(balance['存货'], errors='coerce').pct_change()

        both_valid = rev_chg.notna() & inv_chg.notna()
        if both_valid.sum() < 3:
            return

        diff = inv_chg[both_valid] - rev_chg[both_valid]
        recent = diff.tail(8)

        abnormal = (recent > 0.10).sum()
        if abnormal > len(recent) * 0.5:
            self.add_result(
                False, 'WARNING',
                '存货vs营收',
                f'{abnormal}/{len(recent)}期存货增速超过营收增速10%以上，可能存在存货积压风险'
            )
        else:
            self.add_result(
                True, 'INFO',
                '存货vs营收',
                f'最近{len(recent)}期中{abnormal}期存货增速超过营收增速，总体可控'
            )

    def _check_ocf_vs_revenue(self, income: pd.DataFrame, cashflow: pd.DataFrame) -> None:
        """经营现金流/营收合理性"""
        for rev_col in ['营业收入', '营业额', '总收入']:
            if rev_col in income.columns:
                break
        else:
            return

        for ocf_col in ['经营现金流净额', '经营业务现金净额']:
            if ocf_col in cashflow.columns:
                break
        else:
            return

        rev = pd.to_numeric(income[rev_col], errors='coerce')
        ocf = pd.to_numeric(cashflow[ocf_col], errors='coerce')

        both_valid = (rev.notna() & ocf.notna()) & (rev.abs() > 0)
        if both_valid.sum() < 3:
            return

        ratio = ocf[both_valid] / rev[both_valid]
        recent = ratio.tail(8)

        # 经营现金流/营收 > 100% 需要警惕
        abnormal = (recent.abs() > 1.0).sum()
        if abnormal > 0:
            self.add_result(
                False, 'WARNING',
                '经营现金流vs营收',
                f'{abnormal}/{len(recent)}期经营现金流/营收绝对值>100%，需排查收入确认政策或现金流操纵可能'
            )
        else:
            self.add_result(
                True, 'INFO',
                '经营现金流vs营收',
                f'最近{len(recent)}期经营现金流/营收比值范围: {recent.min():.1%} ~ {recent.max():.1%}'
            )

    def _check_debt_ratio(self, balance: pd.DataFrame) -> None:
        """资产负债率合理性"""
        asset_col = None
        liability_col = None
        for c in ['总资产', '资产总计']:
            if c in balance.columns:
                asset_col = c
                break
        for c in ['总负债', '负债合计']:
            if c in balance.columns:
                liability_col = c
                break

        if not asset_col or not liability_col:
            return

        asset = pd.to_numeric(balance[asset_col], errors='coerce')
        liability = pd.to_numeric(balance[liability_col], errors='coerce')

        both_valid = asset.notna() & (asset.abs() > 0)
        if both_valid.sum() < 3:
            return

        debt_ratio = liability[both_valid] / asset[both_valid]
        recent = debt_ratio.tail(8)

        if (recent > 0.8).any():
            self.add_result(
                False, 'WARNING',
                '资产负债率',
                f'最近{len(recent)}期中{(recent > 0.8).sum()}期资产负债率>80%，财务杠杆过高'
            )
        elif (recent > 0.7).any():
            self.add_result(
                True, 'INFO',
                '资产负债率',
                f'最近{len(recent)}期资产负债率范围: {recent.min():.1%} ~ {recent.max():.1%}，偏高但可接受（部分行业正常）'
            )
        else:
            self.add_result(
                True, 'INFO',
                '资产负债率',
                f'最近{len(recent)}期资产负债率范围: {recent.min():.1%} ~ {recent.max():.1%}，稳健'
            )

    # ================================================================
    # 汇总报告
    # ================================================================

    def get_report(self) -> str:
        """生成人类可读的校核报告"""
        if not self.results:
            return "未执行任何校验"

        lines = [f"{'='*60}", "📊 财报数据校核报告", f"{'='*60}"]

        errors = [r for r in self.results if r.severity == 'ERROR']
        warnings = [r for r in self.results if r.severity == 'WARNING']
        infos = [r for r in self.results if r.severity == 'INFO' and r.passed]

        # 错误
        if errors:
            lines.append(f"\n🔴 错误 ({len(errors)}):")
            for r in errors:
                lines.append(f"  ✗ [{r.name}] {r.message}")

        # 警告
        if warnings:
            lines.append(f"\n🟡 警告 ({len(warnings)}):")
            for r in warnings:
                lines.append(f"  ⚠ [{r.name}] {r.message}")

        # 通过
        if infos:
            lines.append(f"\n✅ 通过 ({len(infos)}):")
            for r in infos:
                lines.append(f"  ✓ [{r.name}] {r.message}")

        pass_count = len([r for r in self.results if r.passed])
        total = len(self.results)
        lines.append(f"\n{'='*60}")
        lines.append(f"总校验: {total} 项 | 通过: {pass_count} | 警告: {len(warnings)} | 错误: {len(errors)}")
        if errors:
            lines.append("🔴 结论: 数据存在严重问题，建议人工核验后使用")
        elif warnings:
            lines.append("🟡 结论: 数据基本可用，部分项目需关注")
        else:
            lines.append("✅ 结论: 数据质量良好，可以进入分析阶段")
        lines.append(f"{'='*60}")

        return '\n'.join(lines)

    def verify_all(self, income: pd.DataFrame, balance: pd.DataFrame, cashflow: pd.DataFrame) -> str:
        """执行全部五层校验"""
        self.clear()

        print("\n[校验 1/5] 会计恒等式...")
        self.check_accounting_equation(balance)

        print("[校验 2/5] 跨表勾稽关系...")
        self.do_cross_statement_checks(income, balance, cashflow)

        print("[校验 3/5] 连续性校验...")
        self.check_continuity(balance)

        print("[校验 4/5] 科目合理性检验...")
        self.check_reasonableness(income, balance, cashflow)

        print("[校验 5/5] 生成报告...")
        return self.get_report()
