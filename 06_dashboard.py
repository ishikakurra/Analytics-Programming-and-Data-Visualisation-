"""
Script 6: Interactive Plotly Dash Dashboard.

Combines all visualisations into a multi-tab interactive web application.
Includes dropdowns for year-range and region filtering.

Run: python 06_dashboard.py
Then open: http://127.0.0.1:8050/ in your browser.
"""

import warnings
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from dash import Dash, dcc, html, Input, Output, callback
import dash_bootstrap_components as dbc
from sqlalchemy import create_engine
from config import POSTGRES_URI

warnings.filterwarnings("ignore")

# ── Load data ─────────────────────────────────────────────────────────────────
engine = create_engine(POSTGRES_URI)
try:
    df_wdi = pd.read_sql("SELECT * FROM wdi_indicators",  engine)
    df_sum = pd.read_sql("SELECT * FROM analysis_summary", engine)
    DATA_LOADED = True
except Exception as exc:
    print(f"[WARNING] Could not load from PostgreSQL: {exc}")
    print("  Dashboard will show placeholder content.")
    df_wdi = pd.DataFrame()
    df_sum = pd.DataFrame()
    DATA_LOADED = False

# ── App init ──────────────────────────────────────────────────────────────────
app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.FLATLY],
    title="Global Energy & CO₂ Analytics Dashboard",
)

YEARS  = sorted(df_wdi["year"].dropna().unique().tolist()) if DATA_LOADED else list(range(2000, 2023))
REGIONS = (
    ["All Regions"] + sorted(df_wdi["region"].dropna().unique().tolist())
    if DATA_LOADED and "region" in df_wdi.columns
    else ["All Regions"]
)

# ── Layout ────────────────────────────────────────────────────────────────────
app.layout = dbc.Container([

    dbc.Row(dbc.Col(html.H2(
        "🌍 Global Renewable Energy Transition & CO₂ Emissions Dashboard",
        className="text-center mt-3 mb-2 text-primary"
    ))),

    dbc.Row(dbc.Col(html.P(
        "Analysing World Bank and OWID data (2000–2022) | "
        "NCI MSc Data Analytics — Analytics Programming & Data Visualisation",
        className="text-center text-muted mb-3"
    ))),

    # ── Filter bar ───────────────────────────────────────────────────────────
    dbc.Card(dbc.CardBody([
        dbc.Row([
            dbc.Col([
                html.Label("Year Range:", className="fw-bold"),
                dcc.RangeSlider(
                    id="year-slider",
                    min=min(YEARS), max=max(YEARS),
                    value=[min(YEARS), max(YEARS)],
                    marks={y: str(y) for y in YEARS if y % 4 == 0},
                    tooltip={"placement": "bottom", "always_visible": False},
                ),
            ], md=8),
            dbc.Col([
                html.Label("Region:", className="fw-bold"),
                dcc.Dropdown(
                    id="region-dropdown",
                    options=[{"label": r, "value": r} for r in REGIONS],
                    value="All Regions",
                    clearable=False,
                ),
            ], md=4),
        ])
    ]), className="mb-3 shadow-sm"),

    # ── KPI cards ────────────────────────────────────────────────────────────
    dbc.Row(id="kpi-cards", className="mb-3"),

    # ── Tabs ─────────────────────────────────────────────────────────────────
    dbc.Tabs([

        dbc.Tab(label="📈 Trend Analysis", tab_id="tab-trend", children=[
            dbc.Row([
                dbc.Col(dcc.Graph(id="global-trend-chart"), md=6),
                dbc.Col(dcc.Graph(id="co2-trend-chart"),    md=6),
            ]),
        ]),

        dbc.Tab(label="🔗 Correlations", tab_id="tab-corr", children=[
            dbc.Row([
                dbc.Col(dcc.Graph(id="scatter-renewable-co2"), md=7),
                dbc.Col(dcc.Graph(id="bubble-gdp-renewable"),  md=5),
            ]),
        ]),

        dbc.Tab(label="🗺️ Geographic", tab_id="tab-geo", children=[
            dbc.Row([
                dbc.Col(dcc.Graph(id="choropleth-co2"),        md=6),
                dbc.Col(dcc.Graph(id="choropleth-renewable"),  md=6),
            ]),
        ]),

        dbc.Tab(label="📊 Rankings", tab_id="tab-rank", children=[
            dbc.Row([
                dbc.Col(dcc.Graph(id="bar-top-renewable"),  md=6),
                dbc.Col(dcc.Graph(id="box-region"),         md=6),
            ]),
        ]),

    ], id="tabs", active_tab="tab-trend", className="mb-3"),

    html.Footer(
        "Data sources: World Bank Open Data API | Our World in Data CO₂ Dataset | "
        "NCI Group Project 2025/26",
        className="text-center text-muted small pb-3"
    ),

], fluid=True)


