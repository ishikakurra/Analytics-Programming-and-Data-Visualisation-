# Team1 — Code Artefact
## Analytics Programming & Data Visualisation | NCI MSc Data Analytics

## Pipeline: MongoDB + Luigi ETL + PostgreSQL

World Bank API (JSON) --> MongoDB (NoSQL) --> Luigi ETL --> PostgreSQL --> Analysis + Dashboard
OWID CSV             --> MongoDB          --^

Two databases used (required by brief):
- MongoDB  : non-relational, stores raw semi-structured JSON + CSV documents
- PostgreSQL: relational, stores transformed structured analytical data

## Docker Setup
docker run -d --name mongodb -p 27017:27017 mongo:7.0
docker run -d --name postgres -e POSTGRES_PASSWORD=password -e POSTGRES_DB=energy_analytics -p 5432:5432 postgres:15

## Install
pip install -r requirements.txt

## Run in order
python 01_fetch_worldbank_data.py        # WB API JSON -> MongoDB
python 02_load_owid_csv.py               # OWID CSV   -> MongoDB
python -m luigi --module 03_luigi_pipeline RunAnalysis --local-scheduler  # MongoDB -> PostgreSQL
python 04_data_analysis.py               # Analysis from PostgreSQL
python 05_visualizations.py             # 12 figures saved to outputs/figures/
python 06_dashboard.py                  # Dashboard at http://localhost:8050
