#!/usr/bin/env python3
"""
🔍 盖格探测器 - Typer CLI 命令行工具
价值投资财报分析：商业模式画像 → 排雷 → 脆弱性+健康度 → 竞争对手对比

用法：
  python geiger_cli.py analyze 600519              # 单只股票完整分析
  python geiger_cli.py analyze 600519 --industry 白酒  # 指定行业
  python geiger_cli.py compare 600519               # 竞争对手对比
  python geiger_cli.py compare 600519 -c 000858 000568  # 指定对比公司
  python geiger_cli.py analyze 600519 --export report.md  # 导出报告
  python geiger_cli.py batch 600519 000002 600036   # 批量分析
"""

import sys
import os
import typer
from typing import List, Optional
from datetime import datetime

import pandas as pd

# Rich 美化
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich.rule import Rule

# 导入现有引擎
try:
    from engines import (
        BusinessModelEngine,
        MineDetectionEngine,
        VulnerabilityScoringEngine,
        FinancialHealthScoringEngine,
        CompetitorComparisonEngine,
        CompetitorData,
    )
    from stock_data_fetcher import StockDataFetcher
except ImportError:
    # 尝试从当前目录导入
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from engines import (
        BusinessModelEngine,
        MineDetectionEngine,
        VulnerabilityScoringEngine,
        FinancialHealthScoringEngine,
        CompetitorComparisonEngine,
        CompetitorData,
    )
    from stock_data_fetcher import StockDataFetcher

app = typer.Typer(
    name="geiger",
    help="🔍 盖格探测器 - 价值投资财报分析工具",
    add_completion=False,
)
console = Console()

# ============ 行业识别映射 ============
INDUSTRY_MAP = {
    "600519": "白酒", "000858": "白酒", "000568": "白酒", "600809": "白酒", "002304": "白酒",
    "600036": "银行", "601166": "银行", "601398": "银行", "601939": "银行", "000001": "银行",
}


def detect_industry(stock_code: str) -> str:
    """自动识别行业"""
    return INDUSTRY_MAP.get(stock_code, "制造业")


def fetch_stock_data(stock_code: str):
    """获取股票财报数据"""
    fetcher = StockDataFetcher()
    
    with console.status(f"[bold green]正在获取 {stock_code} 财报数据..."):
        try:
            income = fetcher.fetch_income_statement(stock_code)
            balance = fetcher.fetch_balance_sheet(stock_code)
            cashflow = fetcher.fetch_cashflow_statement(stock_code)
            stock_name = fetcher.get_stock_name(stock_code) or stock_code
            return income, balance, cashflow, stock_name
        except Exception as e:
            console.print(f"[red]❌ 数据获取失败: {e}[/red]")
            return None, None, None, stock_code


