"""
Script 3: Luigi ETL Pipeline — MongoDB → Transform → PostgreSQL.

Task dependency graph (DAG):
    ExtractRenewable ─┐
    ExtractCO2       ─┤
    ExtractElec      ─┼─► TransformAndMerge ─► LoadWDIToPostgres ─► RunAnalysis
    ExtractGDP       ─┤
    ExtractPopulation─┤
    ExtractOWID      ─┘
    ExtractMetadata  ──► LoadMetadataToPostgres

Run the full pipeline:
    python -m luigi --module 03_luigi_pipeline RunAnalysis --local-scheduler
"""

import os
import luigi
import pymongo
import pandas as pd
from sqlalchemy import create_engine, text
from config import (
    MONGODB_URI, MONGODB_DB,
    COL_RENEWABLE, COL_CO2, COL_ELECTRICITY, COL_GDP, COL_POPULATION,
    COL_OWID, COL_METADATA,
    POSTGRES_URI,
)

os.makedirs("data/luigi_temp", exist_ok=True)
os.makedirs("data/luigi_markers", exist_ok=True)


# ── Helpers ───────────────────────────────────────────────────────────────────

def mongo_to_dataframe(collection_name: str) -> pd.DataFrame:
    """Extract all documents from a MongoDB collection into a DataFrame."""
    client = pymongo.MongoClient(MONGODB_URI)
    records = list(client[MONGODB_DB][collection_name].find({}, {"_id": 0}))
    client.close()
    return pd.DataFrame(records)


def flatten_wdi_record(record: dict) -> dict:
    """Flatten a World Bank WDI JSON document into a tabular row."""
    return {
        "country_code": (record.get("countryiso3code") or
                         (record.get("country") or {}).get("id", "")),
        "country_name": (record.get("country") or {}).get("value", ""),
        "year": record.get("date"),
        "value": record.get("value"),
        "indicator_id": (record.get("indicator") or {}).get("id", ""),
    }


# ── Extract Tasks ─────────────────────────────────────────────────────────────

class ExtractWBIndicator(luigi.Task):
    """Generic task to extract a single WB indicator from MongoDB to CSV."""
    collection_name = luigi.Parameter()

    def output(self):
        return luigi.LocalTarget(
            f"data/luigi_temp/raw_{self.collection_name}.csv"
        )

    def run(self):
        df_raw = mongo_to_dataframe(self.collection_name)
        if df_raw.empty:
            raise RuntimeError(
                f"Collection '{self.collection_name}' is empty. "
                "Run 01_fetch_worldbank_data.py first."
            )
        rows = [flatten_wdi_record(r) for r in df_raw.to_dict("records")]
        df = pd.DataFrame(rows)
        df.to_csv(self.output().path, index=False)
        print(f"[Extract] {self.collection_name}: {len(df)} rows → {self.output().path}")


class ExtractOWID(luigi.Task):
    """Extract OWID CO2 data from MongoDB to CSV."""

    def output(self):
        return luigi.LocalTarget("data/luigi_temp/raw_owid.csv")

    def run(self):
        df = mongo_to_dataframe(COL_OWID)
        if df.empty:
            raise RuntimeError("OWID collection is empty. Run 02_load_owid_csv.py first.")
        df.to_csv(self.output().path, index=False)
        print(f"[Extract] OWID: {len(df)} rows → {self.output().path}")


class ExtractMetadata(luigi.Task):
    """Extract World Bank country metadata from MongoDB."""

    def output(self):
        return luigi.LocalTarget("data/luigi_temp/raw_metadata.csv")

    def run(self):
        df_raw = mongo_to_dataframe(COL_METADATA)
        if df_raw.empty:
            raise RuntimeError("Metadata collection is empty.")
        rows = []
        for r in df_raw.to_dict("records"):
            rows.append({
                "country_code": r.get("iso2Code", "") or r.get("id", ""),
                "country_code3": r.get("iso2Code", ""),
                "country_name": r.get("name", ""),
                "region": (r.get("region") or {}).get("value", ""),
                "income_group": (r.get("incomeLevel") or {}).get("value", ""),
                "lending_type": (r.get("lendingType") or {}).get("value", ""),
                "capital_city": r.get("capitalCity", ""),
                "longitude": r.get("longitude", None),
                "latitude": r.get("latitude", None),
            })
        pd.DataFrame(rows).to_csv(self.output().path, index=False)
        print(f"[Extract] Metadata: {len(rows)} countries → {self.output().path}")


# ── Transform & Merge Task ────────────────────────────────────────────────────

