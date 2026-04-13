import uuid
import json
from datetime import datetime

import os

import streamlit as st
from databricks.sdk import WorkspaceClient
from openai import OpenAI

import config
from personas.personas import get_random_persona, FIT_LABELS
from agents.persona_agent import chat_with_persona
from agents.coach_agent import evaluate_session
from db.tables import (
    ensure_tables_exist,
    save_session,
    save_champion_record,
    get_leaderboard,
    get_ae_stats,
    get_recent_sessions,
)

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title=config.APP_NAME,
    page_icon="🎯",
    layout="wide",
)

# ---------------------------------------------------------------------------
# Cached resources
# ---------------------------------------------------------------------------

@st.cache_resource
def get_workspace_client() -> WorkspaceClient:
    return WorkspaceClient()


def get_llm_client() -> OpenAI:
    """Return a fresh OpenAI-compatible client using the SDK credential chain."""
    w = get_workspace_client()
    host = w.config.host.rstrip("/")
    headers = w.config.authenticate()
    token = headers.get("Authorization", "Bearer token").split(" ", 1)[1]
    return OpenAI(api_key=token, base_url=f"{host}/serving-endpoints")


@st.cache_resource
def init_db():
    if not config.WAREHOUSE_ID:
        return False
    w = get_workspace_client()
    ensure_tables_exist(w, config.WAREHOUSE_ID, config.CATALOG, config.SCHEMA)
    return True


@st.cache_data(ttl=30)
def cached_leaderboard():
    w = get_workspace_client()
    return get_leaderboard(w, config.WAREHOUSE_ID, config.CATALOG, config.SCHEMA)


@st.cache_data(ttl=30)
def cached_ae_stats(username: str):
    w = get_workspace_client()
    return get_ae_stats(w, config.WAREHOUSE_ID, config.CATALOG, config.SCHEMA, username)


@st.cache_data(ttl=30)
def cached_recent_sessions(username: str):
    w = get_workspace_client()
    return get_recent_sessions(w, config.WAREHOUSE_ID, config.CATALOG, config.SCHEMA, username)


# ---------------------------------------------------------------------------
# Session state initialization
# ---------------------------------------------------------------------------

