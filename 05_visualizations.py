"""
Script 5: Generate all static visualisations (matplotlib / seaborn / plotly).

Produces the following figures:
  Fig 1 — Global average renewable energy share trend (2000–2022)
  Fig 2 — CO2 per capita trend for top 10 emitters
  Fig 3 — Scatter: Renewable % vs CO2 per capita (colour = income group)
  Fig 4 — Bar chart: Top 15 countries by latest renewable energy share
  Fig 5 — Box plot: Renewable energy share by World Bank region
  Fig 6 — Heatmap: Correlation matrix of key indicators
  Fig 7 — Line: Renewable energy share for selected country case studies
  Fig 8 — Choropleth: CO2 per capita by country (latest year)
  Fig 9 — Bubble chart: GDP per capita vs Renewable %, sized by population

Run: python 05_visualizations.py
"""

import os
import warnings
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.cm as cm
import seaborn as sns
import plotly.express as px
import plotly.graph_objects as go
from sqlalchemy import create_engine
from config import POSTGRES_URI

warnings.filterwarnings("ignore")
os.makedirs("outputs/figures", exist_ok=True)
sns.set_theme(style="whitegrid", palette="muted")

PALETTE = {
    "High income":         "#2196F3",
    "Upper middle income": "#4CAF50",
    "Lower middle income": "#FF9800",
    "Low income":          "#F44336",
}


def load_data(engine):
    df_wdi = pd.read_sql("SELECT * FROM wdi_indicators",  engine)
    df_sum = pd.read_sql("SELECT * FROM analysis_summary", engine)
    return df_wdi, df_sum


# ── Figure 1: Global Renewable Trend ─────────────────────────────────────────
def fig1_global_renewable_trend(df: pd.DataFrame) -> None:
    yearly = (
        df.dropna(subset=["renewable_pct"])
        .groupby("year")["renewable_pct"]
        .agg(["mean", "std"])
        .reset_index()
    )
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(yearly["year"], yearly["mean"], color="#2e86ab", lw=2.5,
            marker="o", markersize=4, label="Global Average")
    ax.fill_between(yearly["year"],
                    yearly["mean"] - yearly["std"],
                    yearly["mean"] + yearly["std"],
                    alpha=0.2, color="#2e86ab", label="±1 Std Dev")
    ax.set_title("Global Average Renewable Energy Share (2000–2022)", fontsize=14)
    ax.set_xlabel("Year")
    ax.set_ylabel("Renewable Energy (% of Total Final Energy)")
    ax.legend()
    plt.tight_layout()
    plt.savefig("outputs/figures/fig1_global_renewable_trend.png", dpi=150)
    plt.close()
    print("  Fig 1 saved.")


# ── Figure 2: CO2 Trend for Top Emitters ─────────────────────────────────────
def fig2_top_emitters_co2_trend(df: pd.DataFrame) -> None:
    # Identify top 8 emitters by latest average
    top_emitters = (
        df.dropna(subset=["co2_per_capita_wb"])
        .groupby("country_code")["co2_per_capita_wb"].mean()
        .nlargest(8).index.tolist()
    )
    subset = df[df["country_code"].isin(top_emitters)].dropna(subset=["co2_per_capita_wb"])

    fig, ax = plt.subplots(figsize=(12, 6))
    for code, grp in subset.groupby("country_code"):
        grp = grp.sort_values("year")
        label = grp["country_name"].iloc[0] if "country_name" in grp.columns else code
        ax.plot(grp["year"], grp["co2_per_capita_wb"], lw=2, label=label, marker="o", markersize=3)

    ax.set_title("CO₂ Emissions per Capita: Top 8 Emitter Countries (2000–2022)", fontsize=13)
    ax.set_xlabel("Year")
    ax.set_ylabel("CO₂ Emissions (metric tons per capita)")
    ax.legend(loc="upper right", fontsize=8)
    plt.tight_layout()
    plt.savefig("outputs/figures/fig2_top_emitters_co2.png", dpi=150)
    plt.close()
    print("  Fig 2 saved.")


