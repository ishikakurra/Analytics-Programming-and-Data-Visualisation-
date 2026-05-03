"""
Configuration settings for the ETL pipeline.
Update the credentials below to match your local environment.
"""

# ── MongoDB ──────────────────────────────────────────────────────────────────
MONGODB_URI = "mongodb://localhost:27017/"
MONGODB_DB  = "energy_analysis"

# Collection names
COL_RENEWABLE   = "renewable_energy_share"
COL_CO2         = "co2_per_capita"
COL_ELECTRICITY = "electricity_consumption"
COL_GDP         = "gdp_per_capita"
COL_POPULATION  = "population"
COL_OWID        = "owid_co2_raw"
COL_METADATA    = "country_metadata"

# ── PostgreSQL ────────────────────────────────────────────────────────────────
POSTGRES_HOST = "localhost"
POSTGRES_PORT = 5432
POSTGRES_DB   = "energy_analytics"
POSTGRES_USER = "postgres"
POSTGRES_PASS = "password"
POSTGRES_URI  = (
    f"postgresql://{POSTGRES_USER}:{POSTGRES_PASS}"
    f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
)

# ── World Bank API ────────────────────────────────────────────────────────────
WB_BASE_URL  = "https://api.worldbank.org/v2"
WB_START_YEAR = 2000
WB_END_YEAR   = 2022
WB_PER_PAGE   = 10000

# Indicators to fetch: {indicator_code: collection_name}
WB_INDICATORS = {
    "EG.FEC.RNEW.ZS": COL_RENEWABLE,
    "EN.ATM.CO2E.PC":  COL_CO2,
    "EG.USE.ELEC.KH.PC": COL_ELECTRICITY,
    "NY.GDP.PCAP.CD":  COL_GDP,
    "SP.POP.TOTL":     COL_POPULATION,
}

# ── OWID CO2 Dataset ──────────────────────────────────────────────────────────
OWID_CSV_URL = (
    "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-data.csv"
)
OWID_COLUMNS = [
    "iso_code", "country", "year", "co2", "co2_per_capita",
    "primary_energy_consumption", "renewables_share_energy",
    "coal_co2", "oil_co2", "gas_co2", "population", "gdp",
]

# ── General ───────────────────────────────────────────────────────────────────
DATA_DIR   = "data"
OUTPUT_DIR = "outputs"
