import json
from typing import List, Dict, Any
from personas.personas import Persona, FIT_LABELS


COACH_SYSTEM_PROMPT = """You are an expert Databricks sales coach evaluating an Account Executive's performance in a simulated discovery call for Lakebase — Databricks' new transactional database product.

Your job is to:
1. Score the AE's performance across four dimensions
2. Give specific, constructive coaching feedback

Be rigorous but fair. A good score must be earned with genuine insight and good discovery technique.

You MUST respond with valid JSON only — no prose before or after. Use this exact schema:
{
  "verdict_score": <0-40>,
  "pain_points_score": <0-20>,
  "signals_score": <0-20>,
  "discovery_score": <0-20>,
  "total": <0-100>,
  "verdict_explanation": "<1-2 sentences on why the verdict is right or wrong>",
  "pain_points_feedback": "<specific feedback on which pain points the AE identified and which they missed>",
  "signals_feedback": "<specific feedback on which hard signals the AE surfaced or missed>",
  "discovery_feedback": "<coaching on the quality of their discovery questions>",
  "overall_coaching": "<2-3 sentences of top-level coaching advice for this AE>"
}"""


def evaluate_session(
    persona: Persona,
    chat_messages: List[Dict],
    champion_form: Dict[str, Any],
    ae_verdict: str,
    client,
    model: str,
) -> Dict:
    """
    Ask the coach LLM to score the session and return structured feedback.
    ae_verdict is one of: "perfect", "partial", "bad"
    """
    # Build transcript
    transcript_lines = []
    for msg in chat_messages:
        role = "AE" if msg["role"] == "user" else f"{persona.name} (Simulated Customer)"
        transcript_lines.append(f"{role}: {msg['content']}")
    transcript = "\n".join(transcript_lines)

    # Build evaluation prompt
    prompt = f"""
## Evaluation Context

**Persona:** {persona.name}, {persona.title} at {persona.company} ({persona.industry})
**True fit category:** {FIT_LABELS[persona.fit_category]} ("{persona.fit_category}")
**AE's verdict:** {FIT_LABELS.get(ae_verdict, ae_verdict)} ("{ae_verdict}")
**Verdict is correct:** {ae_verdict == persona.fit_category}

## True Pain Points (ground truth)
{chr(10).join(f"- {p}" for p in persona.true_pain_points)}

## Hard Signals to Surface (ground truth)
{chr(10).join(f"- {s}" for s in persona.hard_signals)}

## Champion Form Submitted by AE
{json.dumps(champion_form, indent=2)}

## Full Discovery Call Transcript
{transcript}

---

## Scoring Rubric

**Verdict (0-40 pts):**
- Correct verdict: 40 pts
- Partially correct (e.g., said "perfect" for "partial" or vice versa): 15 pts
- Completely wrong: 0 pts

**Pain Points Identified (0-20 pts):**
- Score based on how many of the true pain points the AE correctly captured in the champion form AND/OR surfaced in conversation
- 4-5 pain points well captured: 18-20 pts
- 2-3 pain points: 10-14 pts
- 0-1 pain points: 0-7 pts

**Hard Signals Surfaced (0-20 pts):**
- Score based on how many of the hard signals the AE actively surfaced through their questions
- 4-5 signals surfaced: 18-20 pts
- 2-3 signals: 10-14 pts
- 0-1 signals: 0-7 pts

**Discovery Quality (0-20 pts):**
- Did the AE ask open-ended questions about: tech stack, pain points, ownership/influence, lakehouse strategy, AI initiatives, compliance, roadmap?
- Did they listen and follow up on signals?
- Did they avoid pitching too early before understanding the situation?
- Excellent technique: 18-20 pts | Good: 12-16 pts | Basic: 6-10 pts | Poor: 0-4 pts

Now score the session and return your evaluation as JSON.
"""

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": COACH_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        max_tokens=1024,
        temperature=0.3,
    )

    raw = response.choices[0].message.content.strip()

    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    return json.loads(raw)
