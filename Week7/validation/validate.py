"""Independent check of the Power BI totals.
Reads the original CSV files only. Usage: python validate.py path/to/data"""
import sys, os
import numpy as np
import pandas as pd

folder = sys.argv[1] if len(sys.argv) > 1 else "../data"
read = lambda n, **k: pd.read_csv(os.path.join(folder, n + ".csv"), **k)
sales = read("sales", parse_dates=["Date"])
products, stores = read("products"), read("stores")
inventory, calendar = read("inventory"), read("calendar")
calendar["Date"] = pd.to_datetime(calendar["Date"], format="%m/%d/%Y")
for c in ("Product_Cost", "Product_Price"):
    products[c] = products[c].str.replace("[$, ]", "", regex=True).astype(float)

print("1. DATA QUALITY")
keys = {"sales": ["Sale_ID"], "products": ["Product_ID"], "stores": ["Store_ID"],
        "inventory": ["Store_ID", "Product_ID"], "calendar": ["Date"]}
for name, key in keys.items():
    t = globals()[name]
    print(f"  {name}: rows {len(t):,}, missing {int(t.isna().sum().sum())}, duplicate keys {int(t.duplicated(key).sum())}")
for name in ("sales", "inventory"):
    t = globals()[name]
    print(f"  {name} orphans: product {(~t.Product_ID.isin(products.Product_ID)).sum()}, store {(~t.Store_ID.isin(stores.Store_ID)).sum()}")
print("  sales dates missing from calendar:", (~sales.Date.isin(calendar.Date)).sum())

s = sales.merge(products).merge(stores)
s["rev"], s["cost"] = s.Units * s.Product_Price, s.Units * s.Product_Cost
last = sales.Date.max()
recent = sales[sales.Date > last - pd.Timedelta(days=30)]
recent = recent.groupby(["Store_ID", "Product_ID"]).Units.sum().rename("u30").reset_index()
i = inventory.merge(products).merge(stores).merge(recent, how="left")
i["cover"] = i.Stock_On_Hand / (i.u30 / 30)

print("\n2. KPI VALUES: revenue | profit | margin | units | records | stock | out | low | under 7 days")
tests = {
    "01 All": (None, None), "02 Toys": ("Product_Category", "Toys"),
    "03 Electronics": ("Product_Category", "Electronics"), "04 Guadalajara": ("Store_City", "Guadalajara"),
    "05 Monterrey": ("Store_City", "Monterrey"), "06 Airport": ("Store_Location", "Airport")}
def kpi(label, a, b):
    r, c = a.rev.sum(), a.cost.sum()
    under = ((b.Stock_On_Hand > 0) & (b.cover < 7)).sum()
    print(f"  {label}\t{r:.2f} | {r-c:.2f} | {(r-c)/r:.4f} | {a.Units.sum()} | {len(a)} | {b.Stock_On_Hand.sum()} | "
          f"{(b.Stock_On_Hand == 0).sum()} | {b.Stock_On_Hand.between(1, 5).sum()} | {under}")
for label, (col, v) in tests.items():
    kpi(label, s if col is None else s[s[col] == v], i if col is None else i[i[col] == v])
both = lambda t: t[(t.Product_Category == "Toys") & (t.Store_City == "Guadalajara")]
kpi("07 Toys+Guadalajara", both(s), both(i))
kpi("08 Year 2022", s[s.Date.dt.year == 2022], i)
kpi("09 Year 2023", s[s.Date.dt.year == 2023], i)
kpi("10 Dec 2022", s[s.Date.dt.strftime("%Y-%m") == "2022-12"], i)

print("\n3. FORECAST METHODS")
d = sales.groupby("Date").Units.sum().astype(float)
methods = {"7-day average": d.shift(1).rolling(7).mean(), "Same day last week": d.shift(7),
           "Same weekday, 4-week average": sum(d.shift(7 * k) for k in (1, 2, 3, 4)) / 4}
hold = d.index > last - pd.Timedelta(days=30)
select = (d.index >= d.index[28]) & ~hold
for period, mask in (("Selection", select), ("Hold-out", hold)):
    for name, f in methods.items():
        e = (d - f)[mask]
        print(f"  {period} ({mask.sum()} days) {name}: MAE {e.abs().mean():.2f}, MAPE {(e.abs()/d[mask]).mean():.2%}, RMSE {np.sqrt((e**2).mean()):.2f}")
e = (d - methods["7-day average"]).dropna()
print(f"  All days (n={len(e)}) 7-day average: MAE {e.abs().mean():.2f}, MAPE {(e.abs()/d[e.index]).mean():.2%}, RMSE {np.sqrt((e**2).mean()):.2f}")
print("\n4. STOCK COVER")
print(f"  units per day, last 30 days {recent.u30.sum()/30:.2f}; cover {i.Stock_On_Hand.sum()/(recent.u30.sum()/30):.2f} days")
pairs = recent.merge(inventory[["Store_ID", "Product_ID"]], how="left", indicator=True)
print("  product-store pairs sold in last 30 days with no stock record:", (pairs._merge == "left_only").sum())
print("  out-of-stock records with sales in last 30 days:", ((i.Stock_On_Hand == 0) & i.u30.notna()).sum(), "of", (i.Stock_On_Hand == 0).sum())
print("  under 7 days of cover with more than 5 units:", ((i.Stock_On_Hand > 5) & (i.cover < 7)).sum())