# ── Figure 3: Scatter Renewable vs CO2 ───────────────────────────────────────
def fig3_scatter_renewable_co2(df: pd.DataFrame) -> None:
    valid = df.dropna(subset=["renewable_pct", "co2_per_capita_wb", "income_group"])
    # Use latest year per country
    latest = valid.sort_values("year").groupby("country_code").last().reset_index()

    fig, ax = plt.subplots(figsize=(10, 6))
    for ig, colour in PALETTE.items():
        sub = latest[latest["income_group"] == ig]
        if sub.empty:
            continue
        ax.scatter(sub["renewable_pct"], sub["co2_per_capita_wb"],
                   color=colour, alpha=0.7, s=50, label=ig)

    # Regression line
    from numpy.polynomial.polynomial import polyfit
    x = latest["renewable_pct"].dropna()
    y = latest.loc[x.index, "co2_per_capita_wb"].dropna()
    idx = x.index.intersection(y.index)
    m, b = np.polyfit(x.loc[idx], y.loc[idx], 1)
    xline = np.linspace(x.min(), x.max(), 200)
    ax.plot(xline, m * xline + b, "k--", lw=1.5, label=f"OLS fit (slope={m:.2f})")

    ax.set_title("Renewable Energy Share vs CO₂ per Capita (Latest Year, by Income Group)",
                 fontsize=12)
    ax.set_xlabel("Renewable Energy (% of Total Final Energy)")
    ax.set_ylabel("CO₂ per Capita (metric tons)")
    ax.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig("outputs/figures/fig3_scatter_renewable_co2.png", dpi=150)
    plt.close()
    print("  Fig 3 saved.")


# ── Figure 4: Top 15 Countries by Renewable Share ────────────────────────────
def fig4_top15_renewable_bar(df: pd.DataFrame) -> None:
    latest = (
        df.dropna(subset=["renewable_pct"])
        .sort_values("year")
        .groupby("country_code")
        .last()
        .reset_index()
        .nlargest(15, "renewable_pct")
    )
    fig, ax = plt.subplots(figsize=(11, 6))
    colours = cm.YlGn(np.linspace(0.4, 0.9, len(latest)))
    bars = ax.barh(latest["country_name"] if "country_name" in latest.columns
                   else latest["country_code"],
                   latest["renewable_pct"], color=colours)
    ax.set_xlabel("Renewable Energy (% of Total Final Energy)")
    ax.set_title("Top 15 Countries by Renewable Energy Share (Latest Year)", fontsize=13)
    ax.invert_yaxis()
    for bar, val in zip(bars, latest["renewable_pct"]):
        ax.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height() / 2,
                f"{val:.1f}%", va="center", fontsize=9)
    plt.tight_layout()
    plt.savefig("outputs/figures/fig4_top15_renewable_bar.png", dpi=150)
    plt.close()
    print("  Fig 4 saved.")


# ── Figure 5: Box Plot by Region ──────────────────────────────────────────────
def fig5_boxplot_by_region(df: pd.DataFrame) -> None:
    valid = df.dropna(subset=["region", "renewable_pct"])
    order = (valid.groupby("region")["renewable_pct"].median()
             .sort_values(ascending=False).index.tolist())

    fig, ax = plt.subplots(figsize=(13, 6))
    sns.boxplot(data=valid, x="region", y="renewable_pct",
                order=order, palette="Set2", ax=ax)
    ax.set_xticklabels(ax.get_xticklabels(), rotation=30, ha="right", fontsize=9)
    ax.set_title("Distribution of Renewable Energy Share by World Bank Region (2000–2022)",
                 fontsize=13)
    ax.set_xlabel("")
    ax.set_ylabel("Renewable Energy (%)")
    plt.tight_layout()
    plt.savefig("outputs/figures/fig5_boxplot_region.png", dpi=150)
    plt.close()
    print("  Fig 5 saved.")


# ── Figure 6: Correlation Heatmap ────────────────────────────────────────────
def fig6_correlation_heatmap(df: pd.DataFrame) -> None:
    cols = ["renewable_pct", "co2_per_capita_wb", "gdp_per_capita",
            "electricity_kwh", "co2_total_owid", "renewables_share_owid"]
    available = [c for c in cols if c in df.columns]
    corr = df[available].corr().round(2)

    fig, ax = plt.subplots(figsize=(9, 7))
    mask = np.triu(np.ones_like(corr, dtype=bool))
    sns.heatmap(corr, mask=mask, annot=True, fmt=".2f", cmap="RdBu_r",
                vmin=-1, vmax=1, ax=ax, linewidths=0.5,
                cbar_kws={"shrink": 0.8})
    ax.set_title("Correlation Matrix of Key Energy and Emissions Indicators", fontsize=13)
    plt.tight_layout()
    plt.savefig("outputs/figures/fig6_correlation_heatmap.png", dpi=150)
    plt.close()
    print("  Fig 6 saved.")


