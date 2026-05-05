import akshare as ak

# 查看贵州茅台现金流量表的实际列名
cf = ak.stock_financial_report_sina(stock="600519", symbol="现金流量表")
print("现金流量表列名:")
for col in cf.columns:
    print(f"  - {col}")