def init_state():
    defaults = {
        "app_state": "dashboard",   # dashboard | playing | reviewing
        "current_user": None,
        "display_name": None,
        "messages": [],
        "persona": None,
        "session_id": None,
        "started_at": None,
        "champion_form_data": {},
        "ae_verdict": None,
        "evaluation": None,
        "db_ready": False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


# ---------------------------------------------------------------------------
# User identity
# ---------------------------------------------------------------------------

def load_current_user():
    if st.session_state.current_user:
        return
    try:
        w = get_workspace_client()
        me = w.current_user.me()
        st.session_state.current_user = me.user_name
        st.session_state.display_name = me.display_name or me.user_name
    except Exception:
        st.session_state.current_user = "local_dev"
        st.session_state.display_name = "Local Dev User"


# ---------------------------------------------------------------------------
# Game actions
# ---------------------------------------------------------------------------

def start_new_game():
    persona = get_random_persona()
    st.session_state.persona = persona
    st.session_state.session_id = str(uuid.uuid4())
    st.session_state.started_at = datetime.utcnow().isoformat()
    st.session_state.messages = []
    st.session_state.champion_form_data = {}
    st.session_state.ae_verdict = None
    st.session_state.evaluation = None
    st.session_state.app_state = "playing"


def submit_verdict(verdict: str, form: dict):
    st.session_state.ae_verdict = verdict
    st.session_state.champion_form_data = form

    with st.spinner("Coach is reviewing your session..."):
        client = get_llm_client()
        evaluation = evaluate_session(
            persona=st.session_state.persona,
            chat_messages=st.session_state.messages,
            champion_form=form,
            ae_verdict=verdict,
            client=client,
            model=config.MODEL_NAME,
        )
    st.session_state.evaluation = evaluation

    if st.session_state.db_ready:
        w = get_workspace_client()
        persona = st.session_state.persona
        completed_at = datetime.utcnow().isoformat()

        save_session(w, config.WAREHOUSE_ID, config.CATALOG, config.SCHEMA, {
            "session_id": st.session_state.session_id,
            "ae_username": st.session_state.current_user,
            "ae_display_name": st.session_state.display_name,
            "persona_id": persona.id,
            "persona_name": persona.name,
            "fit_category": persona.fit_category,
            "ae_verdict": verdict,
            "verdict_correct": verdict == persona.fit_category,
            "score": evaluation["total"],
            "score_breakdown": {
                "verdict": evaluation["verdict_score"],
                "pain_points": evaluation["pain_points_score"],
                "signals": evaluation["signals_score"],
                "discovery": evaluation["discovery_score"],
            },
            "coach_feedback": evaluation,
            "chat_transcript": st.session_state.messages,
            "champion_form_data": form,
            "started_at": st.session_state.started_at,
            "completed_at": completed_at,
        })

        if any(form.values()):
            save_champion_record(
                w, config.WAREHOUSE_ID, config.CATALOG, config.SCHEMA,
                st.session_state.session_id,
                st.session_state.current_user,
                form,
            )

        cached_leaderboard.clear()
        cached_ae_stats.clear()
        cached_recent_sessions.clear()

    st.session_state.app_state = "reviewing"


# ---------------------------------------------------------------------------
# UI: Sidebar
# ---------------------------------------------------------------------------

def render_sidebar():
    with st.sidebar:
        st.title("🎯 Lakebase Champion Finder")
        st.caption(f"Logged in as **{st.session_state.display_name}**")
        st.divider()

        if st.session_state.app_state == "playing":
            st.info("Game in progress")
            if st.button("Abandon Game", type="secondary", use_container_width=True):
                st.session_state.app_state = "dashboard"
                st.rerun()
        else:
            if st.button("🏠 Dashboard", use_container_width=True,
                         type="primary" if st.session_state.app_state == "dashboard" else "secondary"):
                st.session_state.app_state = "dashboard"
                st.rerun()

        st.divider()

        if not config.WAREHOUSE_ID:
            st.warning("Set `DATABRICKS_WAREHOUSE_ID` env var to enable leaderboard & persistence.")

        st.caption("**Scoring breakdown**")
        st.caption("🎯 Correct verdict — 40 pts")
        st.caption("💬 Pain points found — 20 pts")
        st.caption("📡 Hard signals surfaced — 20 pts")
        st.caption("🔍 Discovery quality — 20 pts")


# ---------------------------------------------------------------------------
# UI: Dashboard
# ---------------------------------------------------------------------------

def render_dashboard():
    st.header(f"Welcome, {st.session_state.display_name}!")
    st.write("Practice identifying the perfect Lakebase champion through simulated discovery calls.")

    col_start, col_spacer = st.columns([1, 3])
    with col_start:
        if st.button("▶ Start New Game", type="primary", use_container_width=True):
            start_new_game()
            st.rerun()

    st.divider()

    if st.session_state.db_ready:
        col_stats, col_lb = st.columns([1, 2])

        with col_stats:
            st.subheader("Your Stats")
            stats = cached_ae_stats(st.session_state.current_user)
            m1, m2 = st.columns(2)
            m1.metric("Games Played", stats.get("games_played", 0))
            m2.metric("Avg Score", stats.get("avg_score", "—"))
            m3, m4 = st.columns(2)
            m3.metric("Best Score", stats.get("best_score", "—"))
            m4.metric("Correct Verdicts", stats.get("correct_verdicts", 0))

            st.subheader("Recent Games")
            recent = cached_recent_sessions(st.session_state.current_user)
            if recent:
                for s in recent:
                    correct = s["verdict_correct"] in (True, "true", "True", 1, "1")
                    icon = "✅" if correct else "❌"
                    st.caption(f"{icon} **{s['persona_name']}** — {s['score']} pts")
            else:
                st.caption("No games yet. Play your first game!")

        with col_lb:
            st.subheader("Leaderboard")
            lb = cached_leaderboard()
            if lb:
                for i, row in enumerate(lb, 1):
                    medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, f"{i}.")
                    is_me = row["ae_username"] == st.session_state.current_user
                    name = f"**{row['ae_display_name']}**" if is_me else row["ae_display_name"]
                    st.write(
                        f"{medal} {name} — Avg: **{row['avg_score']}** | "
                        f"Best: {row['best_score']} | Games: {row['games_played']}"
                    )
            else:
                st.caption("No scores yet — be the first to play!")
    else:
        st.info("Configure `DATABRICKS_WAREHOUSE_ID`, `UC_CATALOG`, and `UC_SCHEMA` to enable leaderboard and score tracking.")


