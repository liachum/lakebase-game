import json
import uuid
from datetime import datetime
from typing import List, Dict, Any, Optional

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState


def _exec(w: WorkspaceClient, warehouse_id: str, catalog: str, schema: str, statement: str, params: Optional[list] = None) -> Any:
    """Execute a SQL statement and return the SDK response."""
    kwargs = dict(
        warehouse_id=warehouse_id,
        statement=statement,
        catalog=catalog,
        schema=schema,
        wait_timeout="30s",
    )
    if params:
        from databricks.sdk.service.sql import StatementParameterListItem
        kwargs["parameters"] = params

    resp = w.statement_execution.execute_statement(**kwargs)
    if resp.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(f"SQL failed [{resp.status.state}]: {resp.status.error}")
    return resp


def ensure_tables_exist(w: WorkspaceClient, warehouse_id: str, catalog: str, schema: str) -> None:
    _exec(w, warehouse_id, catalog, schema, f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")

    _exec(w, warehouse_id, catalog, schema, f"""
        CREATE TABLE IF NOT EXISTS {catalog}.{schema}.game_sessions (
            session_id       STRING NOT NULL,
            ae_username      STRING NOT NULL,
            ae_display_name  STRING,
            persona_id       STRING NOT NULL,
            persona_name     STRING NOT NULL,
            fit_category     STRING NOT NULL,
            ae_verdict       STRING NOT NULL,
            verdict_correct  BOOLEAN NOT NULL,
            score            INT NOT NULL,
            score_breakdown  STRING,
            coach_feedback   STRING,
            chat_transcript  STRING,
            champion_form    STRING,
            started_at       TIMESTAMP NOT NULL,
            completed_at     TIMESTAMP NOT NULL
        )
        USING DELTA
    """)

    _exec(w, warehouse_id, catalog, schema, f"""
        CREATE TABLE IF NOT EXISTS {catalog}.{schema}.champion_records (
            record_id          STRING NOT NULL,
            session_id         STRING NOT NULL,
            ae_username        STRING NOT NULL,
            champion_name      STRING,
            champion_title     STRING,
            company_name       STRING,
            company_size       STRING,
            industry           STRING,
            current_tech_stack STRING,
            pain_points        STRING,
            lakehouse_usage    STRING,
            db_ownership       STRING,
            budget_authority   STRING,
            notes              STRING,
            created_at         TIMESTAMP NOT NULL
        )
        USING DELTA
    """)


def save_session(
    w: WorkspaceClient,
    warehouse_id: str,
    catalog: str,
    schema: str,
    session: Dict[str, Any],
) -> None:
    from databricks.sdk.service.sql import StatementParameterListItem

    params = [
        StatementParameterListItem(name="session_id", value=session["session_id"], type="STRING"),
        StatementParameterListItem(name="ae_username", value=session["ae_username"], type="STRING"),
        StatementParameterListItem(name="ae_display_name", value=session.get("ae_display_name", ""), type="STRING"),
        StatementParameterListItem(name="persona_id", value=session["persona_id"], type="STRING"),
        StatementParameterListItem(name="persona_name", value=session["persona_name"], type="STRING"),
        StatementParameterListItem(name="fit_category", value=session["fit_category"], type="STRING"),
        StatementParameterListItem(name="ae_verdict", value=session["ae_verdict"], type="STRING"),
        StatementParameterListItem(name="verdict_correct", value=str(session["verdict_correct"]).lower(), type="BOOLEAN"),
        StatementParameterListItem(name="score", value=str(session["score"]), type="INT"),
        StatementParameterListItem(name="score_breakdown", value=json.dumps(session.get("score_breakdown", {})), type="STRING"),
        StatementParameterListItem(name="coach_feedback", value=json.dumps(session.get("coach_feedback", {})), type="STRING"),
        StatementParameterListItem(name="chat_transcript", value=json.dumps(session.get("chat_transcript", [])), type="STRING"),
        StatementParameterListItem(name="champion_form", value=json.dumps(session.get("champion_form", {})), type="STRING"),
        StatementParameterListItem(name="started_at", value=session["started_at"], type="TIMESTAMP"),
        StatementParameterListItem(name="completed_at", value=session["completed_at"], type="TIMESTAMP"),
    ]

    _exec(w, warehouse_id, catalog, schema, f"""
        INSERT INTO {catalog}.{schema}.game_sessions
        VALUES (:session_id, :ae_username, :ae_display_name, :persona_id, :persona_name,
                :fit_category, :ae_verdict, :verdict_correct, :score, :score_breakdown,
                :coach_feedback, :chat_transcript, :champion_form, :started_at, :completed_at)
    """, params)


def save_champion_record(
    w: WorkspaceClient,
    warehouse_id: str,
    catalog: str,
    schema: str,
    session_id: str,
    ae_username: str,
    form: Dict[str, Any],
) -> None:
    from databricks.sdk.service.sql import StatementParameterListItem

    params = [
        StatementParameterListItem(name="record_id", value=str(uuid.uuid4()), type="STRING"),
        StatementParameterListItem(name="session_id", value=session_id, type="STRING"),
        StatementParameterListItem(name="ae_username", value=ae_username, type="STRING"),
        StatementParameterListItem(name="champion_name", value=form.get("champion_name", ""), type="STRING"),
        StatementParameterListItem(name="champion_title", value=form.get("champion_title", ""), type="STRING"),
        StatementParameterListItem(name="company_name", value=form.get("company_name", ""), type="STRING"),
        StatementParameterListItem(name="company_size", value=form.get("company_size", ""), type="STRING"),
        StatementParameterListItem(name="industry", value=form.get("industry", ""), type="STRING"),
        StatementParameterListItem(name="current_tech_stack", value=form.get("current_tech_stack", ""), type="STRING"),
        StatementParameterListItem(name="pain_points", value=form.get("pain_points", ""), type="STRING"),
        StatementParameterListItem(name="lakehouse_usage", value=form.get("lakehouse_usage", ""), type="STRING"),
        StatementParameterListItem(name="db_ownership", value=form.get("db_ownership", ""), type="STRING"),
        StatementParameterListItem(name="budget_authority", value=form.get("budget_authority", ""), type="STRING"),
        StatementParameterListItem(name="notes", value=form.get("notes", ""), type="STRING"),
        StatementParameterListItem(name="created_at", value=datetime.utcnow().isoformat(), type="TIMESTAMP"),
    ]

    _exec(w, warehouse_id, catalog, schema, f"""
        INSERT INTO {catalog}.{schema}.champion_records
        VALUES (:record_id, :session_id, :ae_username, :champion_name, :champion_title,
                :company_name, :company_size, :industry, :current_tech_stack, :pain_points,
                :lakehouse_usage, :db_ownership, :budget_authority, :notes, :created_at)
    """, params)


def get_leaderboard(
    w: WorkspaceClient,
    warehouse_id: str,
    catalog: str,
    schema: str,
    limit: int = 20,
) -> List[Dict]:
    resp = _exec(w, warehouse_id, catalog, schema, f"""
        SELECT
            ae_display_name,
            ae_username,
            COUNT(*) AS games_played,
            ROUND(AVG(score), 1) AS avg_score,
            MAX(score) AS best_score,
            SUM(CASE WHEN verdict_correct THEN 1 ELSE 0 END) AS correct_verdicts
        FROM {catalog}.{schema}.game_sessions
        GROUP BY ae_display_name, ae_username
        ORDER BY avg_score DESC
        LIMIT {limit}
    """)
    return _rows_to_dicts(resp)


def get_ae_stats(
    w: WorkspaceClient,
    warehouse_id: str,
    catalog: str,
    schema: str,
    ae_username: str,
) -> Dict:
    from databricks.sdk.service.sql import StatementParameterListItem

    resp = _exec(w, warehouse_id, catalog, schema, f"""
        SELECT
            COUNT(*) AS games_played,
            ROUND(AVG(score), 1) AS avg_score,
            MAX(score) AS best_score,
            SUM(CASE WHEN verdict_correct THEN 1 ELSE 0 END) AS correct_verdicts
        FROM {catalog}.{schema}.game_sessions
        WHERE ae_username = :ae_username
    """, [StatementParameterListItem(name="ae_username", value=ae_username, type="STRING")])

    rows = _rows_to_dicts(resp)
    return rows[0] if rows else {"games_played": 0, "avg_score": 0, "best_score": 0, "correct_verdicts": 0}


def get_recent_sessions(
    w: WorkspaceClient,
    warehouse_id: str,
    catalog: str,
    schema: str,
    ae_username: str,
    limit: int = 5,
) -> List[Dict]:
    from databricks.sdk.service.sql import StatementParameterListItem

    resp = _exec(w, warehouse_id, catalog, schema, f"""
        SELECT
            session_id, persona_name, fit_category, ae_verdict,
            verdict_correct, score, completed_at
        FROM {catalog}.{schema}.game_sessions
        WHERE ae_username = :ae_username
        ORDER BY completed_at DESC
        LIMIT {limit}
    """, [StatementParameterListItem(name="ae_username", value=ae_username, type="STRING")])

    return _rows_to_dicts(resp)


def _rows_to_dicts(resp) -> List[Dict]:
    if not resp.result or not resp.result.data_array:
        return []
    columns = [col.name for col in resp.manifest.schema.columns]
    return [dict(zip(columns, row)) for row in resp.result.data_array]
