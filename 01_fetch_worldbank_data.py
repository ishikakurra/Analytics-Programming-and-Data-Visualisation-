"""
Script 1: Fetch World Bank WDI data (JSON) and load into MongoDB.

Each indicator is stored as a separate MongoDB collection, preserving
the original semi-structured JSON document format (with nested country
metadata) to satisfy the non-relational database requirement.

Run: python 01_fetch_worldbank_data.py
"""

import os
import time
import requests
import pymongo
from tqdm import tqdm
from config import (
    MONGODB_URI, MONGODB_DB, WB_BASE_URL,
    WB_START_YEAR, WB_END_YEAR, WB_PER_PAGE, WB_INDICATORS,
)


def fetch_indicator_all_pages(indicator_code: str) -> list[dict]:
    """
    Fetch all pages of a World Bank indicator for all countries.
    Returns a list of raw JSON record dictionaries.
    """
    url = f"{WB_BASE_URL}/country/all/indicator/{indicator_code}"
    params = {
        "format": "json",
        "per_page": WB_PER_PAGE,
        "date": f"{WB_START_YEAR}:{WB_END_YEAR}",
    }
    all_records = []
    page = 1

    while True:
        params["page"] = page
        try:
            resp = requests.get(url, params=params, timeout=30)
            resp.raise_for_status()
            payload = resp.json()
        except (requests.RequestException, ValueError) as exc:
            print(f"  [ERROR] Page {page}: {exc}")
            break

        if len(payload) < 2 or not payload[1]:
            break

        records = payload[1]
        all_records.extend(records)

        total = payload[0].get("total", 0)
        print(f"  Page {page}: fetched {len(records)} records "
              f"(cumulative {len(all_records)}/{total})")

        if len(all_records) >= total:
            break

        page += 1
        time.sleep(0.3)  # polite rate limiting

    return all_records


def load_to_mongodb(records: list[dict], collection_name: str) -> None:
    """Drop and repopulate a MongoDB collection with the given records."""
    client = pymongo.MongoClient(MONGODB_URI)
    db = client[MONGODB_DB]
    col = db[collection_name]

    col.drop()

    if records:
        # Remove MongoDB-incompatible None keys (API sometimes returns null keys)
        cleaned = [
            {k: v for k, v in r.items() if k is not None}
            for r in records
        ]
        col.insert_many(cleaned)
        print(f"  Loaded {len(cleaned)} documents → {MONGODB_DB}.{collection_name}")
    else:
        print(f"  No records to load for {collection_name}")

    client.close()


def fetch_country_metadata() -> list[dict]:
    """Fetch World Bank country metadata (region, income group, etc.)."""
    url = f"{WB_BASE_URL}/country"
    params = {"format": "json", "per_page": 300}
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    payload = resp.json()
    return payload[1] if len(payload) > 1 else []


def main():
    os.makedirs("data", exist_ok=True)

    # ── Fetch each WDI indicator ──────────────────────────────────────────────
    for indicator_code, collection_name in WB_INDICATORS.items():
        print(f"\nFetching indicator: {indicator_code} → {collection_name}")
        records = fetch_indicator_all_pages(indicator_code)
        load_to_mongodb(records, collection_name)

    # ── Fetch country metadata ────────────────────────────────────────────────
    print("\nFetching country metadata...")
    metadata = fetch_country_metadata()
    load_to_mongodb(metadata, "country_metadata")

    print("\n✓ All World Bank data loaded into MongoDB successfully.")
    print(f"  Database: {MONGODB_DB} on {MONGODB_URI}")


if __name__ == "__main__":
    main()
