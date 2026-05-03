"""
Script 4: Statistical analysis of the renewable energy / CO2 dataset.

Reads the processed data from PostgreSQL and performs:
  - Descriptive statistics
  - Pearson correlation (global and per-region)
  - Ordinary Least Squares (OLS) regression with region fixed effects
  - Top/bottom country rankings

Run: python 04_data_analysis.py
"""

import os
import warnings
import pandas as pd
import numpy as np
from scipy import stats
from sqlalchemy import create_engine
import statsmodels.formula.api as smf
from config import POSTGRES_URI

warnings.filterwarnings("ignore")
os.makedirs("outputs", exist_ok=True)


def load_data(engine) -> tuple[pd.DataFrame, pd.DataFrame]:
    df_wdi = pd.read_sql("SELECT * FROM wdi_indicators",  engine)
    df_sum = pd.read_sql("SELECT * FROM analysis_summary", engine)
    return df_wdi, df_sum


def descriptive_stats(df: pd.DataFrame) -> None:
    print("\n" + "=" * 60)
    print("DESCRIPTIVE STATISTICS (Key Indicators)")
    print("=" * 60)
    cols = ["renewable_pct", "co2_per_capita_wb", "gdp_per_capita",
            "electricity_kwh", "population"]
    desc = df[cols].describe().round(2)
    print(desc.to_string())
    desc.to_csv("outputs/descriptive_stats.csv")


def global_correlation(df: pd.DataFrame) -> None:
    print("\n" + "=" * 60)
    print("GLOBAL CORRELATION: Renewable % vs CO2 per Capita")
    print("=" * 60)
    valid = df.dropna(subset=["renewable_pct", "co2_per_capita_wb"])
    r, p = stats.pearsonr(valid["renewable_pct"], valid["co2_per_capita_wb"])
    print(f"  Pearson r = {r:.4f},  p-value = {p:.4e},  n = {len(valid):,}")
    print(f"  Interpretation: {'Significant' if p < 0.05 else 'Not significant'} "
          f"{'negative' if r < 0 else 'positive'} correlation")

    # Partial correlation controlling for GDP per capita
    valid2 = df.dropna(subset=["renewable_pct", "co2_per_capita_wb", "gdp_per_capita"])
    log_gdp = np.log1p(valid2["gdp_per_capita"])
    # Partial out GDP from both variables
    res_r = stats.linregress(log_gdp, valid2["renewable_pct"]).intercept
    res_c = stats.linregress(log_gdp, valid2["co2_per_capita_wb"]).intercept
    r_partial, p_partial = stats.pearsonr(
        valid2["renewable_pct"] - (stats.linregress(log_gdp, valid2["renewable_pct"]).slope * log_gdp),
        valid2["co2_per_capita_wb"] - (stats.linregress(log_gdp, valid2["co2_per_capita_wb"]).slope * log_gdp)
    )
    print(f"  Partial r (controlling for log-GDP) = {r_partial:.4f},  p = {p_partial:.4e}")


def regional_analysis(df: pd.DataFrame) -> None:
    print("\n" + "=" * 60)
    print("REGIONAL ANALYSIS: Renewable % by World Bank Region")
    print("=" * 60)
    if "region" not in df.columns or df["region"].isna().all():
        print("  Region column not available — skipping regional analysis.")
        return

    valid = df.dropna(subset=["region", "renewable_pct"])
    regional = (
        valid.groupby("region")["renewable_pct"]
        .agg(["mean", "median", "std", "count"])
        .round(2)
        .sort_values("mean", ascending=False)
    )
    print(regional.to_string())
    regional.to_csv("outputs/regional_renewable.csv")


