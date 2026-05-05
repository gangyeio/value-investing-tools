#!/usr/bin/env python3
"""
价值投资视角财报分析工具
核心逻辑：先排雷 → 再验证护城河 → 输出结论
"""

import akshare as ak
import pandas as pd
import numpy as np
from typing import Dict, List, Tuple

class FinancialReportAnalyzer:
    def __init__(self):
        self.conclusion = {
            "rating": None,
            "highlights": [],
            "risks": [],
            "suggestion": ""
        }
    
    def get_stock_code(self, name_or_code: str) -> str:
        """根据名称或代码匹配股票代码"""
        # 处理已经是代码的情况
        if name_or_code.isdigit():
            if len(name_or_code) == 6:
                # 判断A股市场
                if name_or_code.startswith(('6', '0', '3')):
                    return name_or_code
            return name_or_code
        
        # 通过名称搜索
        try:
            stock_info = ak.stock_info_a_code_name()
            match = stock_info[stock_info['name'].str.contains(name_or_code)]
            if not match.empty:
                return match.iloc[0]['code']
        except Exception as e:
            print(f"搜索股票信息失败: {e}")
        return name_or_code
    
    def fetch_financial_data(self, code: str) -> Dict:
        """拉取核心财务数据"""
        try:
            # 新浪财经财务报表：返回结果中每行是一个报告期，每列是一个科目
            income = ak.stock_financial_report_sina(stock=code, symbol="利润表")
            balance = ak.stock_financial_report_sina(stock=code, symbol="资产负债表")
            cashflow = ak.stock_financial_report_sina(stock=code, symbol="现金流量表")
            
            # 按报告日排序，让最早的在前，最新的在后
            income = income.sort_values('报告日').reset_index(drop=True)
            balance = balance.sort_values('报告日').reset_index(drop=True)
            cashflow = cashflow.sort_values('报告日').reset_index(drop=True)
            
            # 所有科目转换为数值类型
            for col in income.columns:
                if col != '报告日' and not col.startswith('Unnamed'):
                    income[col] = pd.to_numeric(income[col], errors='coerce')
            for col in balance.columns:
                if col != '报告日' and not col.startswith('Unnamed'):
                    balance[col] = pd.to_numeric(balance[col], errors='coerce')
            for col in cashflow.columns:
                if col != '报告日' and not col.startswith('Unnamed'):
                    cashflow[col] = pd.to_numeric(cashflow[col], errors='coerce')
            
            return {
                "income": income,
                "balance": balance,
                "cashflow": cashflow
            }
        except Exception as e:
            print(f"拉取财务数据失败: {e}")
            return None
    
    def check_red_flags(self, data: Dict) -> List[str]:
        """排雷检查，返回风险列表"""
        risks = []
        income = data["income"]
        balance = data["balance"]
        cashflow = data["cashflow"]
        
        # 1. 现金流vs净利润匹配：检查最近两年
        try:
            # 取最近两年数据
            has_low = False
            for i in [-2, -1]:
                latest_net_profit = income['净利润'].iloc[i]
                # 找对应年份的现金流：新浪接口现金流量表报告期可能不一致，先拿最新
                if '经营活动产生的现金流量净额' not in cashflow.columns:
                    continue
                latest_ocf = cashflow['经营活动产生的现金流量净额'].iloc[-1] if i == -1 else cashflow['经营活动产生的现金流量净额'].iloc[-2]
                if pd.notna(latest_net_profit) and pd.notna(latest_ocf) and latest_ocf < 0.5 * latest_net_profit:
                    has_low = True
            if has_low:
                risks.append("最近两年存在经营现金流净额低于净利润50%的情况，利润质量存疑")
        except Exception as e:
            print(f"现金流检查失败: {e}")
            pass
        
        # 2. 存贷双高检查（唐朝原著正确逻辑）
        try:
            if '货币资金' not in balance.columns:
                raise ValueError("缺少货币资金科目")
            cash = balance['货币资金'].iloc[-1]
            short_loan = balance['短期借款'].iloc[-1] if '短期借款' in balance.columns else 0
            long_loan = balance['长期借款'].iloc[-1] if '长期借款' in balance.columns else 0
            due_debt = balance['一年内到期的非流动负债'].iloc[-1] if '一年内到期的非流动负债' in balance.columns else 0
            interest_bearing_debt = short_loan + long_loan + due_debt
            
            # 财务费用检查
            financial_expense = income['财务费用'].iloc[-1] if '财务费用' in income.columns else 0
            net_profit = income['净利润'].iloc[-1] if '净利润' in income.columns else 0
            
            # 正确逻辑：有息负债/货币资金 > 1.5 且 财务费用/净利润 > 10%
            if cash > 0 and net_profit > 0:
                debt_cash_ratio = interest_bearing_debt / cash
                finance_expense_ratio = abs(financial_expense) / net_profit
                if debt_cash_ratio > 1.5 and finance_expense_ratio > 0.1:
                    risks.append(f"存贷双高：有息负债/货币资金={debt_cash_ratio:.1f}，财务费用/净利润={finance_expense_ratio:.1%}，存在资金占用风险")
        except Exception as e:
            print(f"存贷双高检查失败: {e}")
            pass
        
        # 3. 商誉占比
        try:
            # 尝试不同的科目名称
            if '所有者权益(或股东权益)合计' in balance.columns:
                net_asset = balance['所有者权益(或股东权益)合计'].iloc[-1]
            elif '所有者权益合计' in balance.columns:
                net_asset = balance['所有者权益合计'].iloc[-1]
            elif '股东权益合计' in balance.columns:
                net_asset = balance['股东权益合计'].iloc[-1]
            else:
                raise ValueError("找不到净资产科目")
            goodwill = balance['商誉'].iloc[-1] if '商誉' in balance.columns else 0
            if goodwill / net_asset > 0.3:
                risks.append(f"商誉占净资产比例达到{goodwill/net_asset:.1%}，存在大额减值风险")
        except Exception as e:
            print(f"商誉检查失败: {e}")
            pass
        
        # 4. 有息负债率
        try:
            if '所有者权益(或股东权益)合计' in balance.columns:
                net_asset = balance['所有者权益(或股东权益)合计'].iloc[-1]
            elif '所有者权益合计' in balance.columns:
                net_asset = balance['所有者权益合计'].iloc[-1]
            elif '股东权益合计' in balance.columns:
                net_asset = balance['股东权益合计'].iloc[-1]
            else:
                raise ValueError("找不到净资产科目")
            short_loan = balance['短期借款'].iloc[-1] if '短期借款' in balance.columns else 0
            long_loan = balance['长期借款'].iloc[-1] if '长期借款' in balance.columns else 0
            due_debt = balance['一年内到期的非流动负债'].iloc[-1] if '一年内到期的非流动负债' in balance.columns else 0
            interest_bearing_debt = short_loan + long_loan + due_debt
            if interest_bearing_debt / net_asset > 0.5:
                risks.append(f"有息负债率达到{interest_bearing_debt/net_asset:.1%}，财务杠杆偏高")
        except Exception as e:
            print(f"有息负债检查失败: {e}")
            pass
        
        # 5. 分红融资比检查（唐朝原著核心规则）
        try:
            # 规则：上市以来累计分红 < 累计融资 × 30% → 圈钱机器，直接排除
            # 注意：此处需要外部传入分红和融资历史数据
            # 如果有数据则检查，否则返回警告信息
            if 'dividend_history' in data and 'financing_history' in data:
                dividend_history = data.get('dividend_history')
                financing_history = data.get('financing_history')
                if dividend_history is not None and financing_history is not None:
                    total_dividend = sum(dividend_history)
                    total_financing = sum(financing_history)
                    if total_financing > 0 and total_dividend < total_financing * 0.30:
                        risks.append(f"分红融资比偏低：累计分红{total_dividend:.0f}万 < 累计融资{total_financing:.0f}万×30%，可能是圈钱机器")
                else:
                    risks.append("缺少分红融资历史数据")
            else:
                risks.append("缺少分红融资历史数据")
        except Exception as e:
            print(f"分红融资比检查失败: {e}")
            risks.append("缺少分红融资历史数据")
        
        return risks
    
    def check_moat(self, data: Dict) -> Tuple[List[str], List[str]]:
        """验证护城河，返回亮点和风险"""
        highlights = []
        risks = []
        income = data["income"]
        balance = data["balance"]
        cashflow = data["cashflow"]
        
        # 计算最近5年ROE
        try:
            if '归属于母公司所有者的净利润' in income.columns:
                net_profit = income['归属于母公司所有者的净利润']
            elif '净利润' in income.columns:
                net_profit = income['净利润']
            else:
                raise ValueError("缺少净利润科目")
            
            if '所有者权益(或股东权益)合计' in balance.columns:
                net_asset = balance['所有者权益(或股东权益)合计']
            elif '所有者权益合计' in balance.columns:
                net_asset = balance['所有者权益合计']
            elif '股东权益合计' in balance.columns:
                net_asset = balance['股东权益合计']
            else:
                raise ValueError("缺少净资产科目")
            # 对齐年份，取最近5年（因为不同报表年份对应不同时间，这里取最新的n年数据，用年末净资产计算
            years = min(len(net_profit), len(net_asset), 5)
            roe_list = []
            # 索引转换，方便取数
            for i in range(len(net_profit) - years, len(net_profit)):
                # ROE = 净利润 / 期初净资产
                prev_idx = i - 1
                if prev_idx >= 0:
                    roe = net_profit.iloc[i] / net_asset.iloc[prev_idx]
                    roe_list.append(roe)
            if not roe_list:
                raise ValueError("无法计算ROE")
            avg_roe = np.mean(roe_list) * 100
            if avg_roe > 15:
                highlights.append(f"最近{len(roe_list)}年平均ROE达到{avg_roe:.1f}%，资本回报率优秀")
            elif avg_roe < 10:
                risks.append(f"最近{len(roe_list)}年平均ROE仅{avg_roe:.1f}%，资本回报率一般")
        except Exception as e:
            print(f"ROE计算失败: {e}")
            pass
        
        # 毛利率稳定性检查（重新计算：毛利率 = (营业收入 - 营业成本) / 营业收入
        try:
            revenue = income['营业收入']
            cost = income['营业成本']
            gross_margin = (revenue - cost) / revenue
            gross_margin_list = gross_margin.tail(3).values
            # 看趋势：允许1%以内的波动
            if abs(gross_margin_list[-1]) >= abs(gross_margin_list[0]) - 0.01:
                highlights.append(f"近三年毛利率稳定在{abs(gross_margin_list[-1]*100):.1f}%，具备稳定定价权")
            else:
                risks.append(f"近三年毛利率从{abs(gross_margin_list[0])*100:.1f}%下滑到{abs(gross_margin_list[-1])*100:.1f}%，竞争加剧，定价权下降")
        except Exception as e:
            print(f"毛利率检查失败: {e}")
            pass
        
        # 自由现金流检查
        try:
            if '经营活动产生的现金流量净额' not in cashflow.columns:
                raise ValueError("找不到经营现金流科目")
            ocf = cashflow['经营活动产生的现金流量净额'].iloc[-1]
            capex = cashflow['购建固定资产、无形资产和其他长期资产支付的现金'].iloc[-1] if '购建固定资产、无形资产和其他长期资产支付的现金' in cashflow.columns else 0
            fcf = ocf - capex
            net_profit = income['净利润'].iloc[-1]
            fcf_ratio = fcf / net_profit * 100
            if fcf_ratio > 50:
                highlights.append(f"自由现金流/净利润达到{abs(fcf_ratio):.1f}%，利润质量高")
            elif fcf_ratio < 0:
                risks.append("自由现金流为负，资本开支吞噬利润，重资产属性强")
        except Exception as e:
            print(f"自由现金流检查失败: {e}")
            pass
        
        # 应收账款增速检查
        try:
            receivables = balance['应收账款'] if '应收账款' in balance.columns else None
            revenue = income['营业收入']
            if receivables is not None and len(receivables) >= 2 and len(revenue) >= 2:
                rec_growth = (receivables.iloc[-1] - receivables.iloc[-2]) / abs(receivables.iloc[-2])
                rev_growth = (revenue.iloc[-1] - revenue.iloc[-2]) / abs(revenue.iloc[-2])
                if rec_growth > rev_growth + 0.1:
                    risks.append("应收账款增速高于营收增速，存在赊销冲业绩风险")
        except Exception as e:
            print(f"应收账款检查失败: {e}")
            pass
        
        # 存货增速检查
        try:
            inventory = balance['存货'] if '存货' in balance.columns else None
            revenue = income['营业收入']
            if inventory is not None and len(inventory) >= 2 and len(revenue) >= 2:
                inv_growth = (inventory.iloc[-1] - inventory.iloc[-2]) / abs(inventory.iloc[-2])
                rev_growth = (revenue.iloc[-1] - revenue.iloc[-2]) / abs(revenue.iloc[-2])
                if inv_growth > rev_growth + 0.1:
                    risks.append("存货增速高于营收增速，存在存货积压减值风险")
        except Exception as e:
            print(f"存货检查失败: {e}")
            pass
        
        return highlights, risks
    
    def analyze(self, name_or_code: str) -> Dict:
        """主分析流程"""
        code = self.get_stock_code(name_or_code)
        data = self.fetch_financial_data(code)
        if not data:
            self.conclusion = {
                "code": code,
                "name": name_or_code,
                "rating": "❌ 获取数据失败",
                "highlights": [],
                "risks": ["无法获取财务数据，请检查股票代码格式是否正确，或网络是否通畅"],
                "suggestion": "更换代码格式重试，美股直接写代码（如LI），港股写hk02015，A股直接写6位代码"
            }
            return self.conclusion
        
        self.conclusion = {
            "code": code,
            "name": name_or_code
        }
        
        # 第一步：排雷
        red_risks = self.check_red_flags(data)
        # 第二步：护城河验证
        moat_highlights, moat_risks = self.check_moat(data)
        
        # 合并结果
        all_risks = red_risks + moat_risks
        all_highlights = moat_highlights
        
        # 评级
        if len(red_risks) > 0:
            rating = "❌ 高风险"
            suggestion = "不建议纳入深度研究池，先解决明确的财务风险问题"
        elif len(all_risks) >= 3:
            rating = "⚠️ 存在多个异常点"
            suggestion = "需要进一步验证这些异常点的原因，暂时不急于进入深度研究"
        else:
            rating = "✅ 财务健康"
            suggestion = "可以进入深度研究池，下一步验证行业空间、竞争格局等非财务信息"
        
        self.conclusion = {
            "code": code,
            "name": name_or_code,
            "rating": rating,
            "highlights": all_highlights[:3],  # 只取Top3
            "risks": all_risks[:3],  # 只取Top3
            "suggestion": suggestion
        }
        
        return self.conclusion
    
    def format_output(self, result: Dict) -> str:
        """格式化输出"""
        output = f"【财报分析：{result['name']}（{result['code']}）】\n"
        output += f"🔴 总评级：{result['rating']}\n"
        output += "✅ 核心亮点：\n"
        for i, highlight in enumerate(result['highlights'], 1):
            output += f"{i}. {highlight}\n"
        output += "⚠️ 主要风险：\n"
        for i, risk in enumerate(result['risks'], 1):
            output += f"{i}. {risk}\n"
        output += f"💡 研究建议：{result['suggestion']}\n"
        return output

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("用法: python financial_analyzer.py 股票名称/代码")
        sys.exit(1)
    
    analyzer = FinancialReportAnalyzer()
    result = analyzer.analyze(sys.argv[1])
    print(analyzer.format_output(result))