# ============ analyze 命令 ============
@app.command()
def analyze(
    stock_code: str = typer.Argument(..., help="股票代码，如 600519"),
    industry: Optional[str] = typer.Option(None, "--industry", "-i", help="行业：银行/互联网/白酒/制造业"),
    export: Optional[str] = typer.Option(None, "--export", "-e", help="导出报告到Markdown文件"),
):
    """🔍 单只股票完整四层架构分析"""
    
    industry = industry or detect_industry(stock_code)
    
    # 标题
    console.print(Panel(
        f"[bold]🔍 盖格探测器 - 财报分析[/bold]\n{stock_code} | {industry}行业",
        style="blue",
        padding=(1, 2),
    ))
    
    # 获取数据
    income, balance, cashflow, stock_name = fetch_stock_data(stock_code)
    if income is None:
        raise typer.Exit(1)
    
    report_lines = []
    report_lines.append(f"# 🔍 盖格探测器 - {stock_name}({stock_code}) 财报分析\n")
    report_lines.append(f"行业：{industry} | 分析时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n---\n")
    
    # ===== Layer 0: 商业模式画像 =====
    console.print(Rule("[bold blue]Layer 0: 📊 商业模式画像[/bold blue]"))
    bm_engine = BusinessModelEngine(industry=industry)
    portrait = bm_engine.analyze_all(income, balance, cashflow, stock_code, stock_name)
    
    # 现金流肖像
    if portrait.cashflow_portrait:
        cp = portrait.cashflow_portrait
        console.print(f"  🐄 现金流肖像：{cp.portrait_type.value[0]}", style="cyan")
        console.print(f"     方向：经营{cp.ocf_direction} 投资{cp.icf_direction} 筹资{cp.fcf_direction}")
        console.print(f"     解读：{cp.description}", style="dim")
        report_lines.append(f"## Layer 0: 商业模式画像\n")
        report_lines.append(f"- 现金流肖像：{cp.portrait_type.value[0]}（经营{cp.ocf_direction} 投资{cp.icf_direction} 筹资{cp.fcf_direction}）")
        report_lines.append(f"  - 解读：{cp.description}\n")
    
    # 规模效应
    if portrait.scale_effect:
        se = portrait.scale_effect
        status = "✅ 已验证" if se.verified else "⚠️ 未验证"
        console.print(f"  📈 规模效应：{status}（弹性系数={se.elasticity}）", style="cyan")
        console.print(f"     解读：{se.description}", style="dim")
        report_lines.append(f"- 规模效应：{status}（弹性系数={se.elasticity}）")
        report_lines.append(f"  - 解读：{se.description}\n")
    
    # 盈利模式
    if portrait.profit_model:
        pm = portrait.profit_model
        console.print(f"  👑 盈利模式：{pm.model_type}", style="cyan")
        if pm.gross_margin is not None:
            console.print(f"     毛利率：{pm.gross_margin:.1%}", style="dim")
        console.print(f"     解读：{pm.description}", style="dim")
        report_lines.append(f"- 盈利模式：{pm.model_type}")
        if pm.gross_margin is not None:
            report_lines.append(f"  - 毛利率：{pm.gross_margin:.1%}")
        report_lines.append(f"  - 解读：{pm.description}\n")
    
    # ===== Layer 1: 排雷检测 =====
    console.print(Rule("[bold red]Layer 1: 🔴 排雷检测[/bold red]"))
    mine_engine = MineDetectionEngine(industry=industry)
    try:
        mine_result = mine_engine.detect(income, balance, cashflow)
        
        # 显示排雷结果
        if hasattr(mine_result, 'mines') and mine_result.mines:
            for mine in mine_result.mines:
                if mine.triggered:
                    console.print(f"  💣 {mine.rule_id} {mine.name}: [red]触发！{mine.description}[/red]")
                else:
                    console.print(f"  ✅ {mine.rule_id} {mine.name}: [green]安全[/green]")
        
        if hasattr(mine_result, 'passed') and mine_result.passed:
            console.print("\n  [bold green]✅ 排雷检测全部通过，未发现一票否决风险[/bold green]")
        elif hasattr(mine_result, 'passed') and not mine_result.passed:
            console.print("\n  [bold red]🚨 排雷检测发现风险，建议审慎投资！[/bold red]")
        
        report_lines.append(f"## Layer 1: 排雷检测\n")
        if hasattr(mine_result, 'mines') and mine_result.mines:
            for mine in mine_result.mines:
                status = "⚠️ 触发" if mine.triggered else "✅ 安全"
                report_lines.append(f"- {mine.rule_id} {mine.name}: {status}")
                if mine.triggered:
                    report_lines.append(f"  - {mine.description}")
        report_lines.append("")
    except Exception as e:
        console.print(f"  [yellow]⚠️ 排雷引擎执行异常: {e}[/yellow]")
        report_lines.append(f"## Layer 1: 排雷检测\n⚠️ 执行异常: {e}\n")
    
    # ===== Layer 2: 脆弱性 + 健康度 =====
    console.print(Rule("[bold yellow]Layer 2: 🟡 脆弱性 + 🟢 健康度[/bold yellow]"))
    
    try:
        vuln_engine = VulnerabilityScoringEngine(industry=industry)
        vuln_result = vuln_engine.score(income, balance, cashflow)
        if hasattr(vuln_result, 'total_score'):
            console.print(f"  🟡 脆弱性评分：{vuln_result.total_score:.0f}分（越低越稳健）", style="yellow")
            report_lines.append(f"## Layer 2: 评分\n\n### 脆弱性评分\n- 总分：{vuln_result.total_score:.0f}分（越低越稳健）\n")
    except Exception as e:
        console.print(f"  [yellow]⚠️ 脆弱性评分异常: {e}[/yellow]")
    
    try:
        health_engine = FinancialHealthScoringEngine(industry=industry)
        health_result = health_engine.score(income, balance, cashflow)
        if hasattr(health_result, 'total_score'):
            grade = getattr(health_result, 'grade', '?')
            console.print(f"  🟢 健康度评分：{health_result.total_score:.0f}分（{grade}级）", style="green")
            report_lines.append(f"### 健康度评分\n- 总分：{health_result.total_score:.0f}分（{grade}级）\n")
    except Exception as e:
        console.print(f"  [yellow]⚠️ 健康度评分异常: {e}[/yellow]")
    
    # 总结
    console.print(Rule("[bold]📋 分析完成[/bold]"))
    
    # 导出
    if export:
        with open(export, 'w', encoding='utf-8') as f:
            f.write('\n'.join(report_lines))
        console.print(f"\n  [green]📄 报告已导出: {export}[/green]")


