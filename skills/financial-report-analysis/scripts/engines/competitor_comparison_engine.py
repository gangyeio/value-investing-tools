#!/usr/bin/env python3
"""
竞争对手对比引擎（Layer 3）
在健康度评分之后执行，提供同行业横向对比
7个对比维度 + 透明化综合排名
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field


@dataclass
class CompetitorData:
    """单个竞争对手数据"""
    stock_code: str
    stock_name: str
    industry: str = ""
    
    # 规模
    market_cap: Optional[float] = None      # 市值(亿)
    revenue: Optional[float] = None          # 营收(亿)
    net_profit: Optional[float] = None       # 净利润(亿)
    
    # 盈利能力
    gross_margin: Optional[float] = None     # 毛利率
    net_margin: Optional[float] = None       # 净利率
    roe: Optional[float] = None              # ROE
    
    # 增长速度
    revenue_growth: Optional[float] = None   # 营收增速
    profit_growth: Optional[float] = None    # 净利润增速
    
    # 运营效率
    inventory_turnover: Optional[float] = None   # 存货周转率
    receivable_turnover: Optional[float] = None  # 应收账款周转率
    
    # 研发投入
    rd_expense_ratio: Optional[float] = None  # 研发费用率
    
    # 财务健康度
    debt_ratio: Optional[float] = None        # 资产负债率
    ocf_profit_ratio: Optional[float] = None  # 经营现金流/净利润
    
    # 估值
    pe_ttm: Optional[float] = None            # PE(TTM)
    pb: Optional[float] = None                # PB
    
    # 排雷得分
    mine_score: Optional[float] = None        # 排雷得分(0-100)
    health_grade: Optional[str] = None        # 健康度评级(A/B/C/D)


@dataclass
class ComparisonResult:
    """对比结果"""
    industry: str
    competitors: List[CompetitorData]
    dimension_rankings: Dict[str, List[Tuple[str, float]]] = field(default_factory=dict)
    overall_ranking: List[Tuple[str, float]] = field(default_factory=list)


# 行业默认竞争对手列表
DEFAULT_COMPETITORS = {
    '白酒': ['600519', '000858', '000568', '600809', '002304'],  # 茅台、五粮液、泸州老窖、汾酒、洋河
    '银行': ['600036', '601166', '601398', '601939', '000001'],  # 招商、兴业、工行、建行、平安
    '互联网': ['00700', '09988', '09888', '03690', '09618'],     # 腾讯、阿里、百度、美团、京东
    '房地产': ['000002', '001979', '600048', '001914', '600340'],  # 万科、招商蛇口、保利、招商积余、华夏幸福
}


class CompetitorComparisonEngine:
    """
    竞争对手对比引擎（Layer 3）
    
    在健康度评分之后执行，提供同行业3-5家公司的横向对比。
    综合排名算法透明化，标注"排名仅供参考"。
    """
    
    def __init__(self, industry: str = "制造业"):
        self.industry = industry
        self.competitors: List[CompetitorData] = []
    
    def add_competitor(self, data: CompetitorData):
        """添加竞争对手数据"""
        self.competitors.append(data)
    
    def get_default_competitor_codes(self) -> List[str]:
        """获取行业默认竞争对手代码列表"""
        for key, codes in DEFAULT_COMPETITORS.items():
            if key in self.industry:
                return codes
        return []
    
    def _rank_dimension(self, dimension: str, higher_is_better: bool = True) -> List[Tuple[str, float]]:
        """
        对单个维度进行排名
        
        Returns:
            [(stock_name, score)] 按排名排序
        """
        values = []
        for c in self.competitors:
            val = getattr(c, dimension, None)
            if val is not None and not (isinstance(val, float) and np.isnan(val)):
                values.append((c.stock_name, val))
        
        if not values:
            return []
        
        # 排序
        values.sort(key=lambda x: x[1], reverse=higher_is_better)
        
        # 计算得分：排名1得100分，排名N得100/N分
        n = len(values)
        ranked = []
        for i, (name, val) in enumerate(values):
            rank_score = (n - i) / n * 100
            ranked.append((name, round(rank_score, 1)))
        
        return ranked
    
    def compare_all(self) -> ComparisonResult:
        """
        执行全部7维度对比
        
        Returns:
            ComparisonResult 包含各维度排名和综合排名
        """
        result = ComparisonResult(
            industry=self.industry,
            competitors=self.competitors
        )
        
        # 7个维度的排名（维度名, 字段名, 越高越好）
        dimensions = [
            ("盈利能力", "roe", True),
            ("增长速度", "revenue_growth", True),
            ("运营效率", "receivable_turnover", True),
            ("研发投入", "rd_expense_ratio", True),
            ("财务健康", "ocf_profit_ratio", True),
            ("估值吸引力", "pe_ttm", False),  # PE越低越好
            ("规模", "revenue", True),
        ]
        
        # 各维度排名
        for dim_name, field_name, higher_better in dimensions:
            ranking = self._rank_dimension(field_name, higher_is_better=higher_better)
            result.dimension_rankings[dim_name] = ranking
        
        # 综合排名：7个维度等权重
        overall_scores: Dict[str, List[float]] = {}
        for c in self.competitors:
            overall_scores[c.stock_name] = []
        
        for dim_name, ranking in result.dimension_rankings.items():
            for name, score in ranking:
                if name in overall_scores:
                    overall_scores[name].append(score)
        
        # 计算综合得分
        final_ranking = []
        for name, scores in overall_scores.items():
            if scores:
                avg_score = sum(scores) / len(scores)
                final_ranking.append((name, round(avg_score, 1)))
        
        final_ranking.sort(key=lambda x: x[1], reverse=True)
        result.overall_ranking = final_ranking
        
        return result
    
    def format_comparison_table(self, result: ComparisonResult) -> str:
        """
        格式化输出对比表
        """
        if not result.competitors:
            return "⚠️ 无竞争对手数据"
        
        output = f"\n🆚 行业横向对比：{result.industry}\n"
        output += "━" * 60 + "\n"
        
        # 表头
        names = [c.stock_name for c in result.competitors]
        header = f"{'指标':<16}" + "".join(f"{n:<12}" for n in names)
        output += header + "\n"
        output += "─" * 60 + "\n"
        
        # 规模
        output += self._format_row("市值(亿)", [(c.stock_name, c.market_cap) for c in result.competitors], "{:.0f}")
        output += self._format_row("营收(亿)", [(c.stock_name, c.revenue) for c in result.competitors], "{:.0f}")
        output += self._format_row("净利润(亿)", [(c.stock_name, c.net_profit) for c in result.competitors], "{:.0f}")
        
        # 盈利能力
        output += self._format_row("毛利率", [(c.stock_name, c.gross_margin) for c in result.competitors], "{:.1%}")
        output += self._format_row("净利率", [(c.stock_name, c.net_margin) for c in result.competitors], "{:.1%}")
        output += self._format_row("ROE", [(c.stock_name, c.roe) for c in result.competitors], "{:.1%}")
        
        # 增长
        output += self._format_row("营收增速", [(c.stock_name, c.revenue_growth) for c in result.competitors], "{:.1%}")
        output += self._format_row("净利润增速", [(c.stock_name, c.profit_growth) for c in result.competitors], "{:.1%}")
        
        # 健康度
        output += self._format_row("负债率", [(c.stock_name, c.debt_ratio) for c in result.competitors], "{:.1%}")
        output += self._format_row("排雷得分", [(c.stock_name, c.mine_score) for c in result.competitors], "{:.0f}")
        output += self._format_row("健康度评级", [(c.stock_name, c.health_grade) for c in result.competitors], "{}")
        
        # 估值
        output += self._format_row("PE(TTM)", [(c.stock_name, c.pe_ttm) for c in result.competitors], "{:.1f}")
        
        output += "─" * 60 + "\n"
        
        # 综合排名
        if result.overall_ranking:
            output += "🏆 综合排名："
            for i, (name, score) in enumerate(result.overall_ranking, 1):
                output += f"{i}.{name}({score}分)  "
            output += "\n"
            output += "⚠️ 排名仅供参考，投资决策请结合定性分析\n"
        
        output += "━" * 60 + "\n"
        return output
    
    def _format_row(self, label: str, values: List[Tuple[str, Optional[float]]], fmt: str) -> str:
        """格式化一行数据"""
        row = f"{label:<16}"
        for name, val in values:
            if val is not None and not (isinstance(val, float) and np.isnan(val)):
                if fmt == "{}":
                    row += f"{str(val):<12}"
                else:
                    row += f"{fmt.format(val):<12}"
            else:
                row += f"{'N/A':<12}"
        return row + "\n"


# ================ 单元测试 ================
if __name__ == "__main__":
    print("=" * 60)
    print("CompetitorComparisonEngine 单元测试")
    print("=" * 60)
    
    engine = CompetitorComparisonEngine(industry="白酒")
    
    # 构造测试数据
    engine.add_competitor(CompetitorData(
        stock_code="600519", stock_name="贵州茅台",
        revenue=1200, net_profit=600, gross_margin=0.915, net_margin=0.519,
        roe=0.313, revenue_growth=0.15, profit_growth=0.18,
        debt_ratio=0.143, ocf_profit_ratio=1.2, pe_ttm=25.0,
        mine_score=95, health_grade="A"
    ))
    
    engine.add_competitor(CompetitorData(
        stock_code="000858", stock_name="五粮液",
        revenue=700, net_profit=250, gross_margin=0.753, net_margin=0.358,
        roe=0.245, revenue_growth=0.12, profit_growth=0.15,
        debt_ratio=0.25, ocf_profit_ratio=1.1, pe_ttm=20.0,
        mine_score=88, health_grade="A"
    ))
    
    engine.add_competitor(CompetitorData(
        stock_code="000568", stock_name="泸州老窖",
        revenue=300, net_profit=130, gross_margin=0.862, net_margin=0.452,
        roe=0.287, revenue_growth=0.20, profit_growth=0.22,
        debt_ratio=0.30, ocf_profit_ratio=1.05, pe_ttm=18.0,
        mine_score=92, health_grade="A"
    ))
    
    # 执行对比
    result = engine.compare_all()
    print(engine.format_comparison_table(result))
    
    # 验证
    assert len(result.competitors) == 3, "竞争对手数量错误"
    assert len(result.overall_ranking) == 3, "综合排名数量错误"
    print("✅ 所有单元测试通过！")
