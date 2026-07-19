import os 
import json
from groq import Groq

client = Groq(api_key=os.environ["GROQ_API_KEY"])

MODEL="llama-3.1-8b-instant"

def ask_llm(system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
    """
    Sends one prompt to Groq and returns the raw text response.

    json_mode=True tells the model to return ONLY valid JSON — use this
    whenever you need structured output (e.g. the planner's list of
    sub-questions) instead of free-form prose you'd have to parse by hand.
    """

    kwargs = {}
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2, # low temperature = more consistent, less "creative" - good for factual work
        **kwargs,
    )
    return response.choices[0].message.content

def ask_llm_json(system_prompt: str, user_prompt: str) -> dict:
    """
    Convenience wrapper: asks the LLM for JSON and parses it for you.
    Falls back gracefully if the model wraps the JSON in markdown fences.
    """

    raw = ask_llm(system_prompt, user_prompt, json_mode=True)
    cleaned = raw.replace("```json","").replace("```","").strip()
    return json.loads(cleaned)