# ---------------------------------------------------------------------------
# UI: Game
# ---------------------------------------------------------------------------

def render_game():
    persona = st.session_state.persona
    st.subheader(f"Discovery Call with {persona.name}")
    st.caption(f"{persona.title} • {persona.company} • {persona.industry}")

    chat_col, form_col = st.columns([3, 2])

    # --- Chat ---
    with chat_col:
        st.markdown("**Discovery Call**")
        chat_container = st.container(height=480)
        with chat_container:
            if not st.session_state.messages:
                with st.chat_message("assistant", avatar="👤"):
                    st.write(f"Hi, I'm {persona.name}. What can I do for you?")

            for msg in st.session_state.messages:
                avatar = "🧑‍💼" if msg["role"] == "user" else "👤"
                with st.chat_message(msg["role"], avatar=avatar):
                    st.write(msg["content"])

        user_input = st.chat_input("Ask a discovery question...")
        if user_input:
            st.session_state.messages.append({"role": "user", "content": user_input})
            with st.spinner("..."):
                reply = chat_with_persona(
                    messages=st.session_state.messages,
                    persona=persona,
                    client=get_llm_client(),
                    model=config.MODEL_NAME,
                )
            st.session_state.messages.append({"role": "assistant", "content": reply})
            st.rerun()

    # --- Champion Form + Verdict ---
    with form_col:
        st.markdown("**Champion Profile**")
        st.caption("Fill in what you learn during the call.")

        with st.form("champion_form", clear_on_submit=False):
            champion_name = st.text_input("Name", placeholder="e.g. Marcus Chen")
            champion_title = st.text_input("Title / Role", placeholder="e.g. Director of App Engineering")
            company_name = st.text_input("Company", placeholder="e.g. Finova Financial")
            company_size = st.selectbox("Company Size", ["", "1-50", "51-200", "201-1000", "1001-5000", "5000+"])
            industry = st.text_input("Industry", placeholder="e.g. Fintech")
            current_tech_stack = st.text_area("Current Tech Stack", placeholder="e.g. Postgres, Databricks, Kafka, K8s", height=68)
            pain_points = st.text_area("Pain Points Identified", placeholder="List the pains they described...", height=100)
            lakehouse_usage = st.selectbox(
                "Lakehouse / Databricks Usage",
                ["", "Heavy user", "Some usage", "Evaluating", "On Snowflake/other", "None"],
            )
            db_ownership = st.selectbox(
                "Operational DB Ownership",
                ["", "Full ownership", "Shared/influence only", "No ownership"],
            )
            budget_authority = st.selectbox(
                "Budget / Influence",
                ["", "Decision maker", "Strong influencer", "Limited influence", "No influence"],
            )
            notes = st.text_area("Other Notes", height=68)

            st.markdown("---")
            st.markdown("**Your Verdict**")
            verdict = st.radio(
                "Is this person the right Lakebase champion?",
                options=["perfect", "partial", "bad"],
                format_func=lambda x: FIT_LABELS[x],
                horizontal=False,
            )

            submitted = st.form_submit_button("Submit Verdict", type="primary", use_container_width=True)

        if submitted:
            if not st.session_state.messages:
                st.warning("Have at least one exchange before submitting.")
            else:
                form_data = {
                    "champion_name": champion_name,
                    "champion_title": champion_title,
                    "company_name": company_name,
                    "company_size": company_size,
                    "industry": industry,
                    "current_tech_stack": current_tech_stack,
                    "pain_points": pain_points,
                    "lakehouse_usage": lakehouse_usage,
                    "db_ownership": db_ownership,
                    "budget_authority": budget_authority,
                    "notes": notes,
                }
                submit_verdict(verdict, form_data)
                st.rerun()


