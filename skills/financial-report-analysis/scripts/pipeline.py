#!/usr/bin/env python3
"""
财报数据提取+规范化+校核 统一流水线
支持A股(新浪Sina)、港股/美股(东财EM)三大市场
"""

import akshare as ak
import pandas as pd
import numpy as np
import json
import os
import sys
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from data_normalizer import DataNormalizer
from verification_engine import VerificationEngine


@dataclass
class PipelineResult:
    code: str
    market: str
    status: str  # PASS / WARNINGS / ERRORS / FETCH_FAILED
    report_count: int
    normal_income: Optional[pd.DataFrame] = None
    normal_balance: Optional[pd.DataFrame] = None
    normal_cashflow: Optional[pd.DataFrame] = None
    verification_result: Optional[str] = None
    errors: List[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []


class FinancialPipeline:
    """财报分析主流水线"""

    MARKET_A = 'A股'
    MARKET_HK = '港股'
    MARKET_US = '美股'

    def __init__(self):
        self.normalizer = DataNormalizer()
        self.verifier = VerificationEngine()
        self.errors = []

    def identify_market(self, code: str) -> Tuple[str, str]:
        """
        识别市场和标准化代码
        600519 → A股
        hk02015 → 港股
        usAAPL → 美股
        00700 → 港股（纯数字6位自动判断）
        """
        code = code.strip().lower()

        if code.startswith('hk'):
            return self.MARKET_HK, code[2:]
        elif code.startswith('us') or code.startswith('en'):
            return self.MARKET_US, code[2:] if code.startswith('us') else code[5:]
        elif code.startswith('sz') or code.startswith('sh'):
            return self.MARKET_A, code[2:]
        else:
            # 纯数字代码
            if len(code) == 6:
                # 00/30开头是深交所A股，6开头是上交所A股
                if code[0] in ['0', '3']:
                    return self.MARKET_A, code
                elif code[0] == '6':
                    return self.MARKET_A, code
                else:
                    return self.MARKET_HK, code  # 港股代码(0xxxx)
            elif len(code) <= 5:
                return self.MARKET_HK, code.zfill(5)
            else:
                return self.MARKET_A, code

    def fetch_a_stock(self, code: str) -> Optional[Dict]:
        """A股(新浪Sina接口) — 宽表格式"""
        try:
            income = ak.stock_financial_report_sina(stock=code, symbol='利润表')
            balance = ak.stock_financial_report_sina(stock=code, symbol='资产负债表')
            cashflow = ak.stock_financial_report_sina(stock=code, symbol='现金流量表')

            if income is None or income.empty:
                return None

            for df in [income, balance, cashflow]:
                if not df.empty and '报告日' in df.columns:
                    df.sort_values('报告日', inplace=True)
                    df.reset_index(drop=True, inplace=True)

            return {
                'income': income,
                'balance': balance,
                'cashflow': cashflow
            }
        except Exception as e:
            self.errors.append(f'A股数据拉取失败 [{code}]: {e}')
            return None

    def fetch_hk_stock(self, code: str) -> Optional[Dict]:
        """港股(东财EM接口) — 长表格式"""
        try:
            income_long = ak.stock_financial_hk_report_em(stock=code, symbol='利润表', indicator='报告期')
            balance_long = ak.stock_financial_hk_report_em(stock=code, symbol='资产负债表', indicator='报告期')
            cashflow_long = ak.stock_financial_hk_report_em(stock=code, symbol='现金流量表', indicator='报告期')

            if income_long.empty and balance_long.empty and cashflow_long.empty:
                return None

            return {
                'income_long': income_long,
                'balance_long': balance_long,
                'cashflow_long': cashflow_long
            }
        except Exception as e:
            self.errors.append(f'港股数据拉取失败 [{code}]: {e}')
            return None

    def normalize_tables(self, raw: Dict, market: str) -> Tuple[Optional[pd.DataFrame], Optional[pd.DataFrame], Optional[pd.DataFrame]]:
        """将原始数据规范化为标准宽表"""
        income, balance, cashflow = None, None, None

        try:
            if market == self.MARKET_A:
                income = self.normalizer.normalize_sina_wide(raw['income'], 'income')
                balance = self.normalizer.normalize_sina_wide(raw['balance'], 'balance')
                cashflow = self.normalizer.normalize_sina_wide(raw['cashflow'], 'cashflow')
            elif market == self.MARKET_HK:
                income = self.normalizer.normalize_long(raw['income_long'], 'income')
                balance = self.normalizer.normalize_long(raw['balance_long'], 'balance')
                cashflow = self.normalizer.normalize_long(raw['cashflow_long'], 'cashflow')
            elif market == self.MARKET_US:
                income = self.normalizer.normalize_long(raw['income_long'], 'income')
                balance = self.normalizer.normalize_long(raw['balance_long'], 'balance')
                cashflow = self.normalizer.normalize_long(raw['cashflow_long'], 'cashflow')
        except Exception as e:
            self.errors.append(f'数据规范化失败: {e}')

        return income, balance, cashflow

    def align_tables(self, income: pd.DataFrame, balance: pd.DataFrame, cashflow: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, List[str]]:
        """按报告日交集对齐三表"""
        issues = []

        if '报告日' not in income.columns or '报告日' not in balance.columns or '报告日' not in cashflow.columns:
            issues.append('缺少报告日列，无法对齐')
            return income, balance, cashflow, issues

        # 标准化报告日为字符串
        for df in [income, balance, cashflow]:
            df['报告日'] = df['报告日'].astype(str).str[:10]

        common_dates = set(income['报告日']) & set(balance['报告日']) & set(cashflow['报告日'])

        if len(common_dates) < 4:
            issues.append(f'三份表共同报告期仅{len(common_dates)}个，不足以做趋势分析（需≥4个）')
            return income, balance, cashflow, issues

        income_aligned = income[income['报告日'].isin(common_dates)].reset_index(drop=True)
        balance_aligned = balance[balance['报告日'].isin(common_dates)].reset_index(drop=True)
        cashflow_aligned = cashflow[cashflow['报告日'].isin(common_dates)].reset_index(drop=True)

        return income_aligned, balance_aligned, cashflow_aligned, issues

    def run(self, code: str, save_raw: bool = True) -> PipelineResult:
        """
        完整流水线: 识别市场 → 拉取数据 → 规范化 → 对齐 → 校核
        """
        print(f"\n{'#'*60}")
        print(f"# 开始处理: {code}")
        print(f"{'#'*60}")

        market, norm_code = self.identify_market(code)
        print(f"  市场: {market} | 标准化代码: {norm_code}")

        # 步骤1: 拉取数据
        print("\n[Pipeline 1/4] 拉取原始数据...")
        if market == self.MARKET_A:
            raw = self.fetch_a_stock(norm_code)
        elif market in [self.MARKET_HK, self.MARKET_US]:
            raw = self.fetch_hk_stock(norm_code)
        else:
            return PipelineResult(code=code, market=market, status='FETCH_FAILED',
                                  report_count=0, errors=[f'不支持的市场类型: {market}'])

        if raw is None:
            return PipelineResult(code=code, market=market, status='FETCH_FAILED',
                                  report_count=0, errors=self.errors.copy())

        print(f"  ✓ 原始数据拉取成功")
        if market == self.MARKET_A:
            print(f"  利润表: {raw['income'].shape}, 资产负债表: {raw['balance'].shape}, 现金流量表: {raw['cashflow'].shape}")
        else:
            print(f"  利润表长表: {raw['income_long'].shape}, 资产负债表长表: {raw['balance_long'].shape}, 现金流量表长表: {raw['cashflow_long'].shape}")

        # 步骤2: 数据规范化
        print("\n[Pipeline 2/4] 数据规范化（统一为宽表）...")
        income, balance, cashflow = self.normalize_tables(raw, market)

        if income is None or income.empty:
            return PipelineResult(code=code, market=market, status='FETCH_FAILED',
                                  report_count=0, errors=self.errors.copy() + ['规范化后利润表为空'])

        print(f"  利润表宽表: {income.shape}")
        print(f"  资产负债表宽表: {balance.shape}")
        print(f"  现金流量表宽表: {cashflow.shape}")
        print(f"  规范化完成，标准科目:")
        print(f"    利润表: {list(income.columns[:8])}...")

        # 步骤3: 按报告日对齐
        print("\n[Pipeline 3/4] 按报告日对齐三表...")
        income, balance, cashflow, align_issues = self.align_tables(income, balance, cashflow)

        for issue in align_issues:
            print(f"  ⚠ {issue}")

        if len(align_issues) > 0 and '不足以' in align_issues[0]:
            return PipelineResult(code=code, market=market, status='WARNINGS',
                                  report_count=len(set(income['报告日']) & set(balance['报告日']) & set(cashflow['报告日'])),
                                  normal_income=income, normal_balance=balance, normal_cashflow=cashflow,
                                  errors=align_issues)

        common_dates = set(income['报告日']) & set(balance['报告日']) & set(cashflow['报告日'])
        print(f"  ✓ 对齐完成: 共同报告期 {len(common_dates)} 个 | 最近: {sorted(list(common_dates))[-5:]}")

        # 步骤4: 执行五层校核
        print("\n[Pipeline 4/4] 执行五层数据校核...")
        verification_result = self.verifier.verify_all(income, balance, cashflow)
        print(verification_result)

        # 保存规范化后的数据
        if save_raw:
            self.save_normalized(code, market, income, balance, cashflow)

        # 判定状态
        has_errors = any(r.severity == 'ERROR' for r in self.verifier.results if not r.passed)
        has_warnings = any(r.severity == 'WARNING' for r in self.verifier.results if not r.passed)

        if has_errors:
            status = 'ERRORS'
        elif has_warnings:
            status = 'WARNINGS'
        else:
            status = 'PASS'

        return PipelineResult(
            code=code,
            market=market,
            status=status,
            report_count=len(common_dates),
            normal_income=income,
            normal_balance=balance,
            normal_cashflow=cashflow,
            verification_result=verification_result,
            errors=self.errors.copy()
        )

    def save_normalized(self, code: str, market: str, income: pd.DataFrame,
                       balance: pd.DataFrame, cashflow: pd.DataFrame,
                       output_dir: str = "normalized_data"):
        """保存规范化后的数据"""
        os.makedirs(output_dir, exist_ok=True)
        code_dir = os.path.join(output_dir, f"{market}_{code}")
        os.makedirs(code_dir, exist_ok=True)

        income.to_csv(os.path.join(code_dir, "income.csv"), index=False, encoding='utf-8-sig')
        balance.to_csv(os.path.join(code_dir, "balance.csv"), index=False, encoding='utf-8-sig')
        cashflow.to_csv(os.path.join(code_dir, "cashflow.csv"), index=False, encoding='utf-8-sig')

        meta = {
            'code': code,
            'market': market,
            'normalize_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'income_shape': list(income.shape),
            'balance_shape': list(balance.shape),
            'cashflow_shape': list(cashflow.shape),
            'income_cols': list(income.columns),
            'balance_cols': list(balance.columns),
            'cashflow_cols': list(cashflow.columns),
        }
        with open(os.path.join(code_dir, 'meta.json'), 'w', encoding='utf-8') as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)

        print(f"\n  ✓ 规范化数据已保存到 {code_dir}")


def main():
    if len(sys.argv) < 2:
        print("用法: python pipeline.py <股票代码> [股票代码2] ...")
        print("示例: python pipeline.py 600519 hk02015 hk09868")
        print("说明: 自动识别市场，纯数字6位=A股(0/3/6开头)/港股，hk前缀=港股，us前缀=美股")
        sys.exit(1)

    codes = sys.argv[1:]
    pipeline = FinancialPipeline()

    results = []
    for code in codes:
        result = pipeline.run(code)
        results.append(result)
        pipeline.errors = []  # 重置错误列表

    # 汇总
    print(f"\n{'='*60}")
    print(f"{'最终汇总':*^60}")
    print(f"{'='*60}")

    for r in results:
        icon = {'PASS': '✅ PASS', 'WARNINGS': '🟡 WARNINGS', 'ERRORS': '🔴 ERRORS', 'FETCH_FAILED': '❌ FETCH_FAILED'}
        print(f"[{r.code}] ({r.market}) {icon.get(r.status, r.status)} | {r.report_count}期")
        if r.errors:
            for err in r.errors:
                print(f"  → {err}")
        print()


if __name__ == "__main__":
    main()
