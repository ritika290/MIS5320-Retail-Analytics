"""Reproduce the numerical checks in the scenario-based usability walkthrough.
Usage: python scenario_validation.py /path/to/Artefact/data
No Power BI session or human respondents are simulated by this script.
"""
import sys
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
import pandas as pd
import numpy as np

folder = Path(sys.argv[1])
sales = pd.read_csv(folder / 'sales.csv', parse_dates=['Date'])
products = pd.read_csv(folder / 'products.csv')
stores = pd.read_csv(folder / 'stores.csv')
inventory = pd.read_csv(folder / 'inventory.csv')
for c in ('Product_Price','Product_Cost'):
    products[c] = products[c].str.replace(r'[$, ]','',regex=True).astype(float)
sales_joined = sales.merge(products, on='Product_ID', validate='many_to_one').merge(stores, on='Store_ID', validate='many_to_one')
sales_joined['Revenue'] = sales_joined['Units'] * sales_joined['Product_Price']
sales_joined['Profit'] = sales_joined['Units'] * (sales_joined['Product_Price'] - sales_joined['Product_Cost'])
print('Scenario-based numerical verification (source CSVs)')
r = sales_joined.Revenue.sum()
p = sales_joined.Profit.sum()
print(f'T1 total: revenue ${r:,.2f}; profit ${p:,.2f}; margin {p/r:.2%}')
toys = sales_joined[sales_joined.Product_Category.eq('Toys')]
print(f'T2 Toys revenue: ${toys.Revenue.sum():,.2f}')
ranked = sales_joined.groupby('Product_Name')[['Revenue','Profit']].sum().sort_values('Revenue',ascending=False)
top = ranked.iloc[0]
print(f'T3 top product: {ranked.index[0]}; revenue ${top.Revenue:,.2f}; profit ${top.Profit:,.2f}; margin {top.Profit/top.Revenue:.2%}')
stock = inventory.merge(products,on='Product_ID',validate='many_to_one').merge(stores,on='Store_ID',validate='many_to_one')
monterrey = stock[stock.Store_City.eq('Monterrey')]
print(f'T4 Monterrey: stock {monterrey.Stock_On_Hand.sum():,}; out of stock {monterrey.Stock_On_Hand.eq(0).sum()}; low stock {monterrey.Stock_On_Hand.between(1,5).sum()}')
daily = sales.groupby('Date').Units.sum().astype(float)
last = daily.index.max()
future = pd.Timestamp('2023-10-07')
dates = [future - pd.Timedelta(days=7*k) for k in range(1,5)]
units = daily.loc[dates]
print('T5 four same-weekday observations: '+', '.join(f'{d:%Y-%m-%d}: {v:,.0f}' for d,v in units.items()))
avg = units.mean()
print(f'T5 forecast: {avg:,.2f}; displayed {Decimal(str(avg)).quantize(Decimal("1"),rounding=ROUND_HALF_UP):,}')
models = {'Seven-day average':daily.shift(1).rolling(7).mean(),
          'Same day last week':daily.shift(7),
          'Same weekday, four-week average':sum(daily.shift(7*k) for k in (1,2,3,4))/4}
hold = daily.index > last - pd.Timedelta(days=30)
for name,pred in models.items():
    err = (daily-pred)[hold]
    print(f'T6 {name}: MAE {err.abs().mean():.2f}; MAPE {(err.abs()/daily[hold]).mean():.2%}; RMSE {np.sqrt((err**2).mean()):.2f}')
print(f'R1 top product vs chain margin: {top.Profit/top.Revenue:.2%} vs {p/r:.2%}')
recent = sales[sales.Date.gt(last-pd.Timedelta(days=30))].groupby(['Store_ID','Product_ID']).Units.sum().rename('Units30').reset_index()
pairs = monterrey.merge(recent,on=['Store_ID','Product_ID'],how='left')
pairs['CoverDays']=pairs.Stock_On_Hand/(pairs.Units30/30)
print(f'R2 Monterrey positive-stock pairs with <7 days cover: {((pairs.Stock_On_Hand>0)&(pairs.CoverDays<7)).sum()}')
print(f'R2 Monterrey low-stock pairs also under 7 days: {(pairs.Stock_On_Hand.between(1,5)&(pairs.CoverDays<7)).sum()}')
for _,row in pairs[pairs.Product_Name.eq('Playfoam')].sort_values('Store_Name').iterrows():
    st = 'Out of stock' if row.Stock_On_Hand==0 else ('Low stock' if row.Stock_On_Hand<=5 else ('Under 7 days' if pd.notna(row.CoverDays) and row.CoverDays<7 else 'OK'))
    print(f'R2 Playfoam {row.Store_Name}: {int(row.Stock_On_Hand)} stock; {row.CoverDays:.1f} cover days; {st}')
print('R3 forecast scope: next seven days computed from chain-wide daily totals, not the city/category filters.')
for day in pd.date_range(last+pd.Timedelta(days=1),periods=7):
    fc=daily.loc[[day-pd.Timedelta(days=7*k) for k in range(1,5)]].mean()
    print(f'R3 {day:%Y-%m-%d} {day:%A}: {fc:,.2f} units; displayed {Decimal(str(fc)).quantize(Decimal("1"),rounding=ROUND_HALF_UP):,}')