# ── Figure 7: Country Case Studies ───────────────────────────────────────────
def fig7_case_study_trends(df: pd.DataFrame) -> None:
    case_countries = ["DEU", "DNK", "CHN", "USA", "IND", "URY", "NGA", "ISL"]
    subset = df[df["country_code"].isin(case_countries)].dropna(subset=["renewable_pct"])

    fig, ax = plt.subplots(figsize=(12, 6))
    for code, grp in subset.groupby("country_code"):
        grp = grp.sort_values("year")
        label = grp["country_name"].iloc[0] if "country_name" in grp.columns else code
        ax.plot(grp["year"], grp["renewable_pct"], lw=2, marker="s",
                markersize=3, label=label)

    ax.set_title("Renewable Energy Transition: Country Case Studies (2000–2022)", fontsize=13)
    ax.set_xlabel("Year")
    ax.set_ylabel("Renewable Energy (% of Total Final Energy)")
    ax.legend(fontsize=8, loc="upper left")
    plt.tight_layout()
    plt.savefig("outputs/figures/fig7_case_study_trends.png", dpi=150)
    plt.close()
    print("  Fig 7 saved.")


# ── Figure 8: Choropleth — CO2 per Capita ────────────────────────────────────
def fig8_choropleth_co2(df: pd.DataFrame) -> None:
    latest = (
        df.dropna(subset=["co2_per_capita_wb"])
        .sort_values("year")
        .groupby("country_code")
        .last()
        .reset_index()
    )
    fig = px.choropleth(
        latest,
        locations="country_code",
        color="co2_per_capita_wb",
        hover_name="country_name" if "country_name" in latest.columns else "country_code",
        hover_data={"renewable_pct": ":.1f", "gdp_per_capita": ":,.0f"},
        color_continuous_scale="YlOrRd",
        range_color=[0, 25],
        title="CO₂ Emissions per Capita by Country (Latest Available Year)",
        labels={"co2_per_capita_wb": "CO₂ per Capita (t)"},
    )
    fig.update_layout(width=1000, height=550)
    fig.write_html("outputs/figures/fig8_choropleth_co2.html")
    fig.write_image("outputs/figures/fig8_choropleth_co2.png", scale=1.5)
    print("  Fig 8 saved.")


# ── Figure 9: Bubble Chart GDP vs Renewable ───────────────────────────────────
def fig9_bubble_gdp_renewable(df: pd.DataFrame) -> None:
    latest = (
        df.dropna(subset=["gdp_per_capita", "renewable_pct", "population"])
        .sort_values("year")
        .groupby("country_code")
        .last()
        .reset_index()
    )
    fig = px.scatter(
        latest,
        x="gdp_per_capita",
        y="renewable_pct",
        size="population",
        color="income_group" if "income_group" in latest.columns else "region",
        hover_name="country_name" if "country_name" in latest.columns else "country_code",
        log_x=True,
        size_max=60,
        title="GDP per Capita vs Renewable Energy Share (bubble size = population)",
        labels={
            "gdp_per_capita": "GDP per Capita (USD, log scale)",
            "renewable_pct":  "Renewable Energy (%)",
        },
    )
    fig.write_html("outputs/figures/fig9_bubble_gdp_renewable.html")
    fig.write_image("outputs/figures/fig9_bubble_gdp_renewable.png", scale=1.5)
    print("  Fig 9 saved.")


def main():
    engine = create_engine(POSTGRES_URI)
    try:
        df_wdi, df_sum = load_data(engine)
    except Exception as exc:
        print(f"[ERROR] {exc}\n  Run the Luigi pipeline first.")
        return

    print("Generating figures...")
    fig1_global_renewable_trend(df_wdi)
    fig2_top_emitters_co2_trend(df_wdi)
    fig3_scatter_renewable_co2(df_wdi)
    fig4_top15_renewable_bar(df_wdi)
    fig5_boxplot_by_region(df_wdi)
    fig6_correlation_heatmap(df_wdi)
    fig7_case_study_trends(df_wdi)
    try:
        fig8_choropleth_co2(df_wdi)
        fig9_bubble_gdp_renewable(df_wdi)
    except Exception as exc:
        print(f"  [WARNING] Plotly image export failed (kaleido not installed?): {exc}")
        print("  HTML versions still saved.")

    print("\n✓ All figures saved to outputs/figures/")


if __name__ == "__main__":
    main()
