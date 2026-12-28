"""Indicators report: reads the quarterly indicators table and prints a short summary.

The last RESULT line is a fingerprint of the report text. Two images that print the
same RESULT line produce the same report.
"""
import hashlib
import os

import pandas as pd

df = pd.read_csv("data/indicators.csv")
by = df.groupby("country")

lines = []
lines.append(f"Indicators report: {len(df)} rows, {df.country.nunique()} countries, "
             f"{df.year.min()}-{df.year.max()}")
growth = by.gdp_growth.mean().round(3).sort_values(ascending=False)
lines.append("Top 5 countries by mean quarterly GDP growth (%):")
for country, value in growth.head(5).items():
    lines.append(f"  {country}  {value:7.3f}")
vol = by.gdp_growth.std().round(3).sort_values(ascending=False)
lines.append("Most volatile growth (std dev, %):")
for country, value in vol.head(3).items():
    lines.append(f"  {country}  {value:7.3f}")
worst = df.loc[df.groupby("country").gdp_growth.idxmin()].sort_values("gdp_growth").head(3)
lines.append("Worst single quarters:")
for _, r in worst.iterrows():
    lines.append(f"  {r.country}  {int(r.year)}Q{int(r.quarter)}  {r.gdp_growth:6.2f}")
corr = df.inflation.corr(df.unemployment)
lines.append(f"Correlation inflation vs unemployment: {corr:.3f}")

report = "\n".join(lines)
print(report)
print("RESULT sha256=" + hashlib.sha256(report.encode()).hexdigest()[:16])
print(f"(ran as uid={os.getuid()}; not part of RESULT)")
