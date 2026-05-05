import akshare as ak
import pandas as pd

code = "600519"
income = ak.stock_financial_report_sina(stock=code, symbol="利润表")
print("利润表列名：")
print(income.columns.tolist())
print("\n前2行：")
print(income.head(2))
