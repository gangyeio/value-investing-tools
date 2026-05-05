#!/usr/bin/env python3
"""
股票数据获取器
封装AKShare接口，增加重试机制、缓存和字段一致性处理
"""

import akshare as ak
import pandas as pd
import numpy as np
import time
import hashlib
import pickle
import os
from typing import Dict, Optional, Tuple
from functools import wraps
import warnings
warnings.filterwarnings('ignore')


def retry(max_attempts: int = 3, delay: float = 1.0):
    """重试装饰器"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_attempts):
                try:
                    result = func(*args, **kwargs)
                    if result is not None and (isinstance(result, pd.DataFrame) and not result.empty):
                        return result
                    if attempt == max_attempts - 1:
                        return result
                except Exception as e:
                    last_exception = e
                    if attempt < max_attempts - 1:
                        time.sleep(delay * (attempt + 1))
            return None
        return wrapper
    return decorator


class StockDataFetcher:
    """
    股票财务数据获取器

    特性:
    - 自动识别市场(A股/港股/美股)
    - 重试机制（默认3次）
    - 本地缓存（TTL可配置）
    - 字段名一致性处理
    - 异常处理和友好错误提示
    """

    def __init__(self, cache_dir: str = ".akshare_cache", cache_ttl_hours: int = 24):
        """
        初始化获取器

        Args:
            cache_dir: 缓存目录
            cache_ttl_hours: 缓存有效期（小时）
        """
        self.cache_dir = cache_dir
        self.cache_ttl = cache_ttl_hours * 3600
        os.makedirs(cache_dir, exist_ok=True)

    def _get_cache_key(self, func_name: str, *args, **kwargs) -> str:
        """生成缓存key"""
        key_str = f"{func_name}:{str(args)}:{str(kwargs)}"
        return hashlib.md5(key_str.encode()).hexdigest()

    def _get_cache(self, cache_key: str) -> Optional[object]:
        """从缓存读取"""
        cache_file = os.path.join(self.cache_dir, f"{cache_key}.pkl")
        if not os.path.exists(cache_file):
            return None

        mtime = os.path.getmtime(cache_file)
        if time.time() - mtime > self.cache_ttl:
            os.remove(cache_file)
            return None

        try:
            with open(cache_file, 'rb') as f:
                return pickle.load(f)
        except Exception:
            return None

    def _save_cache(self, cache_key: str, data: object) -> None:
        """保存到缓存"""
        cache_file = os.path.join(self.cache_dir, f"{cache_key}.pkl")
        try:
            with open(cache_file, 'wb') as f:
                pickle.dump(data, f)
        except Exception:
            pass

    def identify_market(self, code: str) -> Tuple[str, str]:
        """
        识别市场和标准化代码

        Returns:
            (market, normalized_code)
            market: A股 / 港股 / 美股
        """
        code = code.strip().lower()

        if code.startswith('hk'):
            return '港股', code[2:]
        elif code.startswith('us'):
            return '美股', code[2:]
        elif code.startswith('sz') or code.startswith('sh'):
            return 'A股', code[2:]
        else:
            if len(code) == 6:
                if code[0] in ['0', '3', '6']:
                    return 'A股', code
                else:
                    return '港股', code
            elif len(code) <= 5:
                return '港股', code.zfill(5)
            else:
                return 'A股', code

    @retry(max_attempts=3, delay=1.0)
    def _fetch_a_income(self, code: str) -> Optional[pd.DataFrame]:
        """获取A股利润表"""
        return ak.stock_financial_report_sina(stock=code, symbol='利润表')

    @retry(max_attempts=3, delay=1.0)
    def _fetch_a_balance(self, code: str) -> Optional[pd.DataFrame]:
        """获取A股资产负债表"""
        return ak.stock_financial_report_sina(stock=code, symbol='资产负债表')

    @retry(max_attempts=3, delay=1.0)
    def _fetch_a_cashflow(self, code: str) -> Optional[pd.DataFrame]:
        """获取A股现金流量表"""
        return ak.stock_financial_report_sina(stock=code, symbol='现金流量表')

    @retry(max_attempts=3, delay=1.0)
    def _fetch_hk_income(self, code: str) -> Optional[pd.DataFrame]:
        """获取港股利润表（长表）"""
        return ak.stock_financial_hk_report_em(stock=code, symbol='利润表', indicator='报告期')

    @retry(max_attempts=3, delay=1.0)
    def _fetch_hk_balance(self, code: str) -> Optional[pd.DataFrame]:
        """获取港股资产负债表（长表）"""
        return ak.stock_financial_hk_report_em(stock=code, symbol='资产负债表', indicator='报告期')

    @retry(max_attempts=3, delay=1.0)
    def _fetch_hk_cashflow(self, code: str) -> Optional[pd.DataFrame]:
        """获取港股现金流量表（长表）"""
        return ak.stock_financial_hk_report_em(stock=code, symbol='现金流量表', indicator='报告期')

    def fetch_stock_basic(self, stock_code: str, use_cache: bool = True) -> Optional[Dict]:
        """
        获取股票基本信息

        Args:
            stock_code: 股票代码
            use_cache: 是否使用缓存

        Returns:
            基本信息字典，失败返回None
        """
        cache_key = self._get_cache_key('basic', stock_code) if use_cache else None

        if use_cache and cache_key:
            cached = self._get_cache(cache_key)
            if cached is not None:
                return cached

        try:
            market, norm_code = self.identify_market(stock_code)

            if market == 'A股':
                try:
                    stock_list = ak.stock_info_a_code_name()
                    match = stock_list[stock_list['code'] == norm_code]
                    if not match.empty:
                        result = {
                            'code': norm_code,
                            'name': match.iloc[0]['name'],
                            'market': market,
                            'exchange': 'SH' if norm_code.startswith('6') else 'SZ'
                        }
                        if use_cache and cache_key:
                            self._save_cache(cache_key, result)
                        return result
                except Exception:
                    pass

            result = {
                'code': norm_code,
                'name': stock_code,
                'market': market
            }
            if use_cache and cache_key:
                self._save_cache(cache_key, result)
            return result
        except Exception:
            return None

    def fetch_income_statement(self, stock_code: str, use_cache: bool = True) -> Optional[pd.DataFrame]:
        """
        获取利润表

        Args:
            stock_code: 股票代码
            use_cache: 是否使用缓存

        Returns:
            利润表DataFrame，失败返回None
        """
        cache_key = self._get_cache_key('income', stock_code) if use_cache else None

        if use_cache and cache_key:
            cached = self._get_cache(cache_key)
            if cached is not None:
                return cached

        market, norm_code = self.identify_market(stock_code)

        try:
            if market == 'A股':
                df = self._fetch_a_income(norm_code)
            else:
                df = self._fetch_hk_income(norm_code)

            if df is not None and not df.empty:
                df = self._normalize_columns(df)
                if use_cache and cache_key:
                    self._save_cache(cache_key, df)
            return df
        except Exception:
            return None

    def fetch_balance_sheet(self, stock_code: str, use_cache: bool = True) -> Optional[pd.DataFrame]:
        """
        获取资产负债表

        Args:
            stock_code: 股票代码
            use_cache: 是否使用缓存

        Returns:
            资产负债表DataFrame，失败返回None
        """
        cache_key = self._get_cache_key('balance', stock_code) if use_cache else None

        if use_cache and cache_key:
            cached = self._get_cache(cache_key)
            if cached is not None:
                return cached

        market, norm_code = self.identify_market(stock_code)

        try:
            if market == 'A股':
                df = self._fetch_a_balance(norm_code)
            else:
                df = self._fetch_hk_balance(norm_code)

            if df is not None and not df.empty:
                df = self._normalize_columns(df)
                if use_cache and cache_key:
                    self._save_cache(cache_key, df)
            return df
        except Exception:
            return None

    def fetch_cash_flow(self, stock_code: str, use_cache: bool = True) -> Optional[pd.DataFrame]:
        """
        获取现金流量表

        Args:
            stock_code: 股票代码
            use_cache: 是否使用缓存

        Returns:
            现金流量表DataFrame，失败返回None
        """
        cache_key = self._get_cache_key('cashflow', stock_code) if use_cache else None

        if use_cache and cache_key:
            cached = self._get_cache(cache_key)
            if cached is not None:
                return cached

        market, norm_code = self.identify_market(stock_code)

        try:
            if market == 'A股':
                df = self._fetch_a_cashflow(norm_code)
            else:
                df = self._fetch_hk_cashflow(norm_code)

            if df is not None and not df.empty:
                df = self._normalize_columns(df)
                if use_cache and cache_key:
                    self._save_cache(cache_key, df)
            return df
        except Exception:
            return None

    def _normalize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        标准化列名和数据格式

        Args:
            df: 原始DataFrame

        Returns:
            标准化后的DataFrame
        """
        df = df.copy()

        date_cols = ['报告日', 'REPORT_DATE', 'STD_REPORT_DATE', '报告日期']
        for col in date_cols:
            if col in df.columns:
                df = df.rename(columns={col: '报告日'})
                break

        if '报告日' in df.columns:
            df['报告日'] = df['报告日'].astype(str).str[:10]
            # Convert YYYYMMDD to YYYY-MM-DD format
            df['报告日'] = df['报告日'].apply(
                lambda x: f"{x[:4]}-{x[4:6]}-{x[6:8]}" if len(x) == 8 and x.isdigit() else x
            )
            df = df.sort_values('报告日').reset_index(drop=True)

        for col in df.columns:
            if col != '报告日' and not col.startswith('Unnamed'):
                try:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
                except Exception:
                    pass

        return df

    def fetch_bank_specific_data(self, stock_code: str, use_cache: bool = True) -> Optional[Dict]:
        """
        获取银行业专项数据（不良贷款率、拨备覆盖率、净息差、资本充足率）

        注意：AKShare可能不直接提供这些指标，本方法尝试从财务表中提取，
        如果无法获取则返回标记「数据待补充」

        Args:
            stock_code: 股票代码
            use_cache: 是否使用缓存

        Returns:
            包含银行业专项指标的字典，失败或数据缺失返回None
        """
        cache_key = self._get_cache_key('bank_specific', stock_code) if use_cache else None

        if use_cache and cache_key:
            cached = self._get_cache(cache_key)
            if cached is not None:
                return cached

        try:
            market, norm_code = self.identify_market(stock_code)

            # 获取资产负债表和利润表
            balance = self.fetch_balance_sheet(stock_code, use_cache)
            income = self.fetch_income_statement(stock_code, use_cache)

            result = {
                'npl_ratio': None,  # 不良贷款率
                'provision_coverage_ratio': None,  # 拨备覆盖率
                'nim': None,  # 净息差
                'core_tier1_ratio': None,  # 核心一级资本充足率
                'data_status': '数据待补充'  # 标记数据状态
            }

            if balance is not None and not balance.empty:
                latest = balance.iloc[-1]

                # 尝试从资产负债表中获取银行业专项指标
                # 不良贷款率
                for col in ['不良贷款率', '不良率', 'NPL Ratio']:
                    if col in latest:
                        val = pd.to_numeric(latest[col], errors='coerce')
                        if not pd.isna(val):
                            result['npl_ratio'] = val
                            result['data_status'] = '已获取'
                            break

                # 拨备覆盖率
                for col in ['拨备覆盖率', 'Provision Coverage Ratio']:
                    if col in latest:
                        val = pd.to_numeric(latest[col], errors='coerce')
                        if not pd.isna(val):
                            result['provision_coverage_ratio'] = val
                            result['data_status'] = '已获取'
                            break

                # 净息差
                for col in ['净息差', 'NIM', 'Net Interest Margin']:
                    if col in latest:
                        val = pd.to_numeric(latest[col], errors='coerce')
                        if not pd.isna(val):
                            result['nim'] = val
                            result['data_status'] = '已获取'
                            break

                # 核心一级资本充足率
                for col in ['核心一级资本充足率', 'Core Tier 1 Ratio', '资本充足率']:
                    if col in latest:
                        val = pd.to_numeric(latest[col], errors='coerce')
                        if not pd.isna(val):
                            result['core_tier1_ratio'] = val
                            result['data_status'] = '已获取'
                            break

            if use_cache and cache_key:
                self._save_cache(cache_key, result)

            return result
        except Exception:
            return None

    def fetch_all(self, stock_code: str, use_cache: bool = True) -> Optional[Dict]:
        """
        一键获取全部三张表

        Args:
            stock_code: 股票代码
            use_cache: 是否使用缓存

        Returns:
            包含三张表的字典
            失败返回None
        """
        basic = self.fetch_stock_basic(stock_code, use_cache)
        income = self.fetch_income_statement(stock_code, use_cache)
        balance = self.fetch_balance_sheet(stock_code, use_cache)
        cashflow = self.fetch_cash_flow(stock_code, use_cache)

        if income is None or income.empty:
            return None

        market, _ = self.identify_market(stock_code)

        return {
            'basic': basic or {},
            'income': income,
            'balance': balance if balance is not None else pd.DataFrame(),
            'cashflow': cashflow if cashflow is not None else pd.DataFrame(),
            'market': market
        }

    def clear_cache(self) -> None:
        """清空所有缓存"""
        import shutil
        if os.path.exists(self.cache_dir):
            shutil.rmtree(self.cache_dir)
            os.makedirs(self.cache_dir, exist_ok=True)

    def get_cache_size(self) -> Tuple[int, float]:
        """
        获取缓存信息

        Returns:
            (文件数, 总大小MB)
        """
        if not os.path.exists(self.cache_dir):
            return 0, 0.0

        files = os.listdir(self.cache_dir)
        total_size = sum(os.path.getsize(os.path.join(self.cache_dir, f)) for f in files)
        return len(files), total_size / (1024 * 1024)


