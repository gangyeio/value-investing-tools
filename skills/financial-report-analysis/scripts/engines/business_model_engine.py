#!/usr/bin/env python3
"""
商业模式画像引擎（Layer 0）
在排雷之前执行，先理解"这是什么生意"
3个财报可量化维度：现金流肖像 + 规模效应 + 盈利模式识别
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum


class CashflowPortraitType(Enum):
    """现金流肖像类型"""
    COW = ("🐄 奶牛型", "经营赚现金、投资适度扩张、还债分红，优质成熟公司标志")
    BULL = ("🐂 蛮牛型", "经营赚现金、积极投资扩张、还债，高速成长期")
    GAMBLER = ("🎰 赌徒型", "经营亏损、靠融资投资，高风险高回报")
    OLD_MONEY = ("💰 吃老本型", "经营赚现金但借债，警惕资金链")
    BURNER = ("🔥 烧钱型", "经营亏损、投资扩张、靠融资，初创期典型")
    DEFENSIVE = ("🛡️ 防守型", "经营赚现金、收缩投资、还债分红，成熟保守")
    FINANCING = ("🏦 融资型", "经营亏损、靠融资维持，需深入排查")
    STABLE = ("⚖️ 平衡型", "经营微利、投资与融资平衡，过渡期")


@dataclass
class CashflowPortrait:
    """现金流肖像结果"""
    portrait_type: CashflowPortraitType
    ocf_direction: str   # "+" 或 "-"
    icf_direction: str   # "+" 或 "-"
    fcf_direction: str   # "+" 或 "-"
    description: str
    score: float = 50.0  # 0-100分


@dataclass
class ScaleEffectResult:
    """规模效应验证结果"""
    elasticity: Optional[float] = None  # 弹性系数
    revenue_growth: Optional[float] = None  # 营收增长率
    expense_growth: Optional[float] = None  # 费用增长率
    verified: bool = False  # 规模效应是否已验证
    description: str = "数据不足"
    score: float = 50.0


@dataclass
class ProfitModelResult:
    """盈利模式识别结果"""
    model_type: str = "未知"  # 盈利模式类型标签
    gross_margin: Optional[float] = None
    sales_expense_ratio: Optional[float] = None
    rd_expense_ratio: Optional[float] = None
    debt_ratio: Optional[float] = None
    description: str = "数据不足"
    score: float = 50.0


@dataclass
class BusinessModelPortrait:
    """商业模式画像完整结果"""
    stock_code: str = ""
    stock_name: str = ""
    industry: str = ""
    cashflow_portrait: Optional[CashflowPortrait] = None
    scale_effect: Optional[ScaleEffectResult] = None
    profit_model: Optional[ProfitModelResult] = None


class BusinessModelEngine:
    """
    商业模式画像引擎（Layer 0）
    
    在排雷之前执行，先理解"这是什么生意"。
    只做财报可量化部分：现金流肖像、规模效应、盈利模式识别。
    """
    
    def __init__(self, industry: str = "制造业"):
        self.industry = industry
    
    def analyze_cashflow_portrait(self, cashflow: pd.DataFrame) -> CashflowPortrait:
        """
        现金流肖像分类
        
        根据经营/投资/筹资现金流的正负组合，分类为8种公司类型。
        需要至少1期现金流数据。
        """
        try:
            if cashflow is None or cashflow.empty:
                return CashflowPortrait(
                    portrait_type=CashflowPortraitType.STABLE,
                    ocf_direction="?", icf_direction="?", fcf_direction="?",
                    description="缺少现金流数据",
                    score=50.0
                )
            
            # 获取最新一期的三项现金流
            if '经营活动产生的现金流量净额' not in cashflow.columns:
                return CashflowPortrait(
                    portrait_type=CashflowPortraitType.STABLE,
                    ocf_direction="?", icf_direction="?", fcf_direction="?",
                    description="缺少经营现金流数据",
                    score=50.0
                )
            
            ocf = cashflow['经营活动产生的现金流量净额'].iloc[-1]
            ocf_dir = "+" if pd.notna(ocf) and ocf > 0 else "-"
            
            # 投资现金流
            if '投资活动产生的现金流量净额' in cashflow.columns:
                icf = cashflow['投资活动产生的现金流量净额'].iloc[-1]
                icf_dir = "+" if pd.notna(icf) and icf > 0 else "-"
            else:
                icf_dir = "?"
            
            # 筹资现金流
            if '筹资活动产生的现金流量净额' in cashflow.columns:
                fcf = cashflow['筹资活动产生的现金流量净额'].iloc[-1]
                fcf_dir = "+" if pd.notna(fcf) and fcf > 0 else "-"
            else:
                fcf_dir = "?"
            
            # 根据正负组合分类
            pattern = f"{ocf_dir}{icf_dir}{fcf_dir}"
            
            portrait_map = {
                "+-+": CashflowPortraitType.OLD_MONEY,   # 吃老本型
                "+--": CashflowPortraitType.COW,          # 奶牛型
                "++-": CashflowPortraitType.BULL,         # 蛮牛型
                "-+-": CashflowPortraitType.GAMBLER,      # 赌徒型
                "-++": CashflowPortraitType.BURNER,       # 烧钱型
                "+-+": CashflowPortraitType.OLD_MONEY,    # 吃老本型
                "---": CashflowPortraitType.FINANCING,     # 融资型
                "+++": CashflowPortraitType.BURNER,        # 烧钱型（变体）
            }
            
            # 特殊处理：++- 可能是蛮牛，也可能是防守
            if pattern == "+--":
                # 检查投资是否在收缩
                if len(cashflow) >= 2 and '投资活动产生的现金流量净额' in cashflow.columns:
                    prev_icf = cashflow['投资活动产生的现金流量净额'].iloc[-2] if len(cashflow) >= 2 else 0
                    curr_icf = cashflow['投资活动产生的现金流量净额'].iloc[-1]
                    if pd.notna(prev_icf) and pd.notna(curr_icf) and abs(curr_icf) < abs(prev_icf) * 0.5:
                        portrait_type = CashflowPortraitType.DEFENSIVE
                    else:
                        portrait_type = CashflowPortraitType.COW
                else:
                    portrait_type = CashflowPortraitType.COW
            else:
                portrait_type = portrait_map.get(pattern, CashflowPortraitType.STABLE)
            
            # 评分
            score_map = {
                CashflowPortraitType.COW: 95.0,
                CashflowPortraitType.BULL: 75.0,
                CashflowPortraitType.DEFENSIVE: 70.0,
                CashflowPortraitType.OLD_MONEY: 55.0,
                CashflowPortraitType.STABLE: 50.0,
                CashflowPortraitType.BURNER: 35.0,
                CashflowPortraitType.GAMBLER: 20.0,
                CashflowPortraitType.FINANCING: 15.0,
            }
            
            return CashflowPortrait(
                portrait_type=portrait_type,
                ocf_direction=ocf_dir,
                icf_direction=icf_dir,
                fcf_direction=fcf_dir,
                description=portrait_type.value[1],
                score=score_map.get(portrait_type, 50.0)
            )
            
        except Exception as e:
            return CashflowPortrait(
                portrait_type=CashflowPortraitType.STABLE,
                ocf_direction="?", icf_direction="?", fcf_direction="?",
                description=f"分析失败: {e}",
                score=50.0
            )
    
    def analyze_scale_effect(self, income: pd.DataFrame) -> ScaleEffectResult:
        """
        规模效应验证
        
        计算营收增长率 vs 费用增长率的弹性系数。
        弹性系数 > 1：费用增速低于营收增速，规模效应正在释放
        """
        try:
            if income is None or income.empty:
                return ScaleEffectResult(description="缺少利润表数据")
            
            if '营业收入' not in income.columns or len(income) < 2:
                return ScaleEffectResult(description="需要至少2期营收数据")
            
            # 计算营收增长率
            revenue = income['营业收入'].dropna()
            if len(revenue) < 2:
                return ScaleEffectResult(description="有效营收数据不足")
            
            latest_rev = revenue.iloc[-1]
            prev_rev = revenue.iloc[-2]
            
            if pd.isna(latest_rev) or pd.isna(prev_rev) or prev_rev <= 0:
                return ScaleEffectResult(description="营收数据异常")
            
            revenue_growth = (latest_rev - prev_rev) / abs(prev_rev)
            
            # 计算费用增长率（销售+管理+研发+财务费用合计）
            expense_cols = []
            for col in ['销售费用', '管理费用', '研发费用', '财务费用']:
                if col in income.columns:
                    expense_cols.append(col)
            
            if not expense_cols:
                return ScaleEffectResult(
                    revenue_growth=revenue_growth,
                    description="缺少费用数据"
                )
            
            latest_expense = sum(income[col].iloc[-1] for col in expense_cols if pd.notna(income[col].iloc[-1]))
            prev_expense = sum(income[col].iloc[-2] for col in expense_cols if pd.notna(income[col].iloc[-2]))
            
            if prev_expense <= 0:
                return ScaleEffectResult(
                    revenue_growth=revenue_growth,
                    description="费用数据异常"
                )
            
            expense_growth = (latest_expense - prev_expense) / abs(prev_expense)
            
            # 计算弹性系数
            if abs(expense_growth) < 0.001:
                # 费用几乎不变，规模效应极强
                elasticity = 10.0 if revenue_growth > 0 else 0.0
            else:
                elasticity = revenue_growth / expense_growth
            
            # 判断规模效应
            if elasticity > 1.2:
                verified = True
                description = f"弹性系数={elasticity:.1f}，费用增速低于营收增速，规模效应正在释放"
                score = 90.0
            elif elasticity > 0.8:
                verified = True
                description = f"弹性系数={elasticity:.1f}，费用增速与营收增速基本同步"
                score = 60.0
            else:
                verified = False
                description = f"弹性系数={elasticity:.1f}，费用增速高于营收增速，规模效应尚未体现"
                score = 30.0
            
            return ScaleEffectResult(
                elasticity=round(elasticity, 2),
                revenue_growth=round(revenue_growth, 4),
                expense_growth=round(expense_growth, 4),
                verified=verified,
                description=description,
                score=score
            )
            
        except Exception as e:
            return ScaleEffectResult(description=f"分析失败: {e}")
    
    def analyze_profit_model(self, income: pd.DataFrame, balance: pd.DataFrame) -> ProfitModelResult:
        """
        盈利模式识别
        
        根据毛利率+费用率结构，识别盈利模式类型。
        """
        try:
            if income is None or income.empty:
                return ProfitModelResult(description="缺少利润表数据")
            
            # 计算毛利率
            gross_margin = None
            if '营业收入' in income.columns and '营业成本' in income.columns:
                revenue = income['营业收入'].iloc[-1]
                cost = income['营业成本'].iloc[-1]
                if pd.notna(revenue) and pd.notna(cost) and revenue > 0:
                    gross_margin = (revenue - cost) / revenue
            
            # 计算销售费用率
            sales_expense_ratio = None
            if '销售费用' in income.columns and '营业收入' in income.columns:
                sales = income['销售费用'].iloc[-1]
                revenue = income['营业收入'].iloc[-1]
                if pd.notna(sales) and pd.notna(revenue) and revenue > 0:
                    sales_expense_ratio = sales / revenue
            
            # 计算研发费用率
            rd_expense_ratio = None
            if '研发费用' in income.columns and '营业收入' in income.columns:
                rd = income['研发费用'].iloc[-1]
                revenue = income['营业收入'].iloc[-1]
                if pd.notna(rd) and pd.notna(revenue) and revenue > 0:
                    rd_expense_ratio = rd / revenue
            
            # 计算资产负债率
            debt_ratio = None
            if balance is not None and not balance.empty:
                if '负债合计' in balance.columns and '资产总计' in balance.columns:
                    debt = balance['负债合计'].iloc[-1]
                    assets = balance['资产总计'].iloc[-1]
                    if pd.notna(debt) and pd.notna(assets) and assets > 0:
                        debt_ratio = debt / assets
            
            # 识别盈利模式
            model_type = "未知"
            description = "数据不足"
            score = 50.0
            
            gm = gross_margin if gross_margin is not None else 0
            ser = sales_expense_ratio if sales_expense_ratio is not None else 0
            rdr = rd_expense_ratio if rd_expense_ratio is not None else 0
            dr = debt_ratio if debt_ratio is not None else 0
            
            if dr > 0.7 and self.industry in ['银行', '金融']:
                model_type = "🏦 金融杠杆型"
                description = f"资产负债率{dr:.1%}，以息差/手续费为核心收入，金融行业特征"
                score = 60.0
            elif gm > 0.6 and ser < 0.15:
                model_type = "👑 品牌溢价型"
                description = f"毛利率{gm:.1%}，销售费用率{ser:.1%}，产品具有极强品牌溢价能力，定价权是核心护城河"
                score = 95.0
            elif gm > 0.5 and rdr > 0.1:
                model_type = "🔬 技术驱动型"
                description = f"毛利率{gm:.1%}，研发费用率{rdr:.1%}，技术创新是核心竞争力"
                score = 85.0
            elif gm > 0.6 and ser > 0.2:
                model_type = "📱 平台撮合型"
                description = f"毛利率{gm:.1%}，销售费用率{ser:.1%}，平台效应+广告/佣金变现"
                score = 80.0
            elif gm < 0.3:
                model_type = "🏭 规模制造型"
                description = f"毛利率{gm:.1%}，靠规模效应和成本控制取胜"
                score = 55.0
            elif gm < 0.4 and ser > 0.15:
                model_type = "🛒 渠道驱动型"
                description = f"毛利率{gm:.1%}，销售费用率{ser:.1%}，渠道建设是核心投入"
                score = 50.0
            elif gm > 0.4:
                model_type = "💎 差异化型"
                description = f"毛利率{gm:.1%}，具备一定的差异化定价能力"
                score = 70.0
            else:
                model_type = "📊 综合型"
                description = f"毛利率{gm:.1%}，盈利模式特征不明显"
                score = 50.0
            
            return ProfitModelResult(
                model_type=model_type,
                gross_margin=round(gm, 4) if gross_margin else None,
                sales_expense_ratio=round(ser, 4) if sales_expense_ratio else None,
                rd_expense_ratio=round(rdr, 4) if rd_expense_ratio else None,
                debt_ratio=round(dr, 4) if debt_ratio else None,
                description=description,
                score=score
            )
            
        except Exception as e:
            return ProfitModelResult(description=f"分析失败: {e}")
    
    def analyze_all(self, income: pd.DataFrame, balance: pd.DataFrame,
                    cashflow: pd.DataFrame, stock_code: str = "",
                    stock_name: str = "") -> BusinessModelPortrait:
        """
        执行全部3维度商业模式画像分析
        """
        portrait = BusinessModelPortrait(
            stock_code=stock_code,
            stock_name=stock_name,
            industry=self.industry
        )
        
        portrait.cashflow_portrait = self.analyze_cashflow_portrait(cashflow)
        portrait.scale_effect = self.analyze_scale_effect(income)
        portrait.profit_model = self.analyze_profit_model(income, balance)
        
        return portrait
    
    def format_portrait(self, portrait: BusinessModelPortrait) -> str:
        """格式化输出商业模式画像"""
        output = f"\n📊 商业模式画像：{portrait.stock_name}({portrait.stock_code})\n"
        output += "━" * 50 + "\n"
        
        # 现金流肖像
        if portrait.cashflow_portrait:
            cp = portrait.cashflow_portrait
            output += f"🔹 现金流肖像：{cp.portrait_type.value[0]}\n"
            output += f"   方向：经营{cp.ocf_direction} 投资{cp.icf_direction} 筹资{cp.fcf_direction}\n"
            output += f"   解读：{cp.description}\n\n"
        
        # 规模效应
        if portrait.scale_effect:
            se = portrait.scale_effect
            if se.verified:
                output += f"🔹 规模效应：✅ 已验证（弹性系数={se.elasticity}）\n"
            else:
                output += f"🔹 规模效应：⚠️ {se.description}\n"
            output += f"   解读：{se.description}\n\n"
        
        # 盈利模式
        if portrait.profit_model:
            pm = portrait.profit_model
            output += f"🔹 盈利模式：{pm.model_type}\n"
            if pm.gross_margin is not None:
                output += f"   支撑数据：毛利率{pm.gross_margin:.1%}"
                if pm.sales_expense_ratio is not None:
                    output += f"，销售费用率{pm.sales_expense_ratio:.1%}"
                if pm.rd_expense_ratio is not None:
                    output += f"，研发费用率{pm.rd_expense_ratio:.1%}"
                output += "\n"
            output += f"   解读：{pm.description}\n"
        
        output += "━" * 50 + "\n"
        return output


# ================ 单元测试 ================
if __name__ == "__main__":
    print("=" * 60)
    print("BusinessModelEngine 单元测试")
    print("=" * 60)
    
    # 构造测试数据（贵州茅台风格）
    test_income = pd.DataFrame({
        '营业收入': [1000, 1100, 1200],
        '营业成本': [100, 110, 120],
        '销售费用': [30, 32, 35],
        '管理费用': [50, 52, 55],
        '研发费用': [5, 5, 5],
        '财务费用': [-10, -12, -15]
    })
    
    test_balance = pd.DataFrame({
        '资产总计': [2000, 2200, 2400],
        '负债合计': [300, 320, 340]
    })
    
    test_cashflow = pd.DataFrame({
        '经营活动产生的现金流量净额': [500, 550, 600],
        '投资活动产生的现金流量净额': [-200, -220, -250],
        '筹资活动产生的现金流量净额': [-200, -220, -250]
    })
    
    engine = BusinessModelEngine(industry="白酒")
    portrait = engine.analyze_all(test_income, test_balance, test_cashflow, "600519", "贵州茅台")
    print(engine.format_portrait(portrait))
    
    # 验证
    assert portrait.cashflow_portrait is not None, "现金流肖像分析失败"
    assert portrait.scale_effect is not None, "规模效应分析失败"
    assert portrait.profit_model is not None, "盈利模式分析失败"
    print("✅ 所有单元测试通过！")