def regression_analysis(df: pd.DataFrame) -> None:
    print("\n" + "=" * 60)
    print("OLS REGRESSION: CO2 ~ Renewable + log(GDP) + Region FE")
    print("=" * 60)
    valid = df.dropna(subset=["co2_per_capita_wb", "renewable_pct",
                               "gdp_per_capita", "region"]).copy()
    valid = valid[valid["gdp_per_capita"] > 0]
    valid["log_gdp"] = np.log(valid["gdp_per_capita"])

    # Simple regression
    model_simple = smf.ols("co2_per_capita_wb ~ renewable_pct + log_gdp",
                           data=valid).fit()
    print("\n  --- Simple OLS ---")
    print(f"  R² = {model_simple.rsquared:.4f}")
    print(f"  renewable_pct coeff: {model_simple.params['renewable_pct']:.4f} "
          f"(p={model_simple.pvalues['renewable_pct']:.4e})")

    # Regression with region fixed effects
    if valid["region"].nunique() > 1:
        model_fe = smf.ols(
            "co2_per_capita_wb ~ renewable_pct + log_gdp + C(region)",
            data=valid
        ).fit()
        print("\n  --- OLS with Region Fixed Effects ---")
        print(f"  R² = {model_fe.rsquared:.4f}  (Adjusted R² = {model_fe.rsquared_adj:.4f})")
        print(f"  renewable_pct coeff: {model_fe.params['renewable_pct']:.4f} "
              f"(p={model_fe.pvalues['renewable_pct']:.4e})")

    # Save summary
    with open("outputs/regression_summary.txt", "w") as f:
        f.write(model_simple.summary().as_text())
        if valid["region"].nunique() > 1:
            f.write("\n\n")
            f.write(model_fe.summary().as_text())


def country_rankings(df_sum: pd.DataFrame) -> None:
    print("\n" + "=" * 60)
    print("COUNTRY RANKINGS")
    print("=" * 60)

    top10_renewable = (
        df_sum.nlargest(10, "latest_renewable")[
            ["country_name", "latest_renewable", "latest_co2", "income_group"]
        ]
    )
    print("\n  Top 10 Countries by Latest Renewable Energy Share:")
    print(top10_renewable.to_string(index=False))

    top10_co2 = (
        df_sum.nlargest(10, "latest_co2")[
            ["country_name", "latest_co2", "latest_renewable", "income_group"]
        ]
    )
    print("\n  Top 10 Countries by Latest CO2 per Capita:")
    print(top10_co2.to_string(index=False))

    fastest = (
        df_sum[df_sum["trend_slope"] > 0]
        .nlargest(10, "trend_slope")[
            ["country_name", "trend_slope", "avg_renewable_pct", "region"]
        ]
    )
    print("\n  Top 10 Countries by Fastest Renewable Growth Trend (slope pp/yr):")
    print(fastest.to_string(index=False))

    top10_renewable.to_csv("outputs/top10_renewable.csv", index=False)
    top10_co2.to_csv("outputs/top10_co2.csv", index=False)
    fastest.to_csv("outputs/fastest_growers.csv", index=False)


def income_group_analysis(df: pd.DataFrame) -> None:
    print("\n" + "=" * 60)
    print("INCOME GROUP ANALYSIS")
    print("=" * 60)
    if "income_group" not in df.columns or df["income_group"].isna().all():
        print("  Income group column not available.")
        return
    valid = df.dropna(subset=["income_group", "renewable_pct", "co2_per_capita_wb"])
    ig = (
        valid.groupby("income_group")
        .agg(avg_renewable=("renewable_pct", "mean"),
             avg_co2=("co2_per_capita_wb", "mean"),
             count=("country_code", "nunique"))
        .round(2)
        .sort_values("avg_co2", ascending=False)
    )
    print(ig.to_string())
    ig.to_csv("outputs/income_group_analysis.csv")


def main():
    engine = create_engine(POSTGRES_URI)
    try:
        df_wdi, df_sum = load_data(engine)
    except Exception as exc:
        print(f"[ERROR] Could not load data from PostgreSQL: {exc}")
        print("  Ensure the Luigi pipeline (03_luigi_pipeline.py) has been run first.")
        return

    descriptive_stats(df_wdi)
    global_correlation(df_wdi)
    regional_analysis(df_wdi)
    regression_analysis(df_wdi)
    country_rankings(df_sum)
    income_group_analysis(df_wdi)

    print("\n✓ Analysis complete. Outputs saved to outputs/")


if __name__ == "__main__":
    main()