# ============ compare 命令 ============
@app.command()
def compare(
    stock_code: str = typer.Argument(..., help="基准股票代码"),
    competitors: Optional[List[str]] = typer.Option(None, "--competitors", "-c", help="竞争对手代码"),
    industry: Optional[str] = typer.Option(None, "--industry", "-i", help="行业"),
):
    """🆚 竞争对手横向对比分析"""
    
    industry = industry or detect_industry(stock_code)
    
    console.print(Panel(
        f"[bold]🆚 竞争对手对比[/bold]\n基准：{stock_code} | {industry}行业",
        style="magenta",
        padding=(1, 2),
    ))
    
    comp_engine = CompetitorComparisonEngine(industry=industry)
    
    # 获取基准股票数据
    codes = [stock_code] + (competitors or [])
    
    # 如果没有指定对手，用行业默认
    if not competitors:
        default_codes = comp_engine.get_default_competitor_codes()
        codes = [stock_code] + [c for c in default_codes if c != stock_code][:4]
    
    for code in codes:
        income, balance, cashflow, name = fetch_stock_data(code)
        if income is None:
            continue
        
        # 快速分析
        bm_engine = BusinessModelEngine(industry=industry)
        mine_engine = MineDetectionEngine(industry=industry)
        
        # 提取关键数据
        comp_data = CompetitorData(
            stock_code=code,
            stock_name=name,
            industry=industry,
        )
        
        # 从财报提取指标
        try:
            if income is not None and not income.empty:
                if '营业收入' in income.columns:
                    comp_data.revenue = float(income['营业收入'].iloc[-1]) / 1e8 if pd.notna(income['营业收入'].iloc[-1]) else None
                if '净利润' in income.columns:
                    comp_data.net_profit = float(income['净利润'].iloc[-1]) / 1e8 if pd.notna(income['净利润'].iloc[-1]) else None
                if '营业成本' in income.columns and '营业收入' in income.columns:
                    rev = income['营业收入'].iloc[-1]
                    cost = income['营业成本'].iloc[-1]
                    if pd.notna(rev) and pd.notna(cost) and rev > 0:
                        comp_data.gross_margin = (rev - cost) / rev
                if '销售费用' in income.columns and '营业收入' in income.columns:
                    comp_data.revenue = float(income['营业收入'].iloc[-1]) / 1e8
                    if pd.notna(income['销售费用'].iloc[-1]) and income['营业收入'].iloc[-1] > 0:
                        comp_data.rd_expense_ratio = float(income.get('研发费用', pd.Series([0])).iloc[-1]) / float(income['营业收入'].iloc[-1]) if '研发费用' in income.columns else None
            
            if balance is not None and not balance.empty:
                if '负债合计' in balance.columns and '资产总计' in balance.columns:
                    debt = balance['负债合计'].iloc[-1]
                    assets = balance['资产总计'].iloc[-1]
                    if pd.notna(debt) and pd.notna(assets) and assets > 0:
                        comp_data.debt_ratio = float(debt) / float(assets)
        except Exception:
            pass
        
        comp_engine.add_competitor(comp_data)
    
    # 执行对比
    result = comp_engine.compare_all()
    console.print(comp_engine.format_comparison_table(result))


# ============ batch 命令 ============
@app.command()
def batch(
    stocks: List[str] = typer.Argument(..., help="股票代码列表"),
    industry: Optional[str] = typer.Option(None, "--industry", "-i", help="行业"),
):
    """📦 批量分析多只股票"""
    
    console.print(Panel(
        f"[bold]📦 批量分析[/bold]\n共 {len(stocks)} 只股票",
        style="green",
        padding=(1, 2),
    ))
    
    # 汇总表
    summary_table = Table(title="批量分析摘要", show_header=True, header_style="bold")
    summary_table.add_column("股票代码", style="cyan")
    summary_table.add_column("行业")
    summary_table.add_column("现金流肖像")
    summary_table.add_column("盈利模式")
    summary_table.add_column("排雷")
    summary_table.add_column("健康度")
    
    for code in stocks:
        ind = industry or detect_industry(code)
        income, balance, cashflow, name = fetch_stock_data(code)
        if income is None:
            summary_table.add_row(code, ind, "❌", "❌", "❌", "❌")
            continue
        
        # 快速分析
        bm_engine = BusinessModelEngine(industry=ind)
        portrait = bm_engine.analyze_all(income, balance, cashflow, code, name)
        
        portrait_str = portrait.cashflow_portrait.portrait_type.value[0] if portrait.cashflow_portrait else "?"
        model_str = portrait.profit_model.model_type if portrait.profit_model else "?"
        
        summary_table.add_row(
            f"{name}({code})",
            ind,
            portrait_str,
            model_str,
            "✅",
            "待评估",
        )
    
    console.print(summary_table)


# ============ 入口 ============
if __name__ == "__main__":
    app()
