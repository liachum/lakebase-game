import os

CATALOG = os.environ.get("UC_CATALOG", "main")
SCHEMA = os.environ.get("UC_SCHEMA", "lakebase_game")
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
MODEL_NAME = os.environ.get("DATABRICKS_MODEL_NAME", "databricks-meta-llama-3-3-70b-instruct")
APP_NAME = "Lakebase Champion Finder"