class TransformAndMerge(luigi.Task):
    """
    Transform all extracted WB indicator CSVs, pivot, join, and produce
    a single clean analytical table ready for PostgreSQL.
    """

    def requires(self):
        return {
            "renewable":   ExtractWBIndicator(collection_name=COL_RENEWABLE),
            "co2":         ExtractWBIndicator(collection_name=COL_CO2),
            "electricity": ExtractWBIndicator(collection_name=COL_ELECTRICITY),
            "gdp":         ExtractWBIndicator(collection_name=COL_GDP),
            "population":  ExtractWBIndicator(collection_name=COL_POPULATION),
            "owid":        ExtractOWID(),
            "metadata":    ExtractMetadata(),
        }

    def output(self):
        return luigi.LocalTarget("data/luigi_temp/wdi_merged.csv")

    def _load_and_clean_indicator(self, path: str, value_col: str) -> pd.DataFrame:
        df = pd.read_csv(path)
        df["value"] = pd.to_numeric(df["value"], errors="coerce")
        df["year"]  = pd.to_numeric(df["year"],  errors="coerce").astype("Int64")
        df = df.dropna(subset=["value", "country_code", "year"])
        df = df[df["country_code"].str.match(r"^[A-Z]{3}$", na=False)]
        df = df.rename(columns={"value": value_col})
        return df[["country_code", "year", value_col]]

    def run(self):
        inputs = self.input()

        renewable   = self._load_and_clean_indicator(inputs["renewable"].path,   "renewable_pct")
        co2_wb      = self._load_and_clean_indicator(inputs["co2"].path,          "co2_per_capita_wb")
        electricity = self._load_and_clean_indicator(inputs["electricity"].path,  "electricity_kwh")
        gdp         = self._load_and_clean_indicator(inputs["gdp"].path,          "gdp_per_capita")
        population  = self._load_and_clean_indicator(inputs["population"].path,   "population")

        # Merge WB indicators on country_code + year
        df = renewable.copy()
        for other in [co2_wb, electricity, gdp, population]:
            df = df.merge(other, on=["country_code", "year"], how="outer")

        # Merge OWID data
        owid = pd.read_csv(inputs["owid"].path)
        owid_sub = owid[["iso_code", "year", "co2", "co2_per_capita",
                          "renewables_share_energy", "coal_co2", "oil_co2",
                          "gas_co2"]].copy()
        owid_sub.rename(columns={
            "iso_code": "country_code",
            "co2": "co2_total_owid",
            "co2_per_capita": "co2_per_capita_owid",
            "renewables_share_energy": "renewables_share_owid",
        }, inplace=True)
        owid_sub["year"] = owid_sub["year"].astype("Int64")
        df = df.merge(owid_sub, on=["country_code", "year"], how="left")

        # Merge metadata (region, income group)
        meta = pd.read_csv(inputs["metadata"].path)
        # World Bank 3-letter codes are in country_code3 but WB returns iso2 — use name match
        meta_sub = meta[["country_name", "region", "income_group"]].drop_duplicates("country_name")

        # Build a mapping from WB indicator country_name to metadata
        name_df = pd.read_csv(inputs["renewable"].path)[["country_code", "country_name"]].drop_duplicates()
        df = df.merge(name_df, on="country_code", how="left")
        df = df.merge(meta_sub, on="country_name", how="left")

        # ── Data quality checks ───────────────────────────────────────────────
        # Remove rows where all key indicators are null
        key_cols = ["renewable_pct", "co2_per_capita_wb", "gdp_per_capita"]
        df = df.dropna(subset=key_cols, how="all")

        # Enforce non-negative population and energy values
        for col in ["population", "electricity_kwh", "gdp_per_capita"]:
            if col in df.columns:
                df[col] = df[col].clip(lower=0)

        # Compute year-on-year renewable growth rate per country
        df = df.sort_values(["country_code", "year"])
        df["renewable_growth_rate"] = (
            df.groupby("country_code")["renewable_pct"]
              .pct_change()
              .round(4)
        )

        df.to_csv(self.output().path, index=False)
        print(f"[Transform] Merged dataset: {len(df):,} rows, {len(df.columns)} cols → {self.output().path}")


# ── Load Tasks ────────────────────────────────────────────────────────────────