# ── Callbacks ─────────────────────────────────────────────────────────────────

def filter_df(year_range, region) -> pd.DataFrame:
    if df_wdi.empty:
        return pd.DataFrame()
    df = df_wdi[df_wdi["year"].between(*year_range)].copy()
    if region != "All Regions" and "region" in df.columns:
        df = df[df["region"] == region]
    return df


@app.callback(
    Output("kpi-cards", "children"),
    Input("year-slider", "value"),
    Input("region-dropdown", "value"),
)
def update_kpis(year_range, region):
    df = filter_df(year_range, region)
    if df.empty:
        return []

    avg_ren  = df["renewable_pct"].mean()
    avg_co2  = df["co2_per_capita_wb"].mean()
    n_countries = df["country_code"].nunique()
    latest_ren = df[df["year"] == df["year"].max()]["renewable_pct"].mean()

    def kpi_card(title, value, colour):
        return dbc.Col(dbc.Card(dbc.CardBody([
            html.H5(title, className="text-muted small"),
            html.H3(value,  className=f"text-{colour} fw-bold"),
        ]), className="shadow-sm text-center"), md=3)

    return [
        kpi_card("Countries Analysed",          f"{n_countries}",          "primary"),
        kpi_card("Avg Renewable Share",          f"{avg_ren:.1f}%",         "success"),
        kpi_card("Avg CO₂ per Capita",           f"{avg_co2:.2f} t",        "warning"),
        kpi_card("Latest Year Avg Renewable",    f"{latest_ren:.1f}%",      "info"),
    ]


@app.callback(
    Output("global-trend-chart", "figure"),
    Input("year-slider", "value"),
    Input("region-dropdown", "value"),
)
def update_global_trend(year_range, region):
    df = filter_df(year_range, region)
    if df.empty:
        return go.Figure()
    yearly = df.groupby("year")["renewable_pct"].mean().reset_index()
    fig = px.line(yearly, x="year", y="renewable_pct",
                  title="Global Average Renewable Energy Share",
                  labels={"renewable_pct": "Renewable (%)", "year": "Year"},
                  markers=True, color_discrete_sequence=["#2e86ab"])
    fig.update_layout(margin=dict(t=40, b=20))
    return fig


@app.callback(
    Output("co2-trend-chart", "figure"),
    Input("year-slider", "value"),
    Input("region-dropdown", "value"),
)
def update_co2_trend(year_range, region):
    df = filter_df(year_range, region)
    if df.empty or "co2_per_capita_wb" not in df.columns:
        return go.Figure()
    top6 = (df.groupby("country_code")["co2_per_capita_wb"].mean()
              .nlargest(6).index.tolist())
    sub = df[df["country_code"].isin(top6)].dropna(subset=["co2_per_capita_wb"])
    label_col = "country_name" if "country_name" in sub.columns else "country_code"
    fig = px.line(sub.sort_values("year"), x="year", y="co2_per_capita_wb",
                  color=label_col,
                  title="CO₂ per Capita: Top 6 Emitters",
                  labels={"co2_per_capita_wb": "CO₂ (t/capita)", "year": "Year"},
                  markers=True)
    fig.update_layout(margin=dict(t=40, b=20), legend=dict(font=dict(size=9)))
    return fig


@app.callback(
    Output("scatter-renewable-co2", "figure"),
    Input("year-slider", "value"),
    Input("region-dropdown", "value"),
)
def update_scatter(year_range, region):
    df = filter_df(year_range, region)
    if df.empty:
        return go.Figure()
    valid = df.dropna(subset=["renewable_pct", "co2_per_capita_wb"])
    latest = valid.sort_values("year").groupby("country_code").last().reset_index()
    colour = "income_group" if "income_group" in latest.columns else None
    name   = "country_name"  if "country_name"  in latest.columns else "country_code"
    fig = px.scatter(latest, x="renewable_pct", y="co2_per_capita_wb",
                     color=colour, hover_name=name,
                     trendline="ols",
                     title="Renewable Share vs CO₂ per Capita",
                     labels={"renewable_pct": "Renewable (%)",
                             "co2_per_capita_wb": "CO₂ (t/capita)"})
    fig.update_layout(margin=dict(t=40, b=20))
    return fig


