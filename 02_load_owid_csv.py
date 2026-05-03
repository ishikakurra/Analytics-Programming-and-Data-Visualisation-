"""
Script 2: Download the OWID CO2 and Greenhouse Gas Emissions CSV dataset
and load it into MongoDB as a document-per-row collection.

This represents the structured CSV dataset required by the project.
It is stored in MongoDB initially to demonstrate multi-format ingestion
before the ETL pipeline transforms it for PostgreSQL.

Run: python 02_load_owid_csv.py
"""

import os
import io
import requests
import pandas as pd
import pymongo
from config import (
    MONGODB_URI, MONGODB_DB, OWID_CSV_URL, OWID_COLUMNS, COL_OWID,
)


def download_owid_csv(url: str) -> pd.DataFrame:
    """Download the OWID CO2 CSV file and return as a DataFrame."""
    print(f"Downloading OWID dataset from:\n  {url}")
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    df = pd.read_csv(io.StringIO(resp.text), low_memory=False)
    print(f"  Downloaded {len(df):,} rows × {len(df.columns)} columns")
    return df


def preprocess_owid(df: pd.DataFrame) -> pd.DataFrame:
    """
    Select relevant columns, filter to 2000–2022, and remove
    aggregate/regional entities (non ISO-alpha-3 codes).
    """
    available = [c for c in OWID_COLUMNS if c in df.columns]
    df = df[available].copy()

    # Filter year range
    df = df[df["year"].between(2000, 2022)]

    # Keep only proper country ISO codes (3 uppercase letters)
    if "iso_code" in df.columns:
        df = df[df["iso_code"].str.match(r"^[A-Z]{3}$", na=False)]

    # Cast numeric columns
    for col in df.select_dtypes(include="object").columns:
        if col not in ("iso_code", "country"):
            df[col] = pd.to_numeric(df[col], errors="coerce")

    df.reset_index(drop=True, inplace=True)
    print(f"  After preprocessing: {len(df):,} rows")
    return df


def load_to_mongodb(df: pd.DataFrame, collection_name: str) -> None:
    """Load a DataFrame into MongoDB as individual documents."""
    records = df.where(pd.notna(df), other=None).to_dict(orient="records")

    client = pymongo.MongoClient(MONGODB_URI)
    db = client[MONGODB_DB]
    col = db[collection_name]
    col.drop()
    col.insert_many(records)
    print(f"  Loaded {len(records):,} documents → {MONGODB_DB}.{collection_name}")

    # Create indexes for fast retrieval during ETL
    col.create_index([("iso_code", 1), ("year", 1)], unique=True)
    print("  Index created on (iso_code, year)")
    client.close()


def main():
    os.makedirs("data", exist_ok=True)

    df_raw = download_owid_csv(OWID_CSV_URL)
    df_clean = preprocess_owid(df_raw)

    # Optionally save a local copy for reference
    df_clean.to_csv("data/owid_co2_filtered.csv", index=False)
    print("  Local copy saved to data/owid_co2_filtered.csv")

    load_to_mongodb(df_clean, COL_OWID)

    print("\n✓ OWID CO2 dataset loaded into MongoDB successfully.")


if __name__ == "__main__":
    main()