if __name__ == "__main__":
    fetcher = StockDataFetcher()

    print("=" * 50)
    print("测试 StockDataFetcher - 贵州茅台(600519)")
    print("=" * 50)

    print("\n[1/4] 获取全部数据...")
    result = fetcher.fetch_all('600519', use_cache=True)

    if result is None:
        print("  ❌ 获取失败")
        exit(1)

    print(f"  ✓ 市场: {result['market']}")
    print(f"  ✓ 基本信息: {result['basic']}")
    print(f"  ✓ 利润表: {result['income'].shape}")
    print(f"  ✓ 资产负债表: {result['balance'].shape}")
    print(f"  ✓ 现金流量表: {result['cashflow'].shape}")

    print("\n[2/4] 计算核心财务指标...")
    from financial_metrics import FinancialMetrics
    metrics_calc = FinancialMetrics()
    metrics = metrics_calc.calculate_all(
        result['balance'],
        result['income'],
        result['cashflow']
    )
    print(metrics_calc.format_metrics(metrics))

    print("\n[3/4] 缓存信息...")
    file_count, size_mb = fetcher.get_cache_size()
    print(f"  缓存文件数: {file_count}")
    print(f"  缓存大小: {size_mb:.2f} MB")

    print("\n[4/4] 测试完成 ✓")
