# Lakebase Champion Finder

A Databricks App that trains Account Executives to identify the right [Lakebase](https://www.databricks.com/blog/announcing-lakebase) champions through simulated discovery calls powered by AI.

## What it does

AEs conduct a simulated discovery call with one of six AI personas — each representing a different prospect profile. After the call, the AE fills in a champion profile form and submits a verdict:

- **Perfect fit** — owns operational DBs, active Databricks user, clear pain
- **Partial fit** — some signals but missing key criteria
- **Bad fit** — no DB ownership, wrong tech stack, or no influence

An AI coach then evaluates the session and gives a score out of 100, with detailed feedback.

## Scoring

| Category | Points |
|---|---|
| Correct verdict | 40 |
| Pain points identified | 20 |
| Hard signals surfaced | 20 |
| Discovery technique | 20 |
| **Total** | **100** |

## Personas

| Persona | Role | Fit |
|---|---|---|
| Marcus Chen | Director of App Engineering, Finova Financial | Perfect |
| Priya Sharma | Principal DBRE, ShopStream | Perfect |
| Jordan Kim | Senior Data Engineer, CloudScale Analytics | Partial |
| Alex Torres | Head of Backend Engineering, RetailEdge | Partial |
| Emily Watson | Head of BI, MedInsight Analytics | Bad |
| David Park | VP of Revenue Operations, SalesForce Pro | Bad |

## Tech stack

- **Framework**: Streamlit (served on port 8000)
- **LLM**: `databricks-meta-llama-3-3-70b-instruct` via Databricks Model Serving
- **Auth**: Databricks OAuth (automatic in Apps) + Databricks SDK credential chain
- **Persistence**: Delta tables via Databricks SQL Warehouse (optional)
- **Platform**: Databricks Apps

## Setup

### Prerequisites

- Databricks workspace with Apps enabled
- A SQL Warehouse (for leaderboard/persistence — optional)

### Environment variables

| Variable | Required | Description |
|---|---|---|
| `DATABRICKS_WAREHOUSE_ID` | Optional | Enables leaderboard and score persistence |
| `UC_CATALOG` | Optional | Unity Catalog catalog name (default: `main`) |
| `UC_SCHEMA` | Optional | Unity Catalog schema name (default: `lakebase_game`) |
| `DATABRICKS_MODEL_NAME` | Optional | Model serving endpoint (default: `databricks-meta-llama-3-3-70b-instruct`) |

### Deploy to Databricks Apps

```bash
# Sync files to workspace
databricks workspace import-dir . /Workspace/Users/<your-email>/lakebase-game --overwrite

# Deploy the app
databricks apps deploy lakebase-game --source-code-path "/Workspace/Users/<your-email>/lakebase-game"
```

### Run locally

```bash
pip install -r requirements.txt
streamlit run app.py --server.port 8000
```

> Requires a valid Databricks profile in `~/.databrickscfg` or `DATABRICKS_HOST` / `DATABRICKS_TOKEN` env vars.

## Project structure

```
├── app.py               # Main Streamlit app
├── app.yaml             # Databricks Apps configuration
├── config.py            # Environment variable config
├── requirements.txt
├── agents/
│   ├── persona_agent.py # LLM-backed persona chat
│   └── coach_agent.py   # Session evaluation + scoring
├── personas/
│   └── personas.py      # Persona definitions
└── db/
    └── tables.py        # Delta table persistence
```
