#!/usr/bin/env python3
"""
财报数据提取与校核工具
阶段1：拉取完整财报原始数据
阶段2：数据完整性校验、科目对齐、异常检测
"""

import akshare as ak
import pandas as pd
import numpy as np
import json
import os
from datetime import datetime
from typing import Dict, List, Tuple, Optional

class FinancialDataFetcher:
    """财报数据提取器"""
    
    def __init__(self):
        self.required_income_cols = [
            '营业总收入', '营业收入', '营业成本', '营业利润', 
            '净利润', '归属于母公司所有者的净利润'
        ]
        self.required_balance_cols = [
            '货币资金', '应收账款', '存货', '资产总计', 
            '短期借款', '长期借款', '所有者权益(或股东权益)合计'
        ]
        self.required_cashflow_cols = [
            '经营活动产生的现金流量净额',
            '购建固定资产、无形资产和其他长期资产支付的现金'
        ]
    
    def fetch_stock_financials(self, code: str) -> Dict:
        """拉取单只股票的三份财报"""
        try:
            # 利润表
            income = ak.stock_financial_report_sina(stock=code, symbol="利润表")
            # 资产负债表
            balance = ak.stock_financial_report_sina(stock=code, symbol="资产负债表")
            # 现金流量表
            cashflow = ak.stock_financial_report_sina(stock=code, symbol="现金流量表")
            
            # 按报告日排序（旧→新）
            for df in [income, balance, cashflow]:
                if '报告日' in df.columns:
                    df.sort_values('报告日', inplace=True)
                    df.reset_index(drop=True, inplace=True)
            
            return {
                "code": code,
                "fetch_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "income": income,
                "balance": balance,
                "cashflow": cashflow
            }
        except Exception as e:
            print(f"拉取失败 [{code}]: {e}")
            return None
    
    def save_raw_data(self, data: Dict, output_dir: str = "raw_data"):
        """保存原始数据到CSV"""
        os.makedirs(output_dir, exist_ok=True)
        code = data["code"]
        
        data["income"].to_csv(f"{output_dir}/{code}_income.csv", index=False, encoding="utf-8-sig")
        data["balance"].to_csv(f"{output_dir}/{code}_balance.csv", index=False, encoding="utf-8-sig")
        data["cashflow"].to_csv(f"{output_dir}/{code}_cashflow.csv", index=False, encoding="utf-8-sig")
        
        # 保存元数据
        meta = {
            "code": data["code"],
            "fetch_time": data["fetch_time"],
            "income_shape": list(data["income"].shape),
            "balance_shape": list(data["balance"].shape),
            "cashflow_shape": list(data["cashflow"].shape),
            "income_cols": list(data["income"].columns),
            "balance_cols": list(data["balance"].columns),
            "cashflow_cols": list(data["cashflow"].columns)
        }
        
        with open(f"{output_dir}/{code}_meta.json", "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)
        
        print(f"已保存原始数据到 {output_dir}/{code}_*.csv")


class FinancialDataVerifier:
    """财报数据校验器"""
    
    def __init__(self):
        self.issues = []
    
    def verify_completeness(self, data: Dict) -> Tuple[List[str], Dict]:
        """检查三份报表是否都成功获取，按报告日做对齐"""
        issues = []
        aligned_data = {"aligned": False}
        income = data.get("income")
        balance = data.get("balance")
        cashflow = data.get("cashflow")
        
        if income is None or income.empty:
            issues.append("利润表数据为空")
        if balance is None or balance.empty:
            issues.append("资产负债表数据为空")
        if cashflow is None or cashflow.empty:
            issues.append("现金流量表数据为空")
        
        if len(issues) > 0:
            return issues, aligned_data
        
        # 三份表各自有多少个报告期
        rows = {
            "income": len(income),
            "balance": len(balance),
            "cashflow": len(cashflow)
        }
        print(f"  原始数据: 利润表{rows['income']}行, 资产负债表{rows['balance']}行, 现金流量表{rows['cashflow']}行")
        
        # 按报告日做交集对齐（取三份表都有的报告日）
        if all("报告日" in df.columns for df in [income, balance, cashflow]):
            common_dates = set(income["报告日"]) & set(balance["报告日"]) & set(cashflow["报告日"])
            
            if len(common_dates) < 4:
                issues.append(f"三份表的共同报告日仅有{len(common_dates)}个，数据不足以为长期趋势分析提供支撑（至少需要4个报告期）")
                return issues, aligned_data
            
            # 过滤出共同报告日的数据
            income_aligned = income[income["报告日"].isin(common_dates)].reset_index(drop=True)
            balance_aligned = balance[balance["报告日"].isin(common_dates)].reset_index(drop=True)
            cashflow_aligned = cashflow[cashflow["报告日"].isin(common_dates)].reset_index(drop=True)
            
            aligned_data = {
                "aligned": True,
                "income": income_aligned,
                "balance": balance_aligned,
                "cashflow": cashflow_aligned,
                "common_dates": sorted(list(common_dates)),
                "report_count": len(common_dates)
            }
            
            print(f"✓ 按报告日对齐后: 共同报告期{len(common_dates)}个")
            print(f"  对齐后报告日: {', '.join(sorted(list(common_dates))[-8:])}")  # 只展示最近8个
        else:
            issues.append("缺少报告日列，无法对齐")
        
        return issues, aligned_data
    
    def verify_required_columns(self, data: Dict) -> List[str]:
        """检查关键科目是否存在"""
        issues = []
        income = data["income"]
        balance = data["balance"]
        cashflow = data["cashflow"]
        
        # 利润表必检科目
        missing_income = [col for col in [
            '营业总收入', '营业收入', '营业成本', '营业利润', '净利润'
        ] if col not in income.columns]
        
        if missing_income:
            issues.append(f"利润表缺少关键科目: {', '.join(missing_income)}")
        else:
            print("✓ 利润表关键科目完整")
        
        # 资产负债表必检科目（兼容不同命名）
        receivable_names = ['应收账款', '应收票据及应收账款', '应收款项', '应收款项融资']
        balance_checks = {
            '货币资金': ['货币资金'],
            '应收账款': receivable_names,
            '存货': ['存货'],
            '资产总计': ['资产总计'],
            '所有者权益(或股东权益)合计': ['所有者权益(或股东权益)合计', '股东权益合计', '所有者权益合计']
        }
        
        missing_balance = []
        for col_name, possible_names in balance_checks.items():
            found = any(name in balance.columns for name in possible_names)
            if not found:
                missing_balance.append(col_name)
        
        if missing_balance:
            issues.append(f"资产负债表缺少关键科目: {', '.join(missing_balance)}")
        else:
            print("✓ 资产负债表关键科目完整")
        
        # 现金流量表必检科目（兼容"所支付的现金"和"的支付的现金"两种命名）
        ocf_found = '经营活动产生的现金流量净额' in cashflow.columns
        
        capex_names = [
            '购建固定资产、无形资产和其他长期资产所支付的现金',
            '购建固定资产、无形资产和其他长期资产支付的现金'
        ]
        capex_found = any(c in cashflow.columns for c in capex_names)
        
        missing = []
        if not ocf_found:
            missing.append('经营活动产生的现金流量净额')
        if not capex_found:
            missing.append('资本支出科目（购建固定资产/无形资产等）')
        
        if missing:
            issues.append(f"现金流量表缺少关键科目: {', '.join(missing)}")
        else:
            print("✓ 现金流量表关键科目完整")
        
        return issues
    
    def verify_data_quality(self, data: Dict) -> List[str]:
        """检查数据质量：空值、异常值、连续性"""
        issues = []
        income = data["income"]
        balance = data["balance"]
        cashflow = data["cashflow"]
        
        # 兼容资产负债表科目名称
        receivable_col = None
        for name in ['应收账款', '应收票据及应收账款', '应收款项', '应收款项融资']:
            if name in balance.columns:
                receivable_col = name
                break
        
        # 兼容现金流量表科目名称
        capex_col = None
        for name in [
            '购建固定资产、无形资产和其他长期资产所支付的现金',
            '购建固定资产、无形资产和其他长期资产支付的现金'
        ]:
            if name in cashflow.columns:
                capex_col = name
                break
        
        # 转换关键列为数值类型
        numeric_cols_income = ['营业收入', '营业成本', '净利润', '营业利润']
        numeric_cols_balance = ['货币资金', receivable_col, '存货', '资产总计']
        numeric_cols_cashflow = ['经营活动产生的现金流量净额', capex_col]
        
        # 空值检查：重点关注最近8期（约2年数据）是否有空值
        recent_window = 8
        for cols, name in [
            (numeric_cols_income, "利润表"),
            (numeric_cols_balance, "资产负债表"),
            (numeric_cols_cashflow, "现金流量表")
        ]:
            df = data["income"] if name == "利润表" else data["balance"] if name == "资产负债表" else data["cashflow"]
            valid_cols = [c for c in cols if c is not None and c in df.columns]
            for col in valid_cols:
                # 检查最近N期是否有空值
                recent_null = df[col].tail(recent_window).isnull().sum()
                if recent_null > 0:
                    issues.append(f"{name}.{col} 在最近{recent_window}期存在{recent_null}个空值，影响近期分析")
                
                # 检查整体缺失比例（仅作为信息提示）
                total_null = df[col].isnull().sum()
                total_rows = len(df)
                if total_rows > 0:
                    null_ratio = total_null / total_rows
                    if 0.3 < null_ratio < 1.0 and recent_null == 0:
                        print(f"  ℹ {name}.{col} 共{total_null}个空值(占比{null_ratio:.0%}), 属历史数据缺失, 不影响近期分析")
        
        # 检查连续性和趋势
        if '营业收入' in income.columns and len(income) >= 3:
            rev = income['营业收入'].dropna().values
            if len(rev) >= 3:
                # 检查是否有连续下滑（非绝对风险，但需要标记）
                consecutive_down = 0
                for i in range(1, len(rev)):
                    if rev[i] < rev[i-1]:
                        consecutive_down += 1
                    else:
                        consecutive_down = 0
                
                if consecutive_down >= 2:
                    issues.append(f"营业收入连续{consecutive_down+1}期下滑，需关注经营趋势")
        
        # 检查异常负值（通常不应该为负的科目）
        if '营业收入' in income.columns:
            rev = income['营业收入'].dropna()
            if (rev < 0).any():
                issues.append("营业收入存在负值，需人工核验")
        
        if '资产总计' in balance.columns:
            assets = balance['资产总计'].dropna()
            if (assets <= 0).any():
                issues.append("资产总计存在零或负值，数据异常")
        
        return issues
    
    def verify_all(self, data: Dict) -> Dict:
        """执行完整校验流程"""
        print(f"\n{'='*50}")
        print(f"开始校验股票 [{data['code']}] 财报数据")
        print(f"{'='*50}")
        
        self.issues = []
        aligned_data = {"aligned": False}
        
        # 阶段1：数据完整性 + 按报告日对齐
        print("\n[1/4] 检查数据完整性并做报告日对齐...")
        self.issues, aligned_data = self.verify_completeness(data)
        
        # 阶段2：关键科目
        print("\n[2/4] 检查关键科目...")
        if aligned_data["aligned"]:
            work_data = {**data, **{"income": aligned_data["income"], "balance": aligned_data["balance"], "cashflow": aligned_data["cashflow"]}}
            self.issues.extend(self.verify_required_columns(work_data))
        else:
            print("→ 数据未对齐，跳过科目检查")
        
        # 阶段3：数据质量
        print("\n[3/4] 检查数据质量...")
        if aligned_data["aligned"]:
            self.issues.extend(self.verify_data_quality(work_data))
        else:
            print("→ 数据未对齐，跳过质量检查")
        
        # 阶段4：输出统计概览
        print("\n[4/4] 生成数据概览...")
        if aligned_data["aligned"]:
            self.issues.extend(self.print_summary(work_data, aligned_data))
        
        # 输出总结
        print(f"\n{'='*50}")
        if len(self.issues) == 0:
            print(f"✅ 股票 [{data['code']}] 财报数据校验通过，共{aligned_data.get('report_count', 0)}个报告期，可以进入分析阶段")
        else:
            print(f"⚠️ 发现 {len(self.issues)} 个问题:")
            for i, issue in enumerate(self.issues, 1):
                print(f"  {i}. {issue}")
        print(f"{'='*50}\n")
        
        return {
            "code": data["code"],
            "fetch_time": data.get("fetch_time"),
            "status": "PASS" if len(self.issues) == 0 else "ISSUES_FOUND",
            "aligned": aligned_data.get("aligned", False),
            "report_count": aligned_data.get("report_count", 0),
            "common_dates": aligned_data.get("common_dates", []),
            "issues": self.issues
        }
    
    def print_summary(self, data: Dict, aligned_data: Dict) -> List[str]:
        """打印数据统计概览"""
        income = data["income"]
        balance = data["balance"]
        cashflow = data["cashflow"]
        
        issues = []
        print(f"\n  📊 数据概览:")
        
        # 报告期范围
        if "报告日" in income.columns:
            dates = sorted(income["报告日"])
            print(f"  报告期: {dates[0]} ~ {dates[-1]}")
        
        # 营收趋势（最近3年）
        if "营业收入" in income.columns:
            rev = income["营业收入"].dropna()
            if len(rev) >= 3:
                recent = rev.tail(3).values
                print(f"  最近三期营收: {recent[-1]/1e8:.2f}亿, {recent[-2]/1e8:.2f}亿, {recent[-3]/1e8:.2f}亿")
        
        # 净利润趋势
        if "净利润" in income.columns:
            np_ = income["净利润"].dropna()
            if len(np_) >= 3:
                recent = np_.tail(3).values
                print(f"  最近三期净利: {recent[-1]/1e8:.2f}亿, {recent[-2]/1e8:.2f}亿, {recent[-3]/1e8:.2f}亿")
        
        # 经营现金流
        if "经营活动产生的现金流量净额" in cashflow.columns:
            ocf = cashflow["经营活动产生的现金流量净额"].dropna()
            if len(ocf) >= 3:
                recent = ocf.tail(3).values
                print(f"  最近三期经营现金流: {recent[-1]/1e8:.2f}亿, {recent[-2]/1e8:.2f}亿, {recent[-3]/1e8:.2f}亿")
        
        return issues


def main():
    """主流程：提取+校核"""
    import sys
    
    if len(sys.argv) < 2:
        print("用法: python fetch_and_verify.py <股票代码> [股票代码2] [股票代码3]")
        print("示例: python fetch_and_verify.py 600519 002594 hk02015")
        sys.exit(1)
    
    codes = sys.argv[1:]
    fetcher = FinancialDataFetcher()
    verifier = FinancialDataVerifier()
    
    results = []
    
    for code in codes:
        print(f"\n{'#'*50}")
        print(f"正在处理: {code}")
        print(f"{'#'*50}")
        
        # 步骤1：提取数据
        data = fetcher.fetch_stock_financials(code)
        if data is None:
            results.append({
                "code": code,
                "status": "FETCH_FAILED",
                "issues": ["无法获取财报数据"]
            })
            continue
        
        # 步骤2：保存原始数据
        fetcher.save_raw_data(data, output_dir=f"raw_data/{code}")
        
        # 步骤3：执行校验
        verify_result = verifier.verify_all(data)
        results.append(verify_result)
    
    # 汇总输出
    print(f"\n{'='*60}")
    print(f"{'最终汇总':*^60}")
    print(f"{'='*60}")
    
    for r in results:
        status_icon = "✅ PASS" if r["status"] == "PASS" else ("❌ FAILED" if r["status"] == "FETCH_FAILED" else "⚠️ ISSUES")
        print(f"[{r['code']}] {status_icon}")
        if r.get("issues"):
            for issue in r["issues"]:
                print(f"  → {issue}")
        print()


if __name__ == "__main__":
    main()