class LoadWDIToPostgres(luigi.Task):
    """Load the merged WDI/OWID dataset into PostgreSQL tables."""

    def requires(self):
        return TransformAndMerge()

    def output(self):
        return luigi.LocalTarget("data/luigi_markers/wdi_loaded.done")

    def run(self):
        df = pd.read_csv(self.input().path)
        engine = create_engine(POSTGRES_URI)

        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS wdi_indicators CASCADE"))
            conn.execute(text("""
                CREATE TABLE wdi_indicators (
                    id               SERIAL PRIMARY KEY,
                    country_code     CHAR(3)        NOT NULL,
                    country_name     VARCHAR(100),
                    year             SMALLINT       NOT NULL,
                    renewable_pct    FLOAT,
                    co2_per_capita_wb FLOAT,
                    electricity_kwh  FLOAT,
                    gdp_per_capita   FLOAT,
                    population       BIGINT,
                    co2_total_owid   FLOAT,
                    co2_per_capita_owid FLOAT,
                    renewables_share_owid FLOAT,
                    coal_co2         FLOAT,
                    oil_co2          FLOAT,
                    gas_co2          FLOAT,
                    region           VARCHAR(60),
                    income_group     VARCHAR(60),
                    renewable_growth_rate FLOAT,
                    UNIQUE (country_code, year)
                )
            """))

        df.to_sql("wdi_indicators", engine, if_exists="append", index=False,
                  method="multi", chunksize=500)
        print(f"[Load] wdi_indicators: {len(df):,} rows → PostgreSQL")

        # Create index for fast time-series queries
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_wdi_country_year "
                "ON wdi_indicators (country_code, year)"
            ))

        with open(self.output().path, "w") as f:
            f.write(f"loaded {len(df)} rows\n")


class LoadMetadataToPostgres(luigi.Task):
    """Load country metadata into a PostgreSQL lookup table."""

    def requires(self):
        return ExtractMetadata()

    def output(self):
        return luigi.LocalTarget("data/luigi_markers/metadata_loaded.done")

    def run(self):
        df = pd.read_csv(self.input().path)
        engine = create_engine(POSTGRES_URI)
        df.to_sql("country_metadata", engine, if_exists="replace",
                  index=False, method="multi")
        print(f"[Load] country_metadata: {len(df)} rows → PostgreSQL")
        with open(self.output().path, "w") as f:
            f.write("done\n")


# ── Analysis Summary Task ─────────────────────────────────────────────────────

class RunAnalysis(luigi.Task):
    """
    Compute per-country analysis summaries and write to analysis_summary table.
    This is the terminal task in the DAG.
    """

    def requires(self):
        return [LoadWDIToPostgres(), LoadMetadataToPostgres()]

    def output(self):
        return luigi.LocalTarget("data/luigi_markers/analysis_done.done")

    def run(self):
        engine = create_engine(POSTGRES_URI)
        df = pd.read_sql("SELECT * FROM wdi_indicators", engine)

        summary_rows = []
        for country_code, grp in df.groupby("country_code"):
            valid = grp.dropna(subset=["renewable_pct", "co2_per_capita_wb"])
            if len(valid) < 5:
                continue

            from scipy.stats import pearsonr
            corr, pval = pearsonr(valid["renewable_pct"], valid["co2_per_capita_wb"])

            # Linear trend slope for renewable_pct over years
            x = valid["year"].astype(float)
            y = valid["renewable_pct"]
            if x.std() > 0:
                slope = ((x - x.mean()) * (y - y.mean())).sum() / ((x - x.mean()) ** 2).sum()
            else:
                slope = 0.0

            summary_rows.append({
                "country_code":       country_code,
                "country_name":       grp["country_name"].iloc[0],
                "region":             grp["region"].iloc[0] if "region" in grp.columns else None,
                "income_group":       grp["income_group"].iloc[0] if "income_group" in grp.columns else None,
                "avg_renewable_pct":  round(valid["renewable_pct"].mean(), 3),
                "avg_co2_per_capita": round(valid["co2_per_capita_wb"].mean(), 3),
                "latest_renewable":   round(valid.loc[valid["year"].idxmax(), "renewable_pct"], 3),
                "latest_co2":         round(valid.loc[valid["year"].idxmax(), "co2_per_capita_wb"], 3),
                "correlation_coeff":  round(corr, 4),
                "p_value":            round(pval, 4),
                "trend_slope":        round(slope, 5),
                "n_years":            len(valid),
            })

        summary_df = pd.DataFrame(summary_rows)
        summary_df.to_sql("analysis_summary", engine, if_exists="replace",
                          index=False, method="multi")
        print(f"[Analysis] analysis_summary: {len(summary_df)} countries → PostgreSQL")

        summary_df.to_csv("outputs/analysis_summary.csv", index=False)
        os.makedirs("outputs", exist_ok=True)

        with open(self.output().path, "w") as f:
            f.write(f"analysis complete: {len(summary_df)} countries\n")


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    luigi.build(
        [RunAnalysis()],
        local_scheduler=True,
        workers=1,
        log_level="INFO",
    )