@app.callback(
    Output("bubble-gdp-renewable", "figure"),
    Input("year-slider", "value"),
    Input("region-dropdown", "value"),
)
def update_bubble(year_range, region):
    df = filter_df(year_range, region)
    if df.empty:
        return go.Figure()
    valid = df.dropna(subset=["gdp_per_capita", "renewable_pct", "population"])
    latest = valid.sort_values("year").groupby("country_code").last().reset_index()
    colour = "income_group" if "income_group" in latest.columns else "country_code"
    name   = "country_name"  if "country_name"  in latest.columns else "country_code"
    fig = px.scatter(latest, x="gdp_per_capita", y="renewable_pct",
                     size="population", color=colour,
                     hover_name=name, log_x=True, size_max=55,
                     title="GDP vs Renewable Share (size = population)",
                     labels={"gdp_per_capita": "GDP per Capita (USD, log)",
                             "renewable_pct": "Renewable (%)"})
    fig.update_layout(margin=dict(t=40, b=20))
    return fig


@app.callback(
    Output("choropleth-co2", "figure"),
    Input("year-slider", "value"),
    Input("region-dropdown", "value"),
)
def update_choropleth_co2(year_range, region):
    df = filter_df(year_range, region)
    if df.empty:
        return go.Figure()
    latest = (df.dropna(subset=["co2_per_capita_wb"])
                .sort_values("year")
                .groupby("country_code").last().reset_index())
    fig = px.choropleth(latest, locations="country_code",
                        color="co2_per_capita_wb",
                        hover_name="country_name" if "country_name" in latest.columns else "country_code",
                        color_continuous_scale="YlOrRd", range_color=[0, 25],
                        title="CO₂ per Capita (Latest Year)",
                        labels={"co2_per_capita_wb": "CO₂ (t)"})
    fig.update_layout(margin=dict(t=40, b=10, l=0, r=0), height=350)
    return fig


@app.callback(
    Output("choropleth-renewable", "figure"),
    Input("year-slider", "value"),
    Input("region-dropdown", "value"),
)
def update_choropleth_renewable(year_range, region):
    df = filter_df(year_range, region)
    if df.empty:
        return go.Figure()
    latest = (df.dropna(subset=["renewable_pct"])
                .sort_values("year")
                .groupby("country_code").last().reset_index())
    fig = px.choropleth(latest, locations="country_code",
                        color="renewable_pct",
                        hover_name="country_name" if "country_name" in latest.columns else "country_code",
                        color_continuous_scale="YlGn", range_color=[0, 100],
                        title="Renewable Energy Share (Latest Year)",
                        labels={"renewable_pct": "Renewable (%)"})
    fig.update_layout(margin=dict(t=40, b=10, l=0, r=0), height=350)
    return fig


@app.callback(
    Output("bar-top-renewable", "figure"),
    Input("year-slider", "value"),
    Input("region-dropdown", "value"),
)
def update_bar_top(year_range, region):
    df = filter_df(year_range, region)
    if df.empty:
        return go.Figure()
    latest = (df.dropna(subset=["renewable_pct"])
                .sort_values("year")
                .groupby("country_code").last().reset_index()
                .nlargest(15, "renewable_pct"))
    label = "country_name" if "country_name" in latest.columns else "country_code"
    fig = px.bar(latest.sort_values("renewable_pct"),
                 x="renewable_pct", y=label,
                 orientation="h", title="Top 15 Countries by Renewable Share",
                 color="renewable_pct", color_continuous_scale="YlGn",
                 labels={"renewable_pct": "Renewable (%)", label: ""})
    fig.update_layout(margin=dict(t=40, b=20), coloraxis_showscale=False)
    return fig


@app.callback(
    Output("box-region", "figure"),
    Input("year-slider", "value"),
    Input("region-dropdown", "value"),
)
def update_box(year_range, region):
    df = filter_df(year_range, region)
    if df.empty or "region" not in df.columns:
        return go.Figure()
    valid = df.dropna(subset=["region", "renewable_pct"])
    fig = px.box(valid, x="region", y="renewable_pct",
                 title="Renewable Energy by Region",
                 labels={"renewable_pct": "Renewable (%)", "region": ""},
                 color="region", color_discrete_sequence=px.colors.qualitative.Set2)
    fig.update_xaxes(tickangle=-30, tickfont_size=9)
    fig.update_layout(margin=dict(t=40, b=80), showlegend=False)
    return fig


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=False, port=8050, host="0.0.0.0")