# ---------------------------------------------------------------------------
# UI: Review
# ---------------------------------------------------------------------------

def render_review():
    evaluation = st.session_state.evaluation
    persona = st.session_state.persona
    ae_verdict = st.session_state.ae_verdict

    correct = ae_verdict == persona.fit_category
    total = evaluation["total"]

    # Header
    if correct:
        st.success(f"Correct! {persona.name} is **{FIT_LABELS[persona.fit_category]}** — and you got it right!")
    else:
        st.error(
            f"Not quite. You said **{FIT_LABELS.get(ae_verdict, ae_verdict)}**, "
            f"but {persona.name} is actually **{FIT_LABELS[persona.fit_category]}**."
        )

    # Score
    st.markdown(f"## Total Score: {total} / 100")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Verdict", f"{evaluation['verdict_score']} / 40")
    col2.metric("Pain Points", f"{evaluation['pain_points_score']} / 20")
    col3.metric("Hard Signals", f"{evaluation['signals_score']} / 20")
    col4.metric("Discovery", f"{evaluation['discovery_score']} / 20")

    st.divider()

    # Coach feedback
    st.subheader("Coach Feedback")

    with st.expander("Verdict", expanded=True):
        st.write(evaluation.get("verdict_explanation", ""))

    with st.expander("Pain Points Identified"):
        st.write(evaluation.get("pain_points_feedback", ""))

    with st.expander("Hard Signals Surfaced"):
        st.write(evaluation.get("signals_feedback", ""))

    with st.expander("Discovery Technique"):
        st.write(evaluation.get("discovery_feedback", ""))

    st.info(f"**Overall coaching:** {evaluation.get('overall_coaching', '')}")

    st.divider()

    # Ground truth reveal
    st.subheader(f"About {persona.name}")
    st.write(f"**{persona.title}** at **{persona.company}** ({persona.industry})")
    st.write(f"**True fit: {FIT_LABELS[persona.fit_category]}**")

    with st.expander("True Pain Points"):
        for p in persona.true_pain_points:
            st.markdown(f"- {p}")

    with st.expander("Hard Signals to Surface"):
        for s in persona.hard_signals:
            st.markdown(f"- {s}")

    st.divider()

    col_play, col_dash = st.columns(2)
    with col_play:
        if st.button("▶ Play Again", type="primary", use_container_width=True, key="review_play_again_btn"):
            start_new_game()
            st.rerun()
    with col_dash:
        if st.button("🏠 Dashboard", use_container_width=True, key="review_dashboard_btn"):
            st.session_state.app_state = "dashboard"
            st.rerun()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    init_state()
    load_current_user()

    if not st.session_state.db_ready and config.WAREHOUSE_ID:
        try:
            st.session_state.db_ready = init_db()
        except Exception as e:
            st.warning(f"Could not initialize database tables: {e}")

    render_sidebar()

    state = st.session_state.app_state
    if state == "dashboard":
        render_dashboard()
    elif state == "playing":
        render_game()
    elif state == "reviewing":
        render_review()


if __name__ == "__main__":
    main()
