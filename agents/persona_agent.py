from typing import List, Dict
from personas.personas import Persona


def build_system_prompt(persona: Persona) -> str:
    return persona.system_prompt


def chat_with_persona(
    messages: List[Dict],
    persona: Persona,
    client,
    model: str,
) -> str:
    """Send the AE's messages to the persona LLM and return the persona's reply."""
    system_prompt = build_system_prompt(persona)

    llm_messages = [{"role": "system", "content": system_prompt}]
    for msg in messages:
        llm_messages.append({"role": msg["role"], "content": msg["content"]})

    response = client.chat.completions.create(
        model=model,
        messages=llm_messages,
        max_tokens=512,
        temperature=0.7,
    )
    return response.choices[0].message.content